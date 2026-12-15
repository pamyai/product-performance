"""Download monthly market prices of the café's main ingredients from FRED
and save them as db/data/ingredient_price.csv.

Run it from the root folder of the repository:
    uv run python db/get_prices.py

Source: Federal Reserve Bank of St. Louis, FRED (https://fred.stlouisfed.org).
No API key is needed for the CSV download.
"""
import csv
from pathlib import Path

import requests

DATA = Path(__file__).parent / "data"
START = "2024-01-01"  # keep only the months the product uses

# ingredient_id -> (FRED series, how to turn FRED's number into dollars per unit)
# Coffee comes in US cents per pound, so it is divided by 100.
# Milk (dollars per gallon) and sugar (dollars per pound) are already in dollars.
SERIES = {
    1: ("PCOFFOTMUSDM", 100),   # coffee, Other Mild Arabica
    2: ("APU0000709112", 1),    # milk, fresh, whole, per gallon
    3: ("APU0000715211", 1),    # sugar, white, per pound
}


def download_series(series_id):
    """Return FRED's monthly observations for one series as a list of (date, text value)."""
    _url = "https://fred.stlouisfed.org/graph/fredgraph.csv"
    _response = requests.get(_url, params={"id": series_id, "cosd": START}, timeout=30)
    _response.raise_for_status()
    _lines = _response.text.strip().splitlines()
    _rows = []
    for _line in _lines[1:]:            # the first line is the header
        _date, _value = _line.split(",")
        _rows.append((_date, _value))
    return _rows


def build_price_rows():
    """Turn every series into rows of ingredient_id, price_month, price_usd."""
    _rows = []
    for _ingredient_id, (_series_id, _divide_by) in SERIES.items():
        _observations = download_series(_series_id)
        _skipped = 0
        for _date, _value in _observations:
            if _value == "" or _value == ".":   # FRED writes a missing month as "." or blank
                _skipped += 1
                continue
            _price = round(float(_value) / _divide_by, 4)
            _rows.append([_ingredient_id, _date, _price])
        print(f"{_series_id}: {len(_observations)} months downloaded, {_skipped} skipped (no value)")
    return _rows


def save_prices(rows):
    with open(DATA / "ingredient_price.csv", "w", newline="") as _f:
        _writer = csv.writer(_f)
        _writer.writerow(["ingredient_id", "price_month", "price_usd"])
        _writer.writerows(rows)
    print(f"ingredient_price.csv: {len(rows)} rows")


if __name__ == "__main__":
    save_prices(build_price_rows())
