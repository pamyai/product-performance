import marimo

__generated_with = "0.25.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo
    import polars as pl

    return mo, pl


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # Checks for Product Performance

    Two checks on `app.py`, run from the root folder with `uv run marimo edit checks.py`:

    1. **The numbers are right.** Two numbers the product shows for a plain Latte, computed again
       in Python from the CSV files, with a loop, and compared with what the product's SQL gives.
    2. **The AI step is right.** Eleven drink ideas, each with its answer written down before the
       model saw it, sent through the product's own AI step, and counted.
    """)
    return


@app.cell
def _():
    # Run app.py and take its functions and results, so we check the product's own code.
    from app import app as product

    _outputs, product_defs = product.run()
    return (product_defs,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 1. The Numbers Are Right

    The product starts on a plain Latte (prod_id 3, no options).
    """)
    return


@app.cell
def _(mo, pl, product_defs):
    _data = mo.notebook_dir() / "db" / "data"
    _order_line = pl.read_csv(_data / "order_line.csv")

    # Cups of Latte sold, one order line at a time.
    _cups = 0
    for _line in _order_line.iter_rows(named=True):
        if _line["prod_id"] == 3:
            _cups = _cups + _line["line_qty"]

    _from_sql = int(product_defs["product_summary"]["cups_sold"][0])
    {"cups sold, Python loop": _cups, "cups sold, product's SQL": _from_sql, "same": _cups == _from_sql}
    return


@app.cell
def _(mo, pl, product_defs):
    _data = mo.notebook_dir() / "db" / "data"
    _menu = pl.read_csv(_data / "menu.csv")
    _recipe = pl.read_csv(_data / "product_ingredient.csv")
    _prices = pl.read_csv(_data / "ingredient_price.csv")

    # The latest month each ingredient has a price for.
    _latest = {}
    for _p in _prices.iter_rows(named=True):
        if _p["ingredient_id"] not in _latest or _p["price_month"] > _latest[_p["ingredient_id"]]:
            _latest[_p["ingredient_id"]] = _p["price_month"]

    # Price of an ingredient in a month.
    _price_of = {}
    for _p in _prices.iter_rows(named=True):
        _price_of[(_p["ingredient_id"], _p["price_month"])] = _p["price_usd"]

    # Latte's tracked ingredients: how much their cost moved from Nov 2025 to the latest month.
    _change = 0.0
    for _r in _recipe.iter_rows(named=True):
        if _r["prod_id"] == 3:
            _then = _price_of[(_r["ingredient_id"], "2025-11-01")]
            _now = _price_of[(_r["ingredient_id"], _latest[_r["ingredient_id"]])]
            _change = _change + _r["amount"] * (_now - _then)

    _latte = _menu.filter(pl.col("prod_id") == 3).row(0, named=True)
    _margin_python = round(_latte["prod_price"] - (_latte["prod_cost"] + _change), 4)

    _money = product_defs["combo_money"]
    _margin_product = round(_money["price"] - _money["cost_today"], 4)
    {
        "margin per cup today, Python loop": _margin_python,
        "margin per cup today, product": _margin_product,
        "same": abs(_margin_python - _margin_product) < 0.0001,
    }
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 2. The AI Step Is Right

    Each idea has its answer written down before the model saw it: the drink (None when nothing on the
    menu fits) and the options. A row is right when both match exactly. Running it sends 11 requests
    with the key in `.env`.
    """)
    return


@app.cell
def _():
    TEST_IDEAS = [
        ("iced latte, oat milk, vanilla, extra shot", "Iced Latte", {"Oat Milk", "Vanilla Syrup", "Extra Shot"}),
        ("a hot mocha with whipped cream on top", "Mocha", {"Whipped Cream"}),
        ("cappuccino but with almond milk", "Cappuccino", {"Almond Milk"}),
        ("cold brew with a pump of caramel", "Cold Brew", {"Caramel Syrup"}),
        ("chai latte, oatmilk, extra hot please", "Chai Latte", {"Oat Milk", "Extra Hot"}),
        ("matcha latte with hazelnut", "Matcha Latte", {"Hazelnut Syrup"}),
        ("just a plain americano", "Americano", set()),
        ("thai iced tea with light ice", "Thai Iced Tea", {"Light Ice"}),
        ("espresso with one more shot", "Espresso", {"Extra Shot"}),
        ("latte with strawberry syrup", "Latte", set()),
        ("I want a pizza", None, set()),
    ]
    len(TEST_IDEAS)
    return (TEST_IDEAS,)


@app.cell
def _(mo):
    run_tests = mo.ui.run_button(label="Run the 11 ideas through the AI step")
    run_tests
    return (run_tests,)


@app.cell
def _(TEST_IDEAS, mo, pl, product_defs, run_tests):
    mo.stop(not run_tests.value, "Click the button to run the test.")
    _ask = product_defs["ask_model_for_drink"]
    _check = product_defs["check_drink"]

    _rows = []
    for _idea, _drink, _options in TEST_IDEAS:
        try:
            _values = _ask(_idea)
            _problems = _check(_values)
        except Exception as _error:
            _values = {}
            _problems = [type(_error).__name__]
        _got_options = set(_values.get("options") or [])
        _flagged = []
        for _item in _values.get("not_on_menu") or []:
            if isinstance(_item, dict):
                _flagged.append(f"{_item.get('asked')} -> {_item.get('closest')}")
        _rows.append({
            "idea": _idea,
            "expected": f"{_drink} + {', '.join(sorted(_options)) or 'no options'}",
            "the model": f"{_values.get('drink')} + {', '.join(sorted(_got_options)) or 'no options'}",
            "not on menu": "; ".join(_flagged),
            "problems": "; ".join(_problems),
            "right": not _problems and _values.get("drink") == _drink and _got_options == _options,
        })
    test_results = pl.DataFrame(_rows)
    mo.vstack([
        mo.md(f"**{test_results['right'].sum()} of {test_results.height} right.**"),
        test_results,
    ])
    return


if __name__ == "__main__":
    app.run()
