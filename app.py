import marimo

__generated_with = "0.25.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo
    import duckdb
    import altair as alt

    return alt, duckdb, mo


@app.cell
def _(duckdb, mo):
    database = mo.notebook_dir() / "db" / "database.duckdb"

    def ask(sql, params=None):
        """Run one SQL query on the café database and return a polars table."""
        with duckdb.connect(str(database), read_only=True) as _con:
            return _con.execute(sql, params or []).pl()

    return (ask,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # Babson Bean Café: Product Performance

    For the café's product R&D team. Pick a drink and the options you have in mind,
    and see how that drink, each option and the exact combination have sold over the
    last 12 months, before you put a new item on the menu.
    """)
    return


@app.cell
def _(ask, mo):
    _menu = ask("SELECT prod_id, prod_name FROM menu ORDER BY prod_name")
    _options = ask("SELECT option_id, option_name FROM options ORDER BY option_name")

    _menu_choices = {}
    for _row in _menu.iter_rows(named=True):
        _menu_choices[_row["prod_name"]] = _row["prod_id"]

    _option_choices = {}
    for _row in _options.iter_rows(named=True):
        _option_choices[_row["option_name"]] = _row["option_id"]

    product_pick = mo.ui.dropdown(options=_menu_choices, value="Latte", label="Drink")
    option_pick = mo.ui.multiselect(options=_option_choices, label="Options")
    mo.hstack([product_pick, option_pick], justify="start", gap=2)
    return option_pick, product_pick


@app.cell
def _(ask, product_pick):
    # The join: order_line (what was sold) -> menu (its cost) and -> orders (who and when).
    # A guest order (no member_id) counts as its own customer.
    product_summary = ask(
        """
        SELECT m.prod_name AS drink,
               SUM(ol.line_qty) AS cups_sold,
               COUNT(DISTINCT o.member_id)
                 + COUNT(DISTINCT CASE WHEN o.member_id IS NULL THEN o.order_id END)
                 AS customers,
               SUM(ol.line_qty * ol.line_price) AS revenue,
               SUM(ol.line_qty * (ol.line_price - m.prod_cost)) AS margin
        FROM order_line ol
        JOIN menu m ON m.prod_id = ol.prod_id
        JOIN orders o ON o.order_id = ol.order_id
        WHERE ol.prod_id = ?
        GROUP BY m.prod_name
        """,
        [product_pick.value],
    )
    return (product_summary,)


@app.cell
def _(ask, option_pick, product_pick):
    _chosen = list(option_pick.value)

    # For the chosen drink: how each chosen option sold on it.
    if len(_chosen) > 0:
        option_summary = ask(
            """
            SELECT op.option_name AS option,
                   SUM(ol.line_qty) AS times_added,
                   SUM(ol.line_qty * lo.option_price_charged) AS revenue,
                   SUM(ol.line_qty * (lo.option_price_charged - op.option_cost)) AS margin
            FROM line_option lo
            JOIN order_line ol ON ol.line_id = lo.line_id
            JOIN options op ON op.option_id = lo.option_id
            WHERE ol.prod_id = ? AND list_contains(?, lo.option_id)
            GROUP BY op.option_name
            ORDER BY times_added DESC
            """,
            [product_pick.value, _chosen],
        )
    else:
        option_summary = None

    # How many times customers already ordered this exact drink + options combination.
    exact_combo = ask(
        """
        WITH line_opts AS (
            SELECT ol.line_id,
                   ol.line_qty,
                   list_sort(list(lo.option_id) FILTER (WHERE lo.option_id IS NOT NULL)) AS opts
            FROM order_line ol
            LEFT JOIN line_option lo ON lo.line_id = ol.line_id
            WHERE ol.prod_id = ?
            GROUP BY ol.line_id, ol.line_qty
        )
        SELECT COALESCE(SUM(line_qty), 0) AS exact_combo_cups
        FROM line_opts
        WHERE COALESCE(opts, []) = list_sort(?::INTEGER[])
        """,
        [product_pick.value, _chosen],
    )
    return exact_combo, option_summary


@app.cell
def _(exact_combo, mo, option_summary, product_summary):
    _row = product_summary.row(0, named=True)
    _cards = mo.hstack(
        [
            mo.stat(value=f"{_row['cups_sold']:,}", label="Cups sold"),
            mo.stat(value=f"{_row['customers']:,}", label="Customers"),
            mo.stat(value=f"${_row['revenue']:,.2f}", label="Revenue"),
            mo.stat(value=f"${_row['margin']:,.2f}", label="Margin"),
            mo.stat(value=f"{exact_combo['exact_combo_cups'][0]:,}", label="Exact combo ordered"),
        ],
        justify="start",
        gap=2,
    )
    if option_summary is None:
        _options_view = mo.md("_Pick one or more options to see how they sold on this drink._")
    else:
        _options_view = option_summary
    mo.vstack([_cards, mo.md("### Options on this drink"), _options_view])
    return


@app.cell
def _(alt, ask, product_pick):
    _monthly = ask(
        """
        SELECT date_trunc('month', o.order_datetime) AS month,
               SUM(ol.line_qty) AS cups_sold
        FROM order_line ol
        JOIN orders o ON o.order_id = ol.order_id
        WHERE ol.prod_id = ?
        GROUP BY month
        ORDER BY month
        """,
        [product_pick.value],
    )
    alt.Chart(_monthly).mark_bar().encode(
        x=alt.X("yearmonth(month):O", title="Month"),
        y=alt.Y("cups_sold:Q", title="Cups sold"),
        tooltip=["yearmonth(month)", "cups_sold"],
    ).properties(title="Cups sold each month", width=600, height=250)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    _Sales come from the Babson Bean Café database (12 months of orders, generated for
    the course database project). Ingredient market prices and the AI step are coming next._
    """)
    return


if __name__ == "__main__":
    app.run()
