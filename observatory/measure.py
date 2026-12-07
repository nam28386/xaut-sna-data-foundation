"""Causal measurements on one explicitly selected market scope."""

from bisect import bisect_right
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from decimal import Decimal, localcontext
from itertools import groupby
import json
from time import time_ns

from foundation.alignment import (
    BOOK_GAP_NS, BOOK_RECENCY_NS, CLOCK_UNCERTAINTY_NS, PUBLICATION_LAG_NS,
    BookAsOf, publication_fresh_at,
)

from .contracts import MINUTE, SCALES, SECOND, VERSION, config

D = Decimal
ZERO = D(0)
BPS = D(10_000)


def ratio(a, b):
    return a / b if a is not None and b else None


def mean(items):
    return ratio(sum(items, ZERO), len(items))


def sign(value):
    return int(value > 0) - int(value < 0) if value is not None else 0


def values_arrow(values):
    with localcontext() as context:
        context.prec = 48
        return {k: None if v is None else D(v).quantize(D("0.000000000001")) for k, v in values.items()}


@dataclass(frozen=True)
class Event:
    time: int
    kind: str
    row: dict
    parent: str
    tie: int = 0

    @property
    def raw(self):
        return self.row.get("raw_ref")


@dataclass
class Scope:
    name: str
    key: str
    venue: str
    session: str
    clock: str
    events: list
    tick_ns: int | None
    metadata: dict = field(default_factory=dict)
    capabilities: set = field(default_factory=set)
    peer: str | None = None
    start_ns: int | None = None
    end_ns: int | None = None

    @property
    def identity(self):
        return {"scope": self.name, "instrument_key": self.key, "venue": self.venue, "session": self.session}


def stamps(events, anchor, clock, processing):
    events = list(events)
    def latest(*names):
        values = [e.row.get(name) for e in events for name in names]
        return max((v for v in values if v is not None), default=None)
    ready = latest("input_ready_ts_ns", "receive_ts_ns") if clock == "collector_receive_utc" else anchor
    # Batch processing time is measured. These features were not available historically.
    return {
        "event_ts_ns": latest("event_ts_ns"), "publish_ts_ns": latest("publish_ts_ns", "exchange_publish_ts_ns"),
        "receive_ts_ns": latest("receive_ts_ns"), "input_ready_ts_ns": ready,
        "processing_ts_ns": processing, "available_ts_ns": None, "replay_clock": clock, "anchor_ns": anchor,
    }


def lineage(events):
    return {"raw_refs": sorted({e.raw for e in events if e.raw}),
            "normalized_refs": sorted({e.parent for e in events if e.parent})}


def metric(scope, anchor, clock, processing, group, data, events, *, scale="M1", quality="VERIFIED_INPUT", attributes=None):
    return {**scope.identity, **stamps(events, anchor, clock, processing), **lineage(events),
            "group_id": group, "version": VERSION, "scale": scale, "quality": quality,
            "values": values_arrow(data), "attributes": attributes or {}}


@dataclass
class Bar:
    open_ns: int
    end_ns: int
    opening: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal
    events: tuple


def rollup(bars, width):
    if len(bars) != width or bars[0].open_ns % (width * MINUTE):
        return None
    if any(a.end_ns != b.open_ns for a, b in zip(bars, bars[1:])):
        return None
    return Bar(bars[0].open_ns, bars[-1].end_ns, bars[0].opening, max(b.high for b in bars),
               min(b.low for b in bars), bars[-1].close, sum((b.volume for b in bars), ZERO),
               tuple(e for b in bars for e in b.events))


