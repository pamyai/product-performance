import marimo

__generated_with = "0.25.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo
    import duckdb
    import altair as alt
    import json
    import os
    import polars as pl

    return alt, duckdb, json, mo, os, pl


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

    For the café's product R&D and marketing teams. Describe a drink idea in your own words,
    or pick a drink and options yourself, and see how that drink, each option and the exact
    combination have sold over the last 12 months and what a cup earns at today's ingredient
    prices: before you put a new item on the menu, or choose which drink to feature in a promotion.
    """)
    return


@app.cell
def _(ask):
    # The drinks on the menu and the options, each with its ID, straight from the database.
    # Only coffee and tea: the product is for drink ideas, and the options only go on drinks.
    menu_choices = {}
    for _row in ask(
        "SELECT prod_id, prod_name FROM menu WHERE prod_cat IN ('coffee', 'tea') ORDER BY prod_name"
    ).iter_rows(named=True):
        menu_choices[_row["prod_name"]] = _row["prod_id"]

    option_choices = {}
    for _row in ask("SELECT option_id, option_name FROM options ORDER BY option_name").iter_rows(named=True):
        option_choices[_row["option_name"]] = _row["option_id"]
    return menu_choices, option_choices


@app.cell
def _(json, menu_choices, mo, option_choices, os):
    # The AI step, built like section 3 of notebook 09: the model reads the idea and
    # replies with JSON, our code checks every name against the database, and only then
    # do the names become IDs for the queries.
    from dotenv import load_dotenv

    _env_file = mo.notebook_dir() / ".env"
    if _env_file.exists():              # on my computer; on Render the key is in the settings
        load_dotenv(_env_file, override=True)

    MODEL = "deepseek/deepseek-v4.1-flash-1017"
    INSTRUCTIONS = (
        "A café's product developer describes a drink idea. Reply with JSON only, with three keys: "
        '"drink", exactly one of these drinks: ' + ", ".join(menu_choices)
        + ", or null when none of them fits the idea; "
        '"options", a list of the extras they asked for, each exactly one of these: '
        + ", ".join(option_choices) + "; "
        '"not_on_menu", a list with one object for each ingredient or extra they asked for that '
        'matches none of the drinks or extras above, with two keys: "asked", in their own words, and '
        '"closest", the most similar extra from the list above, or null when none is similar. '
        "Use an empty list when there are none."
    )

    def get_key():
        """The OpenRouter key, without spaces or quotes pasted around it by mistake."""
        return os.environ.get("OPENROUTER_API_KEY", "").strip().strip('"').strip("'")

    def read_json(text):
        """Turn the model's reply into a dictionary. Models sometimes wrap JSON in a code block."""
        text = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
        return json.loads(text)

    def ask_model_for_drink(idea):
        """Send the idea to the model and return what it read, as a dictionary."""
        import anthropic

        _client = anthropic.Anthropic(api_key=get_key(), base_url="https://openrouter.ai/api")
        _reply = _client.messages.create(
            model=MODEL,
            max_tokens=400,
            thinking={"type": "disabled"},
            system=INSTRUCTIONS,
            messages=[{"role": "user", "content": idea}],
        )
        _text = ""
        for _block in _reply.content:
            if _block.type == "text":
                _text = _text + _block.text
        try:
            _values = read_json(_text)
        except json.JSONDecodeError:
            return {"not JSON": _text}
        if not isinstance(_values, dict):
            return {"not a JSON object": _text}
        return _values

    def check_drink(values):
        """Return a list of problems with what the model wrote. An empty list means we can use it."""
        problems = []
        _drink = values.get("drink")
        if _drink is not None and _drink not in menu_choices:
            problems.append(f"not a drink on the menu: {_drink!r}")
        _options = values.get("options", [])
        if not isinstance(_options, list):
            problems.append(f"the options are not a list: {_options!r}")
        else:
            for _option in _options:
                if _option not in option_choices:
                    problems.append(f"not an option in the database: {_option!r}")
        _missing = values.get("not_on_menu", [])
        if not isinstance(_missing, list):
            problems.append(f"not_on_menu is not a list: {_missing!r}")
        else:
            for _item in _missing:
                if not isinstance(_item, dict) or not isinstance(_item.get("asked"), str):
                    problems.append(f"not_on_menu has an item without 'asked': {_item!r}")
                elif _item.get("closest") is not None and _item.get("closest") not in option_choices:
                    problems.append(f"the closest option is not in the database: {_item.get('closest')!r}")
        return problems

    return MODEL, ask_model_for_drink, check_drink, get_key


