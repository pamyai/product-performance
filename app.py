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
               CAST(SUM(ol.line_qty) AS INTEGER) AS cups_sold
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


@app.cell
def _(ask, option_pick, product_pick):
    # The month the sales data starts. The cost in the menu is taken as right for this month,
    # and the market prices tell us how much the tracked ingredients have moved since.
    BASE_MONTH = "2025-11-01"

    # The join: product_ingredient (the recipe) -> ingredient (its name and unit)
    #   -> ingredient_price twice: once for the base month, once for the latest month FRED has.
    # The recipe rows come from the chosen drink (menu) and from the chosen options.
    # option_swap says which drink ingredient an option replaces, such as oat milk for whole milk.
    ingredient_costs = ask(
        """
        WITH recipe AS (
            SELECT m.prod_name AS part, pi.ingredient_id, pi.amount
            FROM product_ingredient pi
            JOIN menu m ON m.prod_id = pi.prod_id
            WHERE pi.prod_id = ?
              -- leave out an ingredient that a chosen option replaces (oat milk for whole milk)
              AND pi.ingredient_id NOT IN (
                  SELECT sw.ingredient_id
                  FROM option_swap sw
                  WHERE list_contains(?, sw.option_id)
              )
            UNION ALL
            SELECT op.option_name AS part, pi.ingredient_id, pi.amount
            FROM product_ingredient pi
            JOIN options op ON op.option_id = pi.option_id
            WHERE list_contains(?, pi.option_id)
        ),
        latest AS (
            SELECT ingredient_id, MAX(price_month) AS latest_month
            FROM ingredient_price
            GROUP BY ingredient_id
        )
        SELECT r.part,
               i.ingredient_name AS ingredient,
               r.amount,
               i.unit,
               p0.price_usd AS price_base,
               p1.price_usd AS price_latest,
               l.latest_month,
               ROUND(r.amount * p0.price_usd, 4) AS cost_base,
               ROUND(r.amount * p1.price_usd, 4) AS cost_latest
        FROM recipe r
        JOIN ingredient i ON i.ingredient_id = r.ingredient_id
        JOIN latest l ON l.ingredient_id = r.ingredient_id
        JOIN ingredient_price p0 ON p0.ingredient_id = r.ingredient_id
                                AND p0.price_month = CAST(? AS DATE)
        JOIN ingredient_price p1 ON p1.ingredient_id = r.ingredient_id
                                AND p1.price_month = l.latest_month
        ORDER BY r.part, i.ingredient_name
        """,
        [product_pick.value, list(option_pick.value), list(option_pick.value), BASE_MONTH],
    )

    # The menu price and the cost the database has for the drink and the chosen options.
    menu_price_cost = ask(
        """
        SELECT m.prod_price + COALESCE(SUM(op.option_price), 0) AS menu_price,
               m.prod_cost + COALESCE(SUM(op.option_cost), 0) AS recorded_cost
        FROM menu m
        LEFT JOIN options op ON list_contains(?, op.option_id)
        WHERE m.prod_id = ?
        GROUP BY m.prod_price, m.prod_cost
        """,
        [list(option_pick.value), product_pick.value],
    )
    return BASE_MONTH, ingredient_costs, menu_price_cost


@app.cell
def _(BASE_MONTH, ingredient_costs, menu_price_cost, mo):
    _price = float(menu_price_cost["menu_price"][0])
    _recorded_cost = float(menu_price_cost["recorded_cost"][0])

    # Add up how much the tracked ingredients cost then and now, one recipe row at a time.
    _cost_base = 0.0
    _cost_latest = 0.0
    for _row in ingredient_costs.iter_rows(named=True):
        _cost_base = _cost_base + float(_row["cost_base"])
        _cost_latest = _cost_latest + float(_row["cost_latest"])

    # Today's cost = the recorded cost, moved by the change in the tracked ingredients.
    _cost_today = _recorded_cost + (_cost_latest - _cost_base)
    _margin_then = _price - _recorded_cost
    _margin_today = _price - _cost_today

    if len(ingredient_costs) == 0:
        _ingredients_view = mo.md(
            "_None of the tracked ingredients (coffee, milk, sugar) are in this item, "
            "so its cost has not moved with market prices._"
        )
    else:
        _ingredients_view = ingredient_costs

    mo.vstack(
        [
            mo.md(f"### Cost at today's market prices (vs {BASE_MONTH[:7]})"),
            mo.hstack(
                [
                    mo.stat(value=f"${_price:,.2f}", label="Menu price"),
                    mo.stat(value=f"${_recorded_cost:,.2f}", label=f"Cost in {BASE_MONTH[:7]}"),
                    mo.stat(value=f"${_cost_today:,.2f}", label="Cost today"),
                    mo.stat(
                        value=f"${_margin_today:,.2f}",
                        label="Margin per cup today",
                        caption=f"{_margin_today - _margin_then:+.2f} vs {BASE_MONTH[:7]}",
                    ),
                ],
                justify="start",
                gap=2,
            ),
            _ingredients_view,
        ]
    )
    return


@app.cell
def _(BASE_MONTH, alt, ask, ingredient_costs):
    _names = list(set(ingredient_costs["ingredient"].to_list()))

    # Each ingredient's price as a percent of its price in the base month, so the three
    # can share one chart even though they are in different units.
    _trend = ask(
        """
        SELECT i.ingredient_name AS ingredient,
               p.price_month,
               CAST(ROUND(100 * p.price_usd / b.price_usd, 1) AS DOUBLE) AS price_index
        FROM ingredient_price p
        JOIN ingredient i ON i.ingredient_id = p.ingredient_id
        JOIN ingredient_price b ON b.ingredient_id = p.ingredient_id
                               AND b.price_month = CAST(? AS DATE)
        WHERE list_contains(?, i.ingredient_name)
        ORDER BY ingredient, p.price_month
        """,
        [BASE_MONTH, _names],
    )
    alt.Chart(_trend).mark_line(point=True).encode(
        x=alt.X("price_month:T", title="Month"),
        y=alt.Y("price_index:Q", title=f"Price ({BASE_MONTH[:7]} = 100)", scale=alt.Scale(zero=False)),
        color=alt.Color("ingredient:N", title="Ingredient"),
        tooltip=["ingredient", "price_month", "price_index"],
    ).properties(title="Market price of the ingredients in this item", width=600, height=250)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    _Sales come from the Babson Bean Café database (12 months of orders, generated for
    the course database project). Ingredient prices are monthly market prices from FRED,
    Federal Reserve Bank of St. Louis: coffee (PCOFFOTMUSDM), whole milk (APU0000709112)
    and sugar (APU0000715211). Recipe amounts are the café's own estimates._
    """)
    return


if __name__ == "__main__":
    app.run()