class BarHistory:
    def __init__(self, lookback, warmup, thresholds):
        self.minutes = deque(maxlen=max(SCALES.values()))
        self.bars = {scale: deque(maxlen=lookback + 1) for scale in SCALES}
        self.warmup = warmup
        self.thresholds = thresholds

    def accept(self, event):
        r = event.row
        if not r["is_final"] or r["end_ts_ns"] - r["event_ts_ns"] != MINUTE:
            return []
        if self.minutes and r["event_ts_ns"] < self.minutes[-1].end_ns:
            return []  # first observed close; revisions require a new dataset
        bar = Bar(r["event_ts_ns"], r["end_ts_ns"], r["open"], r["high"], r["low"], r["close"], r["volume"], (event,))
        self.minutes.append(bar)
        updated = []
        for scale, width in SCALES.items():
            if bar.end_ns % (width * MINUTE) == 0:
                larger = rollup(list(self.minutes)[-width:], width)
                if larger:
                    recent = self.bars[scale]
                    if recent and larger.open_ns != recent[-1].end_ns:
                        recent.clear()
                    recent.append(larger)
                    updated.append(scale)
        return updated

    def inspect(self, scale, anchor):
        bars = list(self.bars[scale])
        if not bars or anchor - bars[-1].end_ns >= SCALES[scale] * MINUTE:
            return {}, {}, [], "INSUFFICIENT_HISTORY"
        bar = bars[-1]
        past = bars[:-1]
        span = bar.high - bar.low
        price = {"open": bar.opening, "high": bar.high, "low": bar.low, "close": bar.close,
                 "volume": bar.volume, "range": span, "close_location": ratio(bar.close - bar.low, span),
                 "body_fraction": ratio(abs(bar.close - bar.opening), span),
                 "return": ratio(bar.close - past[-1].close, past[-1].close) if past else None,
                 "bar_open_seconds": D(bar.open_ns) / SECOND, "bar_end_seconds": D(bar.end_ns) / SECOND,
                 "zero_volume": int(bar.volume == 0)}
        refs = [e for b in bars for e in b.events]
        if len(past) < self.warmup:
            return price, {}, refs, "INSUFFICIENT_HISTORY"
        returns = [(b.close - a.close) / a.close for a, b in zip(bars, bars[1:]) if a.close]
        center = mean(returns)
        recent_range = ratio(span, mean([b.high - b.low for b in past]))
        relative_volume = ratio(bar.volume, mean([b.volume for b in past]))
        price.update(relative_volume=relative_volume, relative_range=recent_range,
                     effort_result=ratio(relative_volume, price["body_fraction"]),
                     trailing_volatility=mean([(x - center)**2 for x in returns]).sqrt() if returns else None)
        move = bar.close - past[0].close
        old_move = past[-1].close - past[0].close
        short = bar.close - past[-1].close
        prior_step = past[-1].close - past[-2].close
        direction = sign(old_move)
        extreme = max(b.high for b in past) if direction > 0 else min(b.low for b in past)
        pullback = ratio(max(ZERO, direction * (extreme - bar.close)), abs(old_move)) if direction else None
        excursion = sum((abs(b.close - a.close) for a, b in zip(bars, bars[1:])), ZERO)
        count = 0
        for a, b in reversed(list(zip(bars, bars[1:]))):
            if not direction or sign(b.close - a.close) == direction:
                break
            count += 1
        prior_rr = ratio(past[-1].high - past[-1].low, mean([b.high-b.low for b in past[:-1]]))
        wave = {"displacement": move, "direction": sign(move), "pullback_depth": pullback,
                "pullback_seconds": count * SCALES[scale] * 60,
                "propagation": ratio(abs(move), excursion), "deceleration": max(ZERO, abs(prior_step)-abs(short)),
                "acceleration": ratio(short-prior_step, past[-1].close),
                "turn_candidate": int(sign(prior_step) * sign(short) < 0),
                "reinitiation": int(direction != 0 and sign(prior_step) == -direction and sign(short) == direction),
                "maturity": ratio(sum(sign(b.close-a.close) == direction for a,b in zip(bars,bars[1:])), len(returns)),
                "compression": int(recent_range is not None and recent_range <= self.thresholds["compression"]),
                "release": int(prior_rr is not None and prior_rr <= self.thresholds["compression"]
                               and recent_range is not None and recent_range >= self.thresholds["expansion"])}
        return price, wave, refs, "VERIFIED_INPUT"