@app.cell
def _(mo):
    idea_box = mo.ui.text(
        placeholder="e.g. iced latte with oat milk, vanilla and an extra shot",
        label="Your drink idea",
        full_width=True,
    )
    read_button = mo.ui.run_button(label="Read my idea")
    mo.hstack([idea_box, read_button], widths=[5, 1], align="end")
    return idea_box, read_button


@app.cell
def _(ask_model_for_drink, check_drink, get_key, idea_box, mo, read_button):
    # Runs only when the button is clicked. ai_pick stays None when there is nothing to use.
    ai_pick = None
    _message = mo.md("_Type an idea and click **Read my idea**, or pick a drink and options below._")
    if read_button.value and idea_box.value.strip() != "":
        if get_key() == "":
            _message = mo.callout(
                mo.md("The AI step needs `OPENROUTER_API_KEY`. Pick a drink below instead."), kind="warn"
            )
        else:
            _problems = []
            _values = {}
            try:
                _values = ask_model_for_drink(idea_box.value)
                _problems = check_drink(_values)
            except Exception as _error:
                if type(_error).__name__ == "AuthenticationError":
                    # Say what the key looks like, without showing it, so the one on Render
                    # can be compared with the one in .env. A class key is about 73 characters
                    # and starts with sk-or-.
                    _key = get_key()
                    _problems = [
                        "OpenRouter did not accept the API key (check OPENROUTER_API_KEY). "
                        f"The key here is {len(_key)} characters long and "
                        + ("starts with sk-or-" if _key.startswith("sk-or-") else "does not start with sk-or-")
                    ]
                else:
                    _problems = [f"the model could not be reached ({type(_error).__name__})"]

            # Anything the café does not sell, with the closest option we do sell.
            _missing_lines = []
            for _item in _values.get("not_on_menu", []) if not _problems else []:
                if _item.get("closest"):
                    _missing_lines.append(f"**{_item['asked']}** (closest we sell: {_item['closest']})")
                else:
                    _missing_lines.append(f"**{_item['asked']}** (nothing similar on our menu)")
            _missing_text = ""
            if _missing_lines:
                _missing_text = (
                    "\n\nNot on our menu, so there is no sales history for: "
                    + "; ".join(_missing_lines)
                    + ". Add the closest option below to see its sales as a stand-in."
                )

            if _problems:
                _message = mo.callout(
                    mo.md("The AI step could not read that: " + "; ".join(_problems) + ". Pick a drink below instead."),
                    kind="warn",
                )
            elif _values.get("drink") is None:
                _message = mo.callout(
                    mo.md("Nothing on our drinks menu fits that idea, so there is no sales history to show."
                          + _missing_text + " Pick a drink below to compare."),
                    kind="warn",
                )
            else:
                ai_pick = _values
                _lines = f"Read as **{_values['drink']}**"
                if _values.get("options"):
                    _lines = _lines + " with **" + ", ".join(_values["options"]) + "**"
                _message = mo.callout(mo.md(_lines + ". You can change it below." + _missing_text), kind="success")
    _message
    return (ai_pick,)


