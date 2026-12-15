# product_performance

## The Plan

Who will use it, by role, and the person outside this course who will try it.

Who will use it: Product R&D team of the cafe
person who will try it: friends who has cofee business (potential sample: Musa Chewae, running a local cafe in Pattani, Thailand)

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

1. Open this folder in a terminal.
2. `uv sync`
3. `uv run marimo run <your-notebook>.py`, with the path to your notebook in place of `<your-notebook>.py`, angle brackets included.
