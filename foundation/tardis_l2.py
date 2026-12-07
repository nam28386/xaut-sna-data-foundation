"""Bounded Tardis incremental L2 ingestion and causal replay."""

from collections import Counter
import csv
from datetime import date, datetime, timezone
from decimal import Decimal
from itertools import groupby
import gzip
import io
import re
from time import monotonic
from urllib.parse import urljoin, urlsplit

import httpx

from .archive import SourceError
from .book import levels
from .raw import digest

HEADER=("exchange","symbol","timestamp","local_timestamp","is_snapshot","side","price","amount")
REDIRECT="s3.us-east-1.wasabisys.com"
MAX_COMPRESSED=8*1024**2
MAX_EXPANDED=32*1024**2
MAX_ROWS=300_000
EXCHANGES={"bybit":"/bybit/", "binance-futures":"/binance-futures/", "binance":"/binance/"}


def sample_url(exchange,day):
    if exchange not in EXCHANGES or day.day!=1 or day>=datetime.now(timezone.utc).date():
        raise ValueError("Chỉ hỗ trợ mẫu XAUTUSDT ngày đầu tháng đã kết thúc.")
    return f"https://datasets.tardis.dev/v1/{exchange}/incremental_book_L2/{day:%Y/%m/%d}/XAUTUSDT.csv.gz"


def download_sample(client,exchange,day,*,destination_authorized=False):
    url=sample_url(exchange,day)
    if not destination_authorized:
        raise SourceError("BLOCKED_PENDING_HOST_APPROVAL")
    deadline=monotonic()+20
    for hop in range(2):
        try:
            with client.stream("GET",url,follow_redirects=False,timeout=10,
                               headers={"Accept-Encoding":"identity"}) as response:
                if response.status_code in {301,302,303,307,308} and hop==0:
                    target=urlsplit(urljoin(url,response.headers.get("location","")))
                    expected=f"/{exchange}/incremental_book_L2/{day:%Y/%m/%d}/XAUTUSDT.csv.gz"
                    if (target.scheme!="https" or target.netloc!=REDIRECT or not target.path.endswith(expected)
                            or target.path.count("..") or "%" in target.path):
                        raise SourceError("UNEXPECTED_TARDIS_REDIRECT")
                    url=target.geturl()
                    continue
                if response.status_code in {401,403,451}:
                    raise SourceError("BLOCKED_PENDING_HOST_APPROVAL" if hop else "PROVIDER_ACCESS_BLOCKED")
                if response.status_code!=200 or response.headers.get("Content-Encoding","identity")!="identity":
                    raise SourceError("TARDIS_HTTP_OR_ENCODING",response.status_code)
                body=bytearray()
                for chunk in response.iter_raw(chunk_size=64*1024):
                    if monotonic()>deadline:
                        raise SourceError("TRANSPORT_FAILURE")
                    if len(body)+len(chunk)>MAX_COMPRESSED:
                        raise SourceError("RESPONSE_LIMIT")
                    body.extend(chunk)
                return bytes(body)
        except httpx.ProxyError:
            raise SourceError("BLOCKED_PENDING_HOST_APPROVAL") from None
        except httpx.TransportError:
            raise SourceError("TRANSPORT_FAILURE") from None
    raise SourceError("UNEXPECTED_TARDIS_REDIRECT")


class LimitedReader(io.RawIOBase):
    def __init__(self,source,limit):
        self.source=source
        self.remaining=limit

    def readable(self):
        return True

    def readinto(self,target):
        data=self.source.read(min(len(target),self.remaining+1))
        self.remaining-=len(data)
        if self.remaining<0:
            raise ValueError("Tardis vượt giới hạn giải nén.")
        target[:len(data)]=data
        return len(data)