@app.cell
def _(ai_pick, menu_choices, mo, option_choices):
    # The pickers start from what the AI step read, and the person can still change them.
    if ai_pick is None:
        _start_drink = "Latte"
        _start_options = []
    else:
        _start_drink = ai_pick["drink"]
        _start_options = ai_pick.get("options", [])

    product_pick = mo.ui.dropdown(options=menu_choices, value=_start_drink, label="Drink")
    option_pick = mo.ui.multiselect(options=option_choices, value=_start_options, label="Options")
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
def _(exact_combo, mo, option_summary, pl, product_summary):
    _row = product_summary.row(0, named=True)
    _cards = mo.hstack(
        [
            mo.stat(value=f"{_row['cups_sold']:,}", label="Cups sold", caption="with any options, or none"),
            mo.stat(value=f"{_row['customers']:,}", label="Customers", caption="who bought it at least once"),
            mo.stat(value=f"${_row['revenue']:,.2f}", label="Revenue", caption="the drink only, without options"),
            mo.stat(value=f"${_row['margin']:,.2f}", label="Margin", caption="the drink only, without options"),
            mo.stat(
                value=f"{exact_combo['exact_combo_cups'][0]:,}",
                label="Cups of this exact combination",
                caption="this drink with exactly these options, nothing more",
            ),
        ],
        justify="start",
        gap=2,
    )
    if option_summary is None:
        _options_view = mo.md("_Pick one or more options to see how they sold on this drink._")
    else:
        # Plain numbers and readable headings, and how often each option goes on this drink.
        _options_view = option_summary.select(
            pl.col("option").alias("Option"),
            pl.col("times_added").cast(pl.Int64).alias("Times added"),
            (100 * pl.col("times_added").cast(pl.Float64) / float(_row["cups_sold"]))
            .round(1)
            .alias("% of this drink's cups"),
            pl.col("revenue").cast(pl.Float64).alias("Revenue ($)"),
            pl.col("margin").cast(pl.Float64).alias("Margin ($)"),
        )
    mo.vstack([
        mo.md(f"### {_row['drink']}: sales over the last 12 months"),
        _cards,
        mo.md("### Options on this drink"),
        _options_view,
    ])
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
    def get_ingredient_costs(prod_id, option_ids):
        """The tracked ingredients in a drink with these options, priced then and now."""
        return ask(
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
        [prod_id, option_ids, option_ids, BASE_MONTH],
    )

    def get_menu_price_cost(prod_id, option_ids):
        """The menu price and the cost the database has for a drink with these options."""
        return ask(
        """
        SELECT m.prod_price + COALESCE(SUM(op.option_price), 0) AS menu_price,
               m.prod_cost + COALESCE(SUM(op.option_cost), 0) AS recorded_cost
        FROM menu m
        LEFT JOIN options op ON list_contains(?, op.option_id)
        WHERE m.prod_id = ?
        GROUP BY m.prod_price, m.prod_cost
        """,
        [option_ids, prod_id],
    )

    def price_and_cost_today(prod_id, option_ids):
        """Menu price, cost in the base month, and cost today for a drink with these options.
        Today's cost = the recorded cost, moved by the change in the tracked ingredients."""
        _menu = get_menu_price_cost(prod_id, option_ids)
        _costs = get_ingredient_costs(prod_id, option_ids)
        _cost_base = 0.0
        _cost_latest = 0.0
        for _row in _costs.iter_rows(named=True):
            _cost_base = _cost_base + float(_row["cost_base"])
            _cost_latest = _cost_latest + float(_row["cost_latest"])
        _recorded = float(_menu["recorded_cost"][0])
        return {
            "price": float(_menu["menu_price"][0]),
            "cost_then": _recorded,
            "cost_today": _recorded + (_cost_latest - _cost_base),
        }

    ingredient_costs = get_ingredient_costs(product_pick.value, list(option_pick.value))
    combo_money = price_and_cost_today(product_pick.value, list(option_pick.value))
    return BASE_MONTH, combo_money, ingredient_costs, price_and_cost_today


