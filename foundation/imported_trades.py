"""Readers for retained execution archives without changing their native tape semantics."""

import csv
from datetime import datetime, timezone
from decimal import Decimal
import gzip
from io import BytesIO, TextIOWrapper
import re
import zipfile

from .raw import digest

LIMIT=32*1024**2


def imported_trades(payload, *, archive_type, day, instrument_key, raw_ref, expected_sha):
    if digest(payload)!=expected_sha:
        raise ValueError("Checksum archive không khớp.")
    start=int(datetime(day.year,day.month,day.day,tzinfo=timezone.utc).timestamp())*10**9
    bybit=archive_type=="bybit-trades"
    if archive_type not in {"bybit-trades","binance-executions"}:
        raise ValueError("Loại tape lịch sử chưa được hỗ trợ.")
    if bybit:
        with gzip.GzipFile(fileobj=BytesIO(payload)) as stream:
            body=stream.read(LIMIT+1)
    else:
        with zipfile.ZipFile(BytesIO(payload)) as archive:
            expected=f"XAUTUSDT-trades-{day}.csv"
            members=archive.infolist()
            if len(members)!=1 or members[0].filename!=expected or members[0].file_size>LIMIT:
                raise ValueError("ZIP execution không đúng mã, ngày hoặc giới hạn.")
            with archive.open(members[0]) as stream:
                body=stream.read(LIMIT+1)
    if len(body)>LIMIT:
        raise ValueError("Tape giải nén vượt giới hạn.")
    fields=("timestamp","symbol","side","size","price","trdMatchID") if bybit else (
        "id","price","qty","time","is_buyer_maker")
    reader=csv.DictReader(TextIOWrapper(BytesIO(body),encoding="utf-8-sig"))
    if not reader.fieldnames or not set(fields)<=set(reader.fieldnames) or len(set(reader.fieldnames))!=len(reader.fieldnames):
        raise ValueError("Schema tape lịch sử không hợp lệ.")
    seen=set()
    for line,row in enumerate(reader,2):
        if len(seen)>=750_000 or None in row or any(row[f] is None for f in fields):
            raise ValueError("Tape vượt giới hạn dòng hoặc có dòng không hợp lệ.")
        stamp=Decimal(row["timestamp" if bybit else "time"])*(10**9 if bybit else 10**6)
        price,qty=Decimal(row["price"]),Decimal(row["size" if bybit else "qty"])
        trade=row["trdMatchID" if bybit else "id"]
        side=row["side"].upper() if bybit else {"true":"SELL","false":"BUY"}.get(row["is_buyer_maker"].lower())
        if (not stamp.is_finite() or stamp!=int(stamp) or not start<=stamp<start+86400*10**9
                or not price.is_finite() or not qty.is_finite() or min(price,qty)<=0
                or not trade or trade in seen or side not in {"BUY","SELL"}
                or (bybit and row["symbol"]!="XAUTUSDT") or (not bybit and not re.fullmatch("[0-9]+",trade))):
            raise ValueError("Tape sai đơn vị, mã, ngày, phía giao dịch hoặc ID trùng.")
        seen.add(trade)
        yield {"raw_ref":raw_ref,"csv_line":line,"archive_sha256":expected_sha,"instrument_key":instrument_key,
               "timestamp_unit":"decimal_seconds" if bybit else "ms","event_ts_ns":int(stamp),"receive_ts_ns":None,
               "available_ts_ns":None,"native_quantity_unit":"XAUT","native_trade_id":trade,
               "native_id_scope":"bybit_archive_trade" if bybit else "binance_archive_execution",
               "first_trade_id":None,"last_trade_id":None,"price":price,"quantity":qty,"taker_side":side,
               "aggregation":"as_reported" if bybit else "individual"}
    if not seen:
        raise ValueError("Tape trống.")
