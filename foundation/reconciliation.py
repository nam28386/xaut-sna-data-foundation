"""Diagnose Binance USD-M minute discrepancies using the provider's execution IDs."""

from collections import defaultdict
from decimal import Decimal


MINUTE_MS = 60_000
ZERO = Decimal(0)


def execution_minute_audit(bars, aggregates, executions):
    """Explain timing differences without changing any source timestamps or volumes.

    Inputs are native UTC milliseconds. An explanation requires contiguous
    constituent IDs and exact agreement on price, side, and aggregate quantity.
    """
    tape = {}
    execution_volume = defaultdict(Decimal)
    execution_count = defaultdict(int)
    for record in executions:
        identity = int(record["id"])
        if identity in tape:
            raise ValueError("Duplicate native execution ID")
        quantity = Decimal(record["qty"])
        stamp = int(record["time"])
        tape[identity] = (stamp, quantity, Decimal(record["price"]), record["is_buyer_maker"].lower())
        minute = stamp // MINUTE_MS * MINUTE_MS
        execution_volume[minute] += quantity
        execution_count[minute] += 1

    agg_volume = defaultdict(Decimal)
    confirmed_adjustment = defaultdict(Decimal)
    groups = []
    seen_aggregates = set()
    linked = set()
    unverified_groups = 0
    for record in aggregates:
        identity = int(record["agg_trade_id"])
        if identity in seen_aggregates:
            raise ValueError("Duplicate native aggregate ID")
        seen_aggregates.add(identity)
        minute = int(record["transact_time"]) // MINUTE_MS * MINUTE_MS
        quantity = Decimal(record["quantity"])
        agg_volume[minute] += quantity
        first = int(record["first_trade_id"])
        last = int(record["last_trade_id"])
        if not 0 <= first <= last or last - first >= len(tape):
            unverified_groups += 1
            continue
        ids = range(first, last + 1)
        if any(i not in tape or i in linked for i in ids):
            unverified_groups += 1
            continue
        matched = [tape[i] for i in ids]
        price = Decimal(record["price"])
        side = record["is_buyer_maker"].lower()
        if sum((leg[1] for leg in matched), ZERO) != quantity or any(
                leg[2] != price or leg[3] != side for leg in matched):
            unverified_groups += 1
            continue
        linked.update(ids)
        quantities = defaultdict(Decimal)
        for instant, size, _, _ in matched:
            quantities[instant // MINUTE_MS * MINUTE_MS] += size
        if set(quantities) != {minute}:
            confirmed_adjustment[minute] -= quantity
            for leg_minute, size in quantities.items():
                confirmed_adjustment[leg_minute] += size
            groups.append({"aggregate_id": identity, "first_trade_id": first, "last_trade_id": last,
                           "native_timestamp_ms": int(record["transact_time"]),
                           "first_execution_ms": matched[0][0], "last_execution_ms": matched[-1][0],
                           "quantity_by_minute": {str(k): str(v) for k, v in sorted(quantities.items())}})

    discrepancies = []
    bar_minutes = set()
    execution_volume_mismatches = 0
    execution_count_mismatches = 0
    for bar in bars:
        minute = int(bar["open_time"])
        if minute in bar_minutes or minute % MINUTE_MS or int(bar["close_time"]) != minute + MINUTE_MS - 1:
            raise ValueError("Invalid native M1 boundaries")
        bar_minutes.add(minute)
        volume = Decimal(bar["volume"])
        execution_delta = volume - execution_volume[minute]
        count_delta = int(bar["count"]) - execution_count[minute]
        execution_volume_mismatches += int(execution_delta != 0)
        execution_count_mismatches += int(count_delta != 0)
        difference = volume - agg_volume[minute]
        if difference:
            remainder = difference - confirmed_adjustment[minute]
            discrepancies.append({"minute_ms": minute, "bar_minus_aggregate": str(difference),
                                  "bar_minus_executions": str(execution_delta),
                                  "bar_count_minus_executions": count_delta,
                                  "timing_explanation": str(confirmed_adjustment[minute]),
                                  "unexplained": str(remainder),
                                  "status": "EXPLAINED" if remainder == execution_delta == 0 else "QUARANTINED"})
    return {"execution_rows": len(tape), "aggregate_rows": len(seen_aggregates), "bar_rows": len(bar_minutes),
            "unverified_aggregate_groups": unverified_groups, "unlinked_execution_ids": len(tape) - len(linked),
            "execution_volume_mismatches": execution_volume_mismatches,
            "execution_count_mismatches": execution_count_mismatches,
            "execution_minutes_without_bars": len(execution_volume.keys() - bar_minutes),
            "boundary_groups": groups, "aggregate_discrepancies": discrepancies}