@app.cell
def _(BASE_MONTH, ai_pick, ask, combo_money, ingredient_costs, mo, option_choices, option_pick, pl):
    _price = combo_money["price"]
    _recorded_cost = combo_money["cost_then"]
    _cost_today = combo_money["cost_today"]
    _margin_then = _price - _recorded_cost
    _margin_today = _price - _cost_today

    if len(ingredient_costs) == 0:
        _ingredients_view = mo.md(
            "_None of the tracked ingredients (coffee, milk, sugar) are in this item, "
            "so its cost has not moved with market prices._"
        )
    else:
        _ingredients_view = ingredient_costs.select(
            pl.col("part").alias("From"),
            pl.col("ingredient").alias("Ingredient"),
            pl.col("amount").cast(pl.Float64).alias("Amount per cup"),
            pl.col("unit").alias("Unit"),
            pl.col("price_base").cast(pl.Float64).alias(f"Price {BASE_MONTH[:7]} ($)"),
            pl.col("price_latest").cast(pl.Float64).alias("Latest price ($)"),
            pl.col("latest_month").alias("Latest month"),
            pl.col("cost_base").cast(pl.Float64).alias(f"Cost per cup {BASE_MONTH[:7]} ($)"),
            pl.col("cost_latest").cast(pl.Float64).alias("Cost per cup now ($)"),
        )

    # What the idea asked for that the café does not sell has no cost data, so it is not in
    # the numbers above. Say so, and show what its closest option would add as a stand-in.
    _chosen_names = []
    for _name, _id in option_choices.items():
        if _id in option_pick.value:
            _chosen_names.append(_name)
    _not_counted = []
    if ai_pick is not None:
        for _item in ai_pick.get("not_on_menu", []):
            _closest = _item.get("closest")
            if _closest is None:
                _not_counted.append(f"- **{_item['asked']}**: no cost data, and nothing similar on the menu.")
            elif _closest in _chosen_names:
                _not_counted.append(
                    f"- **{_item['asked']}**: no cost data. Its closest option, **{_closest}**, "
                    "is in the numbers above as a stand-in."
                )
            else:
                _stand_in = ask(
                    "SELECT option_price, option_cost FROM options WHERE option_name = ?", [_closest]
                ).row(0, named=True)
                _not_counted.append(
                    f"- **{_item['asked']}**: no cost data. Its closest option, **{_closest}**, would add "
                    f"${float(_stand_in['option_price']):.2f} to the price and "
                    f"${float(_stand_in['option_cost']):.2f} to the cost. "
                    "Add it in Options above to include it as a stand-in."
                )
    if _not_counted:
        _not_counted_view = mo.callout(
            mo.md("**Not included in the cost above:**\n\n" + "\n".join(_not_counted)), kind="warn"
        )
    else:
        _not_counted_view = mo.md("")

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
            _not_counted_view,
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


@app.cell
def _(mo):
    summary_button = mo.ui.run_button(label="Write a summary")
    mo.vstack([mo.md("### Summary for R&D and marketing"), summary_button])
    return (summary_button,)


@app.cell
def _(ask, combo_money, exact_combo, option_choices, option_pick, option_summary, price_and_cost_today, product_pick, product_summary, ai_pick):
    # Everything the summary may say, computed by our code. The model only puts it into words.
    _drink = product_summary["drink"][0]
    _cups = int(product_summary["cups_sold"][0])
    _customers = int(product_summary["customers"][0])
    _plain = price_and_cost_today(product_pick.value, [])
    _plain_margin = _plain["price"] - _plain["cost_today"]
    _combo_margin = combo_money["price"] - combo_money["cost_today"]

    _chosen = []
    for _name, _id in option_choices.items():
        if _id in option_pick.value:
            _chosen.append(_name)

    _facts = [
        f"Drink: {_drink}. Options chosen: {', '.join(_chosen) if _chosen else 'none'}.",
        f"The plain {_drink} sold {_cups} cups to {_customers} customers in the last 12 months.",
        f"Plain {_drink}: menu price ${_plain['price']:.2f}, margin per cup at today's ingredient prices ${_plain_margin:.2f}.",
    ]

    # The first and the last six months of sales, to show which way the drink is going.
    _halves = ask(
        """
        SELECT CAST(SUM(ol.line_qty) FILTER (WHERE o.order_datetime <  s.mid) AS INTEGER) AS first_half,
               CAST(SUM(ol.line_qty) FILTER (WHERE o.order_datetime >= s.mid) AS INTEGER) AS second_half
        FROM order_line ol
        JOIN orders o ON o.order_id = ol.order_id
        CROSS JOIN (SELECT MIN(order_datetime) + INTERVAL 6 MONTH AS mid FROM orders) s
        WHERE ol.prod_id = ?
        """,
        [product_pick.value],
    ).row(0, named=True)
    _facts.append(
        f"Cups sold in the first 6 months: {_halves['first_half'] or 0}; in the last 6 months: {_halves['second_half'] or 0}."
    )

    if _chosen:
        _facts.append(
            f"With the options: menu price ${combo_money['price']:.2f}, margin per cup today ${_combo_margin:.2f}, "
            f"which is ${abs(_combo_margin - _plain_margin):.2f} {'more' if _combo_margin >= _plain_margin else 'less'} "
            f"per cup than the plain {_drink}."
        )
        _added = {}
        if option_summary is not None:
            for _row in option_summary.iter_rows(named=True):
                _added[_row["option"]] = int(_row["times_added"])
        for _name in _chosen:
            _n = _added.get(_name, 0)
            _facts.append(f"{_name} was added to {_n} of the {_cups} cups ({round(100 * _n / _cups) if _cups else 0}%).")
        _exact = int(exact_combo["exact_combo_cups"][0])
        _facts.append(
            f"Customers ordered this exact combination {_exact} times ({round(100 * _exact / _cups) if _cups else 0}% of the cups)."
        )

    if ai_pick is not None:
        for _item in ai_pick.get("not_on_menu", []):
            _facts.append(f"Not on the menu, so no sales or cost data: {_item['asked']}.")

    summary_facts = " ".join(_facts)
    return (summary_facts,)