def l2_rows(payload,exchange,day):
    sample_url(exchange,day)
    if not 0<len(payload)<=MAX_COMPRESSED:
        raise ValueError("Kích thước gzip không hợp lệ.")
    start=int(datetime(day.year,day.month,day.day,tzinfo=timezone.utc).timestamp())*10**6
    with gzip.GzipFile(fileobj=io.BytesIO(payload)) as source:
        reader=io.TextIOWrapper(io.BufferedReader(LimitedReader(source,MAX_EXPANDED)),encoding="utf-8-sig")
        records=csv.reader(reader)
        if tuple(next(records,()))!=HEADER:
            raise ValueError("Schema Tardis không đúng incremental_book_L2.")
        for line,values in enumerate(records,2):
            if line>MAX_ROWS+1 or len(values)!=8:
                raise ValueError("Số dòng Tardis vượt giới hạn hoặc thiếu trường.")
            v,s,event,recv,snapshot,side,price,amount=values
            if (v!=exchange or s!="XAUTUSDT" or not re.fullmatch(r"[0-9]{16,17}",event)
                    or not re.fullmatch(r"[0-9]{16,17}",recv) or snapshot not in {"true","false"}
                    or side not in {"bid","ask"} or not start<=int(event)<start+86_400_000_000):
                raise ValueError("Sai nguồn, địa chỉ công cụ, clock µs hoặc trường Tardis.")
            yield (int(event)*1000,int(recv)*1000,snapshot=="true"),(line,side,price,amount)


def replay_tardis(payload,exchange,day,*,compressed_sha=None):
    sha=digest(payload)
    if compressed_sha is not None and sha!=compressed_sha.lower():
        raise ValueError("Checksum gzip Tardis không khớp.")
    bids,asks={},{}
    synced=False
    prior=None
    previous_stamp=None
    epoch=0
    for (event,recv,snapshot),group in groupby(l2_rows(payload,exchange,day),key=lambda row:row[0]):
        batch=[row[1] for row in group]
        reason="applied"
        if previous_stamp is not None and recv<previous_stamp:
            synced=False
            reason="provider_receive_regression"
        if snapshot:
            bids.clear()
            asks.clear()
            synced=True
            epoch+=1
        for line,side,price,size in batch:
            levels(bids if side=="bid" else asks,[[price,size]])
        bid=max(bids,default=None) if synced else None
        ask=min(asks,default=None) if synced else None
        if bid is not None and ask is not None and bid>=ask:
            synced=False
            reason="crossed_or_locked"
        state=("READY_TWO_SIDED" if synced and bid is not None and ask is not None else
               "BOOTSTRAP_ONE_SIDED" if synced else "RECOVERING")
        if not synced:
            bid=ask=None
        yield {"event_ts_ns":event,"provider_receive_ts_ns":recv,"receive_ts_ns":None,"sequence":None,
               "snapshot":snapshot,"epoch":epoch,"state":state,"reason":reason,"previous_state":prior,
               "best_bid":bid,"best_ask":ask,"bid_size":bids.get(bid),"ask_size":asks.get(ask),
               "raw_sha256":sha,"first_csv_line":batch[0][0],"last_csv_line":batch[-1][0]}
        previous_stamp=recv
        prior=state


def summarize(rows):
    counts=Counter()
    intervals=[]
    for r in rows:
        counts[r["state"]]+=1
        if not intervals or (intervals[-1]["state"],intervals[-1]["epoch"],intervals[-1]["reason"])!=(
                r["state"],r["epoch"],r["reason"]):
            intervals.append({"state":r["state"],"epoch":r["epoch"],"reason":r["reason"],
                              "first_csv_line":r["first_csv_line"],"from_provider_receive_ns":r["provider_receive_ts_ns"]})
        intervals[-1]["last_csv_line"]=r["last_csv_line"]
        intervals[-1]["to_provider_receive_ns"]=r["provider_receive_ts_ns"]
    return {"frames":sum(counts.values()),"states":dict(counts),"intervals":intervals,
            "sequence_continuity":"UNPROVEN_PROVIDER_FORMAT"}
