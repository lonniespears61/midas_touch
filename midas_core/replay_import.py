"""Normalized offline CSV adapter; vendor conversion is separate."""
import csv
from datetime import date, datetime
from decimal import Decimal
from .zero_dte_replay import Contract, Quote, QuoteBook

def load_quotes(stream):
    reader=csv.DictReader(stream)
    required={"expiration","strike","right","timestamp","bid","ask","bid_size","ask_size","underlying"}
    if not reader.fieldnames or not required.issubset(reader.fieldnames):
        raise ValueError("missing normalized quote fields")
    quotes=[]
    for row in reader:
        if row["underlying"]!="SPY":
            raise ValueError("SPY only")
        quotes.append(Quote(Contract(date.fromisoformat(row["expiration"]),Decimal(row["strike"]),row["right"]),datetime.fromisoformat(row["timestamp"]),Decimal(row["bid"]),Decimal(row["ask"]),int(row["bid_size"]),int(row["ask_size"])))
    if not quotes:
        raise ValueError("empty quote input")
    return QuoteBook(quotes)