@app.cell
def _(MODEL, get_key, mo, summary_button, summary_facts):
    import re

    def numbers_not_given(text, facts):
        """Every number in the summary that the facts do not contain. Not always wrong, but our code did not compute it."""
        _numbers = [_n.rstrip(",.") for _n in re.findall(r"\d[\d,.]*", text)]
        return [_n for _n in _numbers if _n not in facts]

    def write_summary(facts):
        """Ask the model to explain the facts in a few sentences."""
        import anthropic

        _client = anthropic.Anthropic(api_key=get_key(), base_url="https://openrouter.ai/api")
        _reply = _client.messages.create(
            model=MODEL,
            max_tokens=300,
            thinking={"type": "disabled"},
            system=(
                "You write for a café's product R&D and marketing teams. In 3 or 4 sentences, say how this "
                "drink idea is likely to do compared with the plain drink: its sales and which way they are "
                "going, how often customers already add these options, and the margin per cup, and whether "
                "these numbers make it a good candidate to feature in a promotion. "
                "Use only the numbers given, and compute no new ones. "
                "Say plainly when the evidence is thin, such as an option or a combination that was rarely ordered, "
                "or an ingredient with no data."
            ),
            messages=[{"role": "user", "content": facts}],
        )
        _text = ""
        for _block in _reply.content:
            if _block.type == "text":
                _text = _text + _block.text
        return _text.strip()

    if not summary_button.value:
        _view = mo.md("_Click **Write a summary** for a few sentences on how this drink idea compares with the plain drink._")
    elif get_key() == "":
        _view = mo.callout(mo.md("The summary needs `OPENROUTER_API_KEY`."), kind="warn")
    else:
        try:
            _summary = write_summary(summary_facts)
            _extra = numbers_not_given(_summary, summary_facts)
            _note = ""
            if _extra:
                _note = "\n\n_Check before you use it: these numbers are not in the facts our code computed: " + ", ".join(_extra) + "._"
            _view = mo.vstack([
                mo.callout(mo.md(_summary + _note), kind="info"),
                mo.accordion({"The facts the model was given": mo.md(summary_facts)}),
            ])
        except Exception as _error:
            _view = mo.callout(mo.md(f"The summary could not be written ({type(_error).__name__})."), kind="warn")
    _view
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    _Sales come from the Babson Bean Café database (12 months of orders, generated for
    the course database project). Ingredient prices are monthly market prices from FRED,
    Federal Reserve Bank of St. Louis: coffee (PCOFFOTMUSDM), whole milk (APU0000709112)
    and sugar (APU0000715211). Recipe amounts are the café's own estimates.
    The AI step and the summary use DeepSeek through OpenRouter._
    """)
    return


if __name__ == "__main__":
    app.run()