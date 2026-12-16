# Live demo script (10 minutes)

Prepare: `python3 run.py --reset --host 0.0.0.0`. Open four browser windows or tabs: phone (customer), staff, manager, and the chat.
Keep the second login `customer` (VIP) ready for the promo moment.

| Time | Who | What to do and say |
|---|---|---|
| 0:00 | Dilyara | Slide 1: the company and 3 problems (slow confirmation, selling items that are out of stock, no view of customers/stock). |
| 1:00 | Iskander | **Phone, `newcustomer`.** Shop → Liquid Foundation, quantity 25 → refused (only 24 available). Change to 5 → cart → checkout (Card). "The order is confirmed in seconds, stock is reserved." |
| 2:30 | Alua | Pay with test card 4242… → order tracking shows Confirmed and Paid. Show the same screen is usable on the phone. Cancel is possible before payment. |
| 3:30 | Iskander | **Staff window.** Yellow low-stock alert appears (19 ≤ 20). Open Purchasing: AI suggests a quantity and shows the supplier delivery time. Order it → Mark received → stock goes up. |
| 5:00 | Iskander | Open the new order → Packed → Shipped → Delivered. Show the stock page: reserved and available. |
| 6:00 | Temirlan | **Manager window.** Dashboard: 4 numbers and the decision each supports; refresh to show they changed. Open Forecast and the backtest. |
| 7:30 | Dilyara | CRM: customer list by group, one customer's history. Promos: VIP 10% is automatic. Log in as `customer` and show the discount in the cart. |
| 8:30 | Temirlan | Assistant: "is liquid foundation in stock?", "есть тональный крем?", "where is order 421?". Show a question it cannot answer in Staff → Questions. |
| 9:00 | Dilyara | Slides 2 and 3: competitors and the 12-month plan. |
| 10:00 | All | Questions. Each person answers about their part and about another part. |

If something fails: `python3 run.py --reset` restarts clean in two seconds. Run the tests first (`python3 -m unittest discover -s tests`).

## Questions to prepare

- Why do you reserve stock when the order is placed? *To stop selling the same item twice; released on cancel.*
- How does the promo work? *Active rule per customer group; applied at checkout, stored on the order.*
- Is the AI real? *Yes: TF-IDF retrieval over live product and FAQ data; forecast is a time-weighted average, checked by a backtest against a naive baseline.*
- What is missing? *Real payments, real channel integrations, photos. See README limits.*