def flow_summary(tape, span_ns, cvd):
    if not tape:
        return {}
    known = [e for e in tape if e.row["taker_side"] in {"BUY", "SELL"}]
    buy, sell = (sum((e.row["quantity"] for e in known if e.row["taker_side"] == side), ZERO)
                 for side in ("BUY", "SELL"))
    total = buy + sell
    seconds = D(span_ns) / SECOND
    direction = "BUY" if buy >= sell else "SELL"
    arrivals = [D(b.time - a.time) / SECOND for a, b in zip(tape, tape[1:])]
    return {"buy_volume": buy if known else None, "sell_volume": sell if known else None,
            "signed_volume": buy - sell if known else None, "taker_volume": total if known else None,
            "flow_imbalance": ratio(buy - sell, total), "cvd": cvd if known else None,
            "trade_count": len(tape), "trade_intensity": ratio(D(len(tape)), seconds),
            "flow_persistence": ratio(D(sum(e.row["taker_side"] == direction for e in known)), len(known)),
            "burst_peak": max(Counter(e.time // SECOND for e in tape).values()),
            "interarrival_seconds": mean(arrivals), "unknown_side_count": len(tape) - len(known)}


def mid(row):
    return (row["best_bid"] + row["best_ask"]) / 2


def top_ofi(before, now):
    bid = (now["bid_size"] if now["best_bid"] >= before["best_bid"] else ZERO)
    bid -= before["bid_size"] if now["best_bid"] <= before["best_bid"] else ZERO
    ask = (now["ask_size"] if now["best_ask"] <= before["best_ask"] else ZERO)
    ask -= before["ask_size"] if now["best_ask"] >= before["best_ask"] else ZERO
    return bid - ask


def fresh_quote(event, anchor):
    if event is None or not 0 <= anchor - event.time <= BOOK_RECENCY_NS:
        return False
    r = event.row
    return publication_fresh_at(r.get("publish_ts_ns"), r["receive_ts_ns"], anchor,
                                max_lag_ns=PUBLICATION_LAG_NS, clock_uncertainty_ns=CLOCK_UNCERTAINTY_NS)


def accepted_book(event, key):
    return BookAsOf([event.row], instrument_key=key).at(event.time) is not None


def cross_compatible(a, b):
    fields = ("base", "quote", "settle", "market_type")
    return (a.get("venue") and b.get("venue") and a["venue"] != b["venue"]
            and all(a.get(k) and a[k] == b.get(k) for k in fields)
            and a["base"] == "XAUT" and a["market_type"] == "perpetual")


class DepthState:
    def __init__(self, params):
        self.params = params
        self.quote = None
        self.origin = {}
        self.changes = deque()
        self.recovery = None
        self.censor_time = None
        self.last_event = None

    def advance(self, event, key):
        r = event.row
        previous = self.quote
        same_segment = bool(self.last_event and self.last_event.row["stream_epoch"] == r["stream_epoch"]
                            and event.time - self.last_event.time <= BOOK_GAP_NS)
        compatible = (previous is not None and same_segment and r.get("kind") == "delta")
        if r.get("reason") in {"duplicate", "before_snapshot"}:
            return
        eligible = accepted_book(event, key)
        if not compatible or not eligible:
            if self.recovery is not None and self.recovery["done"] is None:
                self.censor_time = event.time
            self.recovery = None
            self.changes.clear()
            if not same_segment or r["kind"] in {"snapshot","boundary"} or r["state"]=="INVALID":
                self.origin.clear()
        self.last_event=event
        for side, price, size in r.get("updates", ()):
            if size:
                self.origin[side, price] = event
            else:
                self.origin.pop((side, price), None)
        self.quote = event if eligible else None
        if self.quote is None or not compatible:
            return
        before = previous.row
        b, a = levels(before), levels(r)
        depletion = sum((max(ZERO, b[k]-a[k]) for k in b.keys() & a.keys()), ZERO)
        refill = sum((max(ZERO, a[k]-b[k]) for k in b.keys() & a.keys()), ZERO)
        old_depth, depth = sum(b.values(), ZERO), sum(a.values(), ZERO)
        old_spread = before["best_ask"] - before["best_bid"]
        spread = r["best_ask"] - r["best_bid"]
        deficit = ratio(max(ZERO, old_depth - depth), old_depth)
        if self.recovery is None or self.recovery["done"] is not None:
            if deficit is not None and deficit >= D(self.params["thresholds"]["depth_deficit"]):
                self.recovery = {"time": event.time, "depth": old_depth, "spread": old_spread,
                                 "done": None, "refs": [previous, event]}
        if self.recovery and self.recovery["done"] is None and spread <= self.recovery["spread"]:
            self.recovery["done"] = event
        migration = ratio(sum((p*q for (_,p),q in a.items()),ZERO), depth)
        old_center = ratio(sum((p*q for (_,p),q in b.items()),ZERO), old_depth)
        self.changes.append((event, previous, top_ofi(before, r), depletion, refill, deficit,
                             migration-old_center if migration is not None and old_center is not None else None,
                             sign(mid(r)-mid(before))))
        self.trim(event.time)

    def trim(self, anchor):
        cutoff = anchor - self.params["depth_observation_seconds"] * SECOND
        while self.changes and self.changes[0][0].time < cutoff:
            self.changes.popleft()

    def observe(self, anchor, tick_size, flow):
        if not fresh_quote(self.quote, anchor):
            return {}
        self.trim(anchor)
        e, r = self.quote, self.quote.row
        top = mid(r)
        spread = r["best_ask"] - r["best_bid"]
        rows = levels(r)
        max_age = self.params["depth_observation_seconds"] * SECOND
        tracked = {key: q for key, q in rows.items() if key in self.origin and anchor-self.origin[key].time <= max_age}
        bid, ask = (sum((q for (s,_),q in tracked.items() if s == side),ZERO) for side in ("bid","ask"))
        band = top * D(self.params["depth_band_bps"]) / BPS
        changes = list(self.changes)
        off = {"M03": ({"mid": top, "bid": r["best_bid"], "ask": r["best_ask"], "bid_size": r["bid_size"],
                        "ask_size": r["ask_size"], "spread": spread, "spread_bps": ratio(spread*BPS,top),
                        "spread_ticks": ratio(spread, tick_size), "bbo_age_seconds": D(anchor-e.time)/SECOND,
                        "bbo_imbalance": ratio(r["bid_size"]-r["ask_size"],r["bid_size"]+r["ask_size"])}, [e])}
        if tracked or changes:
            off["M04"] = ({"ofi": sum((c[2] for c in changes), ZERO) if changes else None,
                          "bid_depth": bid if tracked else None, "ask_depth": ask if tracked else None,
                          "depth_imbalance": ratio(bid-ask,bid+ask), "scoped_levels": len(tracked),
                          "uncertain_levels": len(rows)-len(tracked),
                          "band_depth": sum((q for (_,p),q in tracked.items() if abs(p-top)<=band),ZERO) if tracked else None,
                          "depth_migration": changes[-1][6] if changes else None},
                          [e,*[self.origin[k] for k in tracked],*[x for c in changes for x in c[:2]]])
        if changes:
            delta, aggressor = changes[-1], sign(flow.get("signed_volume"))
            off["M05"] = ({"depletion": sum((c[3] for c in changes), ZERO),
                          "replenishment": sum((c[4] for c in changes), ZERO),
                          "depth_deficit": delta[5], "refill_persistence": ratio(D(sum(c[4]>0 for c in changes)),len(changes)),
                          "sweep_like": int(bool(delta[3] > 0 and aggressor and delta[7] == aggressor))},
                          [x for c in changes for x in c[:2]])
        if self.recovery is not None:
            episode = self.recovery
            if anchor - episode["time"] > max_age:
                if episode["done"] is None:
                    self.censor_time = anchor
                self.recovery = None
            else:
                done = episode["done"]
                off["M07"] = ({"spread_normalization_seconds": D(done.time-episode["time"])/SECOND if done else None,
                              "recovery_elapsed_seconds": D(anchor-episode["time"])/SECOND,
                              "recovery_completeness": ratio(sum(rows.values(),ZERO),episode["depth"]),
                              "recovery_censored": 0}, [*episode["refs"],e,*([done] if done else [])])
        if "M07" not in off and self.censor_time == anchor:
            off["M07"] = ({"recovery_censored": 1}, [e])
        return off


def levels(row):
    return {(side,p): q for side, p, q in row.get("levels", ())}


def auction_summary(tape, reference, prior_vwap, wave, band_bps):
    if not tape or reference is None:
        return {}, {}
    amounts = defaultdict(Decimal)
    for item in tape:
        amounts[item.row["price"]] += item.row["quantity"]
    volume = sum(amounts.values(), ZERO)
    vwap = ratio(sum((p*q for p,q in amounts.items()),ZERO),volume)
    width = reference * band_bps / BPS
    near = [e for e in tape if abs(e.row["price"] - reference) <= width]
    share = ratio(sum((e.row["quantity"] for e in near),ZERO),volume)
    return ({"vwap": vwap, "reference": reference, "near_volume_share": share, "volume_at_price_bins": len(amounts),
             "near_span_seconds": D(near[-1].time-near[0].time)/SECOND if near else ZERO,
             "value_migration_bps": ratio((vwap-prior_vwap)*BPS,prior_vwap) if prior_vwap else None,
             "rejection_observed": int(bool(near and abs(tape[-1].row["price"]-reference)>width)),
             "auction_compression": wave.get("compression"), "auction_release": wave.get("release")},
            {"volume_at_price": json.dumps([[str(p),str(q)] for p,q in sorted(amounts.items())], separators=(",",":"))})


def state_dimensions(v, quality, contracts):
    h = contracts["thresholds"]
    form = lambda value, up, down: up if sign(value) > 0 else down if sign(value) < 0 else "Ổn định"
    return {
        "price": form(v["return"],"Tăng","Giảm") if v.get("return") is not None else "Thiếu lịch sử",
        "flow": form(v["flow_imbalance"],"Nghiêng mua","Nghiêng bán") if v.get("flow_imbalance") is not None else "Thiếu flow",
        "liquidity": ("Suy giảm" if v.get("depth_deficit", ZERO) >= D(h["depth_deficit"]) else "Có L2")
        if v.get("depth_deficit") is not None else "Chưa đủ L2",
        "impact": "Có đáp ứng" if v.get("impact_efficiency") is not None else "Chưa đủ đầu vào",
        "volatility": ("Nới" if v["relative_range"] >= D(h["expansion"]) else "Trong vùng")
        if v.get("relative_range") is not None else "Warm-up",
        "auction": "Có giao dịch quanh mốc" if v.get("near_volume_share") else "Chưa xác định",
        "cross_venue": "Có đồng quan sát" if v.get("cross_spread_bps") is not None else "Thiếu cặp",
        "futures": "Có snapshot" if v.get("mark_index_bps") is not None else "Chưa ghép",
        "options": "Có mẫu native" if v.get("mark_iv") is not None else "Chưa ghép",
        "quality": quality,
    }


class PeerIndex:
    def __init__(self, scope):
        self.events = [e for e in sorted(scope.events, key=lambda e:(e.time,e.tie))
                       if e.kind == "book" and e.row.get("reason") not in {"duplicate","before_snapshot"}]
        self.keys = [e.time for e in self.events]
        self.allowed = [accepted_book(e,scope.key) for e in self.events]

    def at(self, anchor):
        i = bisect_right(self.keys,anchor)-1
        if i >= 0 and self.allowed[i] and fresh_quote(self.events[i],anchor):
            return self.events[i]
        return None


def timelines(scope):
    last = max((e.time for e in scope.events),default=0)
    first = min((e.time for e in scope.events),default=last)
    end = min(scope.end_ns,last) if scope.end_ns is not None else last
    start = max(scope.start_ns,first) if scope.start_ns is not None else first
    events = [e for e in scope.events if e.time <= end]
    if scope.tick_ns and (scope.clock == "collector_receive_utc" or not any(e.kind=="bar" for e in events)):
        if max(0,end-start)//scope.tick_ns > 110_000:
            raise ValueError("Replay vượt giới hạn số mốc; chọn phạm vi hẹp hơn.")
        first = (start+scope.tick_ns-1)//scope.tick_ns*scope.tick_ns
        events.extend(Event(t,"tick",{},"") for t in range(first,end+1,scope.tick_ns))
    order = {"instrument":0,"futures":1,"options":1,"book":2,"trade":3,"bar":4,"tick":5}
    return groupby(sorted(events, key=lambda e:(e.time,order[e.kind],e.tie)), key=lambda e:e.time)


def context_values(event, previous, scope):
    r = event.row
    if event.kind == "instrument":
        return "M10", {"dated_expiry_seconds": D(r["expiry_ts_ns"])/SECOND if r.get("expiry_ts_ns") else None,
                       "tick_size": r.get("tick_size")}, {"record":"dated_metadata","quote":r.get("quote") or "",
                                                        "settle":r.get("settle") or ""}, "VERIFIED_INPUT"
    if event.kind == "futures":
        mark,index = r.get("mark_price"),r.get("index_price")
        oi,unit = r.get("open_interest"),r.get("open_interest_unit")
        old = previous.row if previous else {}
        change = (oi-old["open_interest"] if oi is not None and old.get("open_interest") is not None
                  and unit and old.get("open_interest_unit")==unit else None)
        return "M10", {"mark":mark,"index":index,"mark_index_bps":ratio((mark-index)*BPS,index) if mark and index else None,
                       "perp_premium":r.get("premium"),"open_interest":oi,"oi_change":change,
                       "funding":r.get("funding_rate"),"funding_hours":r.get("funding_period_hours"),
                       "next_funding_seconds":D(r["next_funding_ns"])/SECOND if r.get("next_funding_ns") else None},
    if event.kind == "options":
        bid,ask = r.get("bid_price"),r.get("ask_price")
        two = bool(bid and ask and 0 < bid < ask and (r.get("bid_size") or 0)>0 and (r.get("ask_size") or 0)>0)
        known = bool(two and r.get("native_quote_ts_ns") is not None and r.get("quality")=="VALID_QUOTE")
        strike,underlying = r.get("strike"),r.get("underlying_price")
        return "M12", {**{k:r.get(k) for k in ("strike","bid_iv","ask_iv","mark_iv","delta","gamma","theta","vega","open_interest")},
                       "expiry_seconds":D(r["expiry_ts_ns"])/SECOND if r.get("expiry_ts_ns") else None,
                       "quoted_spread":ask-bid if two else None,
                       "native_quote_age_seconds":D(r["quote_age_ns"])/SECOND if known and r.get("quote_age_ns") is not None else None,
                       "moneyness":ratio(strike-underlying,underlying) if strike and underlying else None,
                       "quote_two_sided":int(two),"quote_eligible":int(known)}


def option_context(rows):
    if not rows:
        return {}
    observed=[e.row for e in rows]
    strike_count=len({r.get("strike") for r in observed if r.get("strike") is not None})
    expiry_count=len({r.get("expiry_ts_ns") for r in observed if r.get("expiry_ts_ns") is not None})
    groups=defaultdict(list)
    for row in observed:
        terms=row.get("option_terms",{})
        comparable=[terms.get(k) for k in ("base","quote","settle","quantity_unit","contract_multiplier","underlying_reference")]
        bid,ask=row.get("bid_price"),row.get("ask_price")
        if (all(comparable) and row.get("quality")=="VALID_QUOTE" and row.get("native_quote_ts_ns") is not None
                and bid and ask and 0<bid<ask and (row.get("bid_size") or 0)>0 and (row.get("ask_size") or 0)>0
                and row.get("mark_iv") is not None):
            groups[(*comparable,row.get("option_type"))].append(row)
    surface=defaultdict(set)
    term=defaultdict(set)
    for key,contracts in groups.items():
        for row in contracts:
            if row.get("strike") is not None and row.get("expiry_ts_ns") is not None:
                surface[key,row["expiry_ts_ns"]].add(row["strike"])
                term[key,row["strike"]].add(row["expiry_ts_ns"])
    return {"observed_strikes":strike_count,"observed_expiries":expiry_count,
            "comparable_surface_strikes":max(map(len,surface.values())) if surface else None,
            "comparable_term_expiries":max(map(len,term.values())) if term else None}



def simulate(scope, *, peer=None, contexts=(), processing=None):
    """Yield (NOW measurements, states) one anchor at a time, with no outcome inputs."""
    cfg = config()["parameters"]
    thresholds = {k:D(v) for k,v in cfg["thresholds"].items()}
    barh = BarHistory(cfg["lookback"],cfg["warmup"],thresholds)
    book = DepthState(cfg)
    pidx = PeerIndex(peer) if peer and cross_compatible(scope.metadata,peer.metadata) else None
    trades = deque()
    cvd = ZERO
    previous_flow = None
    previous_vwap = None
    previous_auction_refs = []
    previous_mid = None
    previous_pair = None
    previous_sensors = {}
    contextual={}
    if scope.clock=="collector_receive_utc" and scope.tick_ns:
        streams={
            "futures":[event for ctx in contexts if ctx.key==scope.key for event in ctx.events
                      if event.kind=="futures" and event.row.get("mark_price") is not None],
            "options":[event for ctx in contexts if ctx.venue==scope.venue and ctx.metadata.get("base")=="XAUT"
                      for event in ctx.events if event.kind=="options" and event.row.get("mark_iv") is not None],
        }
        for k,items in streams.items():
            ordered=sorted(items,key=lambda event:event.time)
            contextual[k]=([event.time for event in ordered],ordered)
    processing = processing if processing is not None else time_ns()
    for anchor, events in timelines(scope):
        observations = []
        states = []
        scales = set()
        emit = False
        visible_trades = []
        batch=list(events)
        option_batch=[event for event in batch if event.kind=="options"]
        option_stats=option_context(option_batch)
        for e in batch:
            if e.kind=="tick":
                emit = True
            elif e.kind=="bar":
                scales.update(barh.accept(e))
                emit |= bool(scales)
            elif e.kind=="book":
                book.advance(e,scope.key)
            elif e.kind=="trade":
                if scope.clock!="collector_receive_utc" or publication_fresh_at(
                    e.row.get("exchange_publish_ts_ns",e.row.get("publish_ts_ns")),e.time,e.time,
                    max_lag_ns=PUBLICATION_LAG_NS,clock_uncertainty_ns=CLOCK_UNCERTAINTY_NS):
                    visible_trades.append(e)
            else:
                sensor = (e.kind,e.row.get("channel"),e.row.get("instrument_key"))
                old = previous_sensors.get(sensor)
                payload = context_values(e,old,scope)
                previous_sensors[sensor]=e
                group,numeric = payload[:2]
                if e.kind=="options":
                    numeric={**numeric,**option_stats}
                attrs = payload[2] if len(payload)>2 else {
                    "sensor": e.row.get("channel") or e.kind, "quote":scope.metadata.get("quote") or "",
                    "settle":scope.metadata.get("settle") or "", "option_type":e.row.get("option_type") or "",
                    "oi_unit":e.row.get("open_interest_unit") or "UNKNOWN",
                    "surface": ("PARTIAL_NATIVE_ONLY" if not option_stats.get("comparable_surface_strikes")
                                else "COMPARABLE_SNAPSHOT") if e.kind=="options" else "",
                    "hedge_assumptions": ("Giả định long gamma: phản ứng hedge có thể ngược chiều; giả định short gamma: "
                                          "có thể cùng chiều. Dấu và vị thế thực chưa biết.") if e.kind=="options" else "",
                    "liquidations": "SUBSCRIBED_NO_EVENT_OBSERVED" if e.kind=="futures" else "",
                }
                quality = payload[3] if len(payload)>3 else (
                    "PARTIAL" if e.kind=="options" and not numeric.get("quote_eligible") else "VERIFIED_INPUT")
                proof=[e,*([old] if old else []),*option_batch]
                row=metric(scope,anchor,scope.clock,processing,group,numeric,proof,quality=quality,attributes=attrs)
                row["instrument_key"]=e.row["instrument_key"]
                observations.append(row)
        if scope.clock=="collector_receive_utc":
            for e in visible_trades:
                trades.append(e)
                cvd += {"BUY":1,"SELL":-1}.get(e.row["taker_side"],0)*e.row["quantity"]
        if emit:
            window = MINUTE if scope.clock=="archive_event_utc_simulated" else cfg["flow_seconds"]*SECOND
            threshold = anchor-window
            if scope.clock=="collector_receive_utc":
                while trades and trades[0].time <= threshold:
                    trades.popleft()
            else:
                while trades and trades[0].time < anchor-SCALES["H1"]*MINUTE:
                    trades.popleft()
            tape = [t for t in trades if t.time>=threshold]
            flow = flow_summary(tape,window,cvd)
            if flow:
                flow["flow_reversal"] = int(sign(previous_flow)*sign(flow["flow_imbalance"])<0)
                flow["flow_pause"] = 0
            elif scope.clock=="archive_event_utc_simulated" and barh.bars["M1"] and (
                    barh.bars["M1"][-1].end_ns==anchor and barh.bars["M1"][-1].volume==0):
                flow = dict.fromkeys(("buy_volume","sell_volume","signed_volume","taker_volume","trade_count","trade_intensity"),ZERO)
                flow["cvd"]=cvd
            elif previous_flow is not None and scope.clock=="collector_receive_utc":
                flow["flow_pause"] = 1
            quote_data = book.observe(anchor,scope.metadata.get("tick_size"),flow)
            is_live = scope.clock=="collector_receive_utc"
            if not scope.tick_ns:
                requested = scales
            elif is_live:
                requested = scales | {"M1"}
            else:
                requested = {"M1"} | scales
            for scale in sorted(requested,key=SCALES.get):
                price,wave,bar_sources,pquality = barh.inspect(scale,anchor)
                package = {}
                if price:
                    package["M01"]=(price,bar_sources,pquality,{})
                if flow and scale=="M1":
                    package["M02"]=(flow,tape or (bar_sources if "trade_count" in flow else []),
                                    "VERIFIED_INPUT" if tape or "trade_count" in flow else "PARTIAL",
                                    {"aggregation":tape[0].row["aggregation"] if tape else "UNOBSERVED",
                                     "native_unit":tape[0].row.get("native_quantity_unit") or "UNKNOWN" if tape else "UNKNOWN"})
                elif scale!="M1" and scale in scales and not is_live:
                    width=SCALES[scale]*MINUTE
                    large_tape=[t for t in trades if anchor-width<=t.time<anchor]
                    if large_tape:
                        package["M02"]=(flow_summary(large_tape,width,cvd),large_tape,"VERIFIED_INPUT",
                                        {"aggregation":large_tape[0].row["aggregation"]})
                if wave:
                    directions = {s:sign(barh.inspect(s,anchor)[1].get("direction")) for s in SCALES}
                    available = {d for d in directions.values() if d}
                    wave["scale_disagreement"] = int(len(available)>1) if sum(bool(d) for d in directions.values())>=2 else None
                    wave_refs = bar_sources+[
                        ref for s,d in directions.items() if d and s!=scale for ref in barh.inspect(s,anchor)[2]]
                    package["M08"]=(wave,wave_refs,pquality,{})
                if scale=="M1":
                    for group,(data,refs) in quote_data.items():
                        package[group]=(data,refs,"VERIFIED_INPUT",{})
                    if "M03" not in quote_data and book.quote is not None:
                        package["M03"]=({"mid":None,"spread_bps":None,
                                        "bbo_age_seconds":D(anchor-book.quote.time)/SECOND},
                                       [book.quote],"STALE",{})
                    if "M05" in package:
                        data,refs,quality,attrs=package["M05"]
                        package["M05"]=(data,refs+(tape if data["sweep_like"] else []),quality,attrs)
                    history = barh.bars["M1"]
                    reference = history[-2].close if len(history)>=2 else None
                    auction, attrs = auction_summary(tape,reference,previous_vwap,wave,D(cfg["depth_band_bps"]))
                    if auction:
                        package["M09"]=(auction,tape+bar_sources+previous_auction_refs,"VERIFIED_INPUT",attrs)
                        previous_vwap=auction["vwap"]
                        previous_auction_refs=tape
                    if "M03" in quote_data:
                        quote = book.quote
                        current = package["M03"][0]["mid"]
                        if previous_mid and previous_mid[1].row["stream_epoch"]==quote.row["stream_epoch"] and (
                                quote.time-previous_mid[1].time<=BOOK_GAP_NS):
                            move = current-previous_mid[0]
                            impact = {"mid_displacement":move,"absolute_displacement":abs(move),
                                      "signed_displacement":move*sign(flow["signed_volume"]) if flow.get("signed_volume") is not None else None,
                                      "impact_efficiency":ratio(abs(move),flow.get("taker_volume")),
                                      "effort_result_efficiency":ratio(abs(move),flow.get("taker_volume"))}
                            package["M06"]=(impact,[quote,previous_mid[1],*tape],"VERIFIED_INPUT",{})
                        previous_mid=(current,quote)
                        other = pidx.at(anchor) if pidx else None
                        if other:
                            peer_mid=mid(other.row)
                            rel = current-peer_mid
                            peer_age = D(quote.time-other.time)/SECOND
                            comparable = previous_pair and (anchor-previous_pair[2]<=BOOK_GAP_NS and
                                previous_pair[3].row["stream_epoch"]==quote.row["stream_epoch"] and
                                previous_pair[4].row["stream_epoch"]==other.row["stream_epoch"])
                            cross = {"cross_spread_bps":ratio(rel*BPS,peer_mid),"cross_displacement":rel,
                                     "relative_return":((current-previous_pair[0])/previous_pair[0]-
                                                        (peer_mid-previous_pair[1])/previous_pair[1]) if comparable else None,
                                     "relative_displacement":rel-(previous_pair[0]-previous_pair[1]) if comparable else None,
                                     "receive_delta_seconds":peer_age,"clock_uncertainty_seconds":D(CLOCK_UNCERTAINTY_NS)/SECOND}
                            package["M11"]=(cross,[quote,other,*previous_pair[3:5]] if comparable else [quote,other],
                                            "VERIFIED_INPUT",{"peer":other.row["instrument_key"]})
                            previous_pair=(current,peer_mid,anchor,quote,other)
                    else:
                        previous_mid=None
                combined = {k:v for data,_,_,_ in package.values() for k,v in data.items()}
                source = [e for _,refs,_,_ in package.values() for e in refs]
                if scope.start_ns is not None and anchor<scope.start_ns:
                    continue
                for group,(data,refs,quality,attrs) in package.items():
                    observations.append(metric(scope,anchor,scope.clock,processing,group,data,refs,scale=scale,
                                               quality=quality,attributes=attrs))
                quality = ("INSUFFICIENT_HISTORY" if not price or pquality!="VERIFIED_INPUT" else "VERIFIED_INPUT")
                dimensions=state_dimensions(combined,quality,cfg)
                for k,(clocks,items) in contextual.items():
                    i=bisect_right(clocks,anchor)-1
                    if i>=0 and anchor-clocks[i]<=cfg["flow_seconds"]*SECOND:
                        dimensions[k]="Snapshot native cùng venue" if k=="options" else "Snapshot đúng mã"
                        source.append(items[i])
                states.append({**scope.identity,**stamps(source,anchor,scope.clock,processing),**lineage(source),
                               "scale":scale,"dimensions":dimensions,
                               "values":values_arrow(combined),"epoch":book.quote.row["stream_epoch"]
                               if "M03" in quote_data else (None if is_live else scope.session),
                               "groups":{k:v[2] for k,v in package.items()},"capabilities":scope.capabilities})
            if flow.get("flow_imbalance") is not None:
                previous_flow=flow["flow_imbalance"]
        if scope.clock!="collector_receive_utc":
            for e in visible_trades:
                trades.append(e)
                cvd += {"BUY":1,"SELL":-1}.get(e.row["taker_side"],0)*e.row["quantity"]
        if scope.start_ns is None or anchor>=scope.start_ns:
            yield observations,states
