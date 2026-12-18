# product_performance

## The Plan

Who will use it, by role, and the person outside this course who will try it.

Who will use it: Product R&D team of the cafe
person who will try it: friends who has cofee business (potential sample: Musa Chewae, running a local cafe in Pattani, Thailand), classmates from the course

What they choose or type, and what they see.
input: a product combination eg. cafe lattee with whipped cream and maple syrup
what they see: historical sales of each product elements (menu and options), unique count of customers who have ordered it before (guest orders are regarded as each unique), revenue, margin, and expected price and margin from the updated market price data of the ingredients, how many times customers already built this exact combo themselve. 



Which table holds real data, and where that data comes from. Open it yourself before you write this.

new table: ingredient_cost will take inputs from real data
prod_cost from menu table and option_cost from option table will take inputs from the new table. coffee price and market price ingredient eg. milk from here:
https://fred.stlouisfed.org/series/PCOFFOTMUSDM
https://www.bls.gov/regions/mid-atlantic/data/averageretailfoodandenergyprices_usandnortheast_table.htm

**update: 
Real data: monthly market prices from FRED, Federal Reserve Bank of St. Louis: PCOFFOTMUSDM (coffee), APU0000709112 (whole milk), APU0000715211 (sugar). Downloaded on 12/15/2026 with db/get_prices.py.

Which tables the answer comes from, at least two, and how they connect.

ingredient_cost → product_ingredient on ingredient_id → menu on prod_id
ingredient_cost → product_ingredient on ingredient_id → options on option_id
menu ->  order_line on prod_id
order_line ->  orders on order_id (for the date and member_id)
order_line ->  line_option on line_id ->  options on option_id

What the AI step does for the user.

helpful for R&D team who sometimes don't input exact data base name. eg. R&D types an idea in plain words, like "iced latte, oat milk, vanilla, extra shot." without having to type type the exact menu names ("oatmilk," "a shot"). The model maps it to prod_id and option_ids then those IDs go into SQL. The model can also flag an option that are not in the data base, like "lavender syrup," and say there's no sales history for them and return the cost of that new ingredient if available.

## How to use it

**Link:** https://product-performance.onrender.com/ (on Render's free plan it sleeps when nobody has used it for a while, so the first visit can take a minute to wake it).

**Walkthrough video:** _add the WebEx link here_

For the café's product R&D team: type a drink idea in your own words, such as *iced latte with oat milk, vanilla and an extra shot*, and click **Read my idea**, or pick a drink and options yourself. You see how that drink, each option and the exact combination have sold over the last 12 months, what a cup costs and earns at today's ingredient market prices, and anything in your idea the café does not sell yet with its closest option. Click **Write a summary** at the bottom for a few sentences comparing the idea with the plain drink.

To run it on your own computer, from the root folder: `uv sync`, `uv run python db/build.py`, then `uv run marimo run app.py`. The AI step needs `OPENROUTER_API_KEY` in `.env`.

## The person who tried it

**David Zdonik**, a Babson MBA student (not in this course) with a background in marketing analytics for consumer goods and a frequent café visitor. He opened the Render link, tried all the example inputs, then typed *iced matcha latte* and a few drinks of his own; the AI step picked the right drink and options each time.

What he asked, and what I changed after:

- *Cups sold* sounded like the cups of the exact combination he picked. I added a heading, *Latte: sales over the last 12 months*, and a line under each number: cups sold *with any options, or none*; revenue and margin *the drink only, without options*.
- The options table showed database names (`times_added`, `decimal[38,0]`). I gave it plain headings and numbers, did the same for the ingredient table, and added *% of this drink's cups*, the number marketing looks at first. His marketing view is also why I added the marketing team as a user.

Classmates also tried it in the demo on Tuesday. Their suggestions, and what I changed, are in [feedback.md](feedback.md): the drink list now has drinks only, the "exact combination" number has a clearer label, and an ingredient the café does not sell now gets its closest option as a stand-in.

## How I know these numbers are right

[checks.py](checks.py) runs `app.py` and computes two of its numbers again in plain Python, with loops over the CSV files in `db/data/`:

