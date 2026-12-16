# NurBeauty Information System

One working information system for **NurBeauty**, an online cosmetics shop in Almaty (fictional company, test data).
It is built for the Final Exam project and joins everything from the course in **one app with one shared database**.

> Company problem: *orders are confirmed slowly, products are sold that are not in stock, customers are unhappy and competitors grow.*

## Quick start

You only need **Python 3.10 or newer**. No packages to install.

```bash
python3 run.py            # Windows: py -3 run.py
```

Open <http://127.0.0.1:8000>. The first run copies `data/nurbeauty_seed.db` to `data/nurbeauty_live.db`.
To start again with clean data: `python3 run.py --reset`.

**Test on a phone:** run `python3 run.py --host 0.0.0.0`, the terminal prints an address like
`http://192.168.1.20:8000`. Open it on a phone connected to the same Wi-Fi. The screens are built for small displays.

## Demo accounts (test data)

| Role | Username | Password | What this role sees |
|---|---|---|---|
| Customer (VIP, has history) | `customer` | `customer123` | shop, cart, test payment, my orders, assistant |
| Customer (new, no discount) | `newcustomer` | `customer123` | same screens as a customer |
| Staff | `staff` | `staff123` | order queue, stock, purchasing, suppliers, customers (CRM), questions |
| Manager | `manager` | `manager123` | everything staff sees + dashboard, promos, forecast |

Anyone can also create a customer account on the **Register** page.

## What the system does (and where to find it)

| Part of the system | Course topic | Where | What it does |
|---|---|---|---|
| Core data and ERP | ERP | whole app, `data/` | One SQLite database: customers, products, suppliers, orders, order items, stock movements. A new order reserves stock and changes sales totals |
| Main business process | Business processes, IS types | Orders | Confirmed → Paid → Packed → Shipped → Delivered (or Cancelled). Every step has a status and a time stamp |
| Supply chain | Supply chain | Stock, Purchasing | Low-stock alert, reorder suggestion, supplier list with delivery times, supplier orders that increase stock when received |
| CRM | CRM | Customers, Promos | Customer groups (VIP, Loyal, At-risk, New), order history per customer, **automatic 10% promo for VIP** |
| Customer screens | E-commerce and mobile | Shop, Cart, Pay, My orders | Browse, add to cart, pay in test mode, track the order. Works on a phone |
| Dashboard | Decisions and BI | Manager → Dashboard | 4 numbers from the system's own data, each with the decision it supports |
| AI feature | AI in business | Assistant, Forecast | Chatbot for customers (English and Russian) and a demand forecast that drives reorder suggestions |
| Users and roles | Information systems | Log in | 3 roles, each with different screens. Pages of other roles answer "No access" |

## How to test (5 minutes)

1. **Automatic tests:** `python3 -m unittest discover -s tests -v` (17 tests, about 3 seconds).
2. **The full story (this is also the live demo, see `docs/DEMO_SCRIPT.md`):**
   1. Log in as `newcustomer` on a phone. In the shop, try **Liquid Foundation 30ml** with quantity **25**. The system refuses: only 24 are available.
   2. Add **5**, open the cart, press Checkout, choose *Card*, place the order. The order is *Confirmed* at once.
   3. Pay with test card `4242 4242 4242 4242` (the card `4000 0000 0000 0002` is declined). The order is *Paid*.
   4. Log in as `staff`. A yellow **Low stock** alert shows Liquid Foundation (19 available, reorder level 20).
   5. Open *Purchasing*: the AI suggests a quantity. Press **Order these**, then **Mark received** and see the stock go up.
   6. Open the new order and press *Mark packed*, *Mark shipped*, *Mark delivered*.
   7. Log in as `manager`: the dashboard numbers changed (revenue, products to reorder).
   8. As `customer` (VIP), the cart shows the automatic **10% VIP discount**. As manager, open *Promos* and switch it off or change it.
   9. Ask the *Assistant*: "is liquid foundation in stock?", "есть тональный крем?", "where is order 421?".

## Project structure

```
run.py                  start the server
nurbeauty/db.py         schema migration, transactions, demo users
nurbeauty/auth.py       passwords (PBKDF2), sessions, roles
nurbeauty/domain.py     ERP, process, supply chain, CRM and KPI logic
nurbeauty/ai.py         chatbot (TF-IDF) and demand forecast
nurbeauty/web.py        HTTP server, routing, role checks, CSRF
nurbeauty/pages.py      all screens
static/style.css        mobile-first styles
data/nurbeauty_seed.db  dataset (30 products, 300 customers, 420 orders, 22 suppliers, ...)
tests/test_system.py    automatic tests
docs/                   architecture, demo script, who did what, slides text
```

## Data

The dataset is **made up** (no real people). Tables with 20+ records: customers 300, products 30, suppliers 22,
orders 420, order items 706, reviews 160. The dataset ends on 29 Aug 2026; the AI forecast and the CRM "at-risk" rule use this
date as "today" for the history, while new orders get the real current time.

## Security notes (for the defense)

Passwords are hashed with PBKDF2, sessions use an HttpOnly cookie, every form has a CSRF token, all SQL uses parameters,
all page text is HTML-escaped, and the card number is never stored. Payments are test mode only.

## Limits (honest list)

No real payment gateway or real Instagram/WhatsApp/Kaspi integration. Product photos are colour tiles. The chatbot is rule and
retrieval based, not a large language model. The demo database is a single SQLite file, which is fine for a pilot.