| Number (plain Latte) | Python loop | The product's SQL | Same |
|---|---|---|---|
| Cups sold in 12 months | 240 | 240 | yes |
| Margin per cup at today's ingredient prices | $3.6646 | $3.6646 | yes |

By hand, the margin is: coffee 0.04 lb × ($3.3514 − $4.0968) = −$0.0298, whole milk 0.08 gal × ($4.187 − $3.997) = +$0.0152, so the cost moves from $1.10 to $1.0854, and $4.75 − $1.0854 = $3.6646.

## My SQL join and my AI step

**The joins.** The [sales query](https://github.com/pamyai/product-performance/blob/main/app.py#L238) joins `order_line` to `menu` and to `orders`, so one query gives cups sold, customers (a guest order counts as one customer), revenue and margin for the chosen drink. The [cost query](https://github.com/pamyai/product-performance/blob/main/app.py#L364) is the one the product is built around: it takes the recipe rows from `product_ingredient` for the drink (through `menu`) and for each chosen option (through `options`), leaves out an ingredient an option replaces (`option_swap`: oat milk replaces whole milk), and joins `ingredient` and the real FRED prices in `ingredient_price` twice, once for Nov 2025 and once for the latest month. [`price_and_cost_today`](https://github.com/pamyai/product-performance/blob/main/app.py#L425) turns those rows into today's cost: the recorded cost, moved by how much the tracked ingredients changed. Every value from the user or the model goes in with `?`.

**The AI step** has two parts.

1. [Reading the idea](https://github.com/pamyai/product-performance/blob/main/app.py#L92). R&D people write ideas in their own words ("oatmilk", "a shot"), not the database's names ("Oat Milk", "Extra Shot"). The [instructions](https://github.com/pamyai/product-performance/blob/main/app.py#L71) give the model every drink and option from the database and ask for JSON: the drink (or null if nothing fits), the options, and anything not on the menu with its closest option. [`check_drink`](https://github.com/pamyai/product-performance/blob/main/app.py#L116) checks every name against the database before it is used; only then do the pickers start from what the model read, and the person can still change them.
2. [The summary](https://github.com/pamyai/product-performance/blob/main/app.py#L629). Our code computes every number ([the facts](https://github.com/pamyai/product-performance/blob/main/app.py#L616)): the plain drink's sales and margin, its first and last six months, how often each option is already added, the exact combination, and the margin with the options. The model only puts them into words, and [`numbers_not_given`](https://github.com/pamyai/product-performance/blob/main/app.py#L624) lists any number in the summary that our code did not compute, so the reader knows what to check.

**Testing the AI step.** [checks.py](checks.py) sends 11 ideas whose answers I wrote down first, through the product's own AI step:**11 of 11 right** (drink and options both exact), including *cold brew with a pump of caramel* and *I want a pizza* (no drink).

## The verification question

The first version of the AI step read *I want a pizza* as an **Americano**. I knew it was wrong because a pizza is not a drink, and the café has nothing like it. The cause was my instructions: they told the model it had to pick one of the drinks. I let it answer `null` when nothing fits, and [`check_drink`](https://github.com/pamyai/product-performance/blob/main/app.py#L116) now accepts `null` and the page says nothing on the menu fits: [commit 6ef9145](https://github.com/pamyai/product-performance/commit/6ef9145).

A second one: the first version of the cost section still counted whole milk in a latte with oat milk, which I caught in the ingredient table. I added the `option_swap` table and one `NOT IN` line in the recipe query: [commit 6f8dd29](https://github.com/pamyai/product-performance/commit/6f8dd29).

## Going further

- **A second AI step that explains the result**, with a check that flags any number the model wrote that our code did not compute.
- **The closest option for ingredients the café does not sell** (jaggery: Caramel Syrup), with what it would add to the price and cost, so R&D can try an idea that is not on the menu yet. The cost section says plainly what it leaves out.
- **A test set for the AI step**, 11 ideas with known answers, in [checks.py](checks.py).
- **A script that refreshes the real data**: `uv run python db/get_prices.py` downloads the latest FRED prices again.
