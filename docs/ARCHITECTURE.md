# Architecture (one page)

```
 phone / laptop browser
        │  HTTP, HTML pages (no framework, works on small screens)
        ▼
 web.py ── routing, session cookie, role check, CSRF ──► pages.py (screens)
        │                                                   │
        ▼                                                   ▼
 auth.py (login, roles)      domain.py (ERP, process, supply, CRM, KPIs)   ai.py (chatbot, forecast)
                    \                    │                      /
                     └──────────►  db.py  ──►  ONE SQLite database  ◄──┘
```

**One database, one source of truth.** The shop, the warehouse, CRM, the dashboard and the AI all read and write the same tables,
so data entered in one part shows up in the others at once.

| Table | Used by |
|---|---|
| customers (with CRM `segment`), users, sessions | CRM, roles |
| products (`stock_qty`, `reserved_qty`, `reorder_level`), suppliers | ERP, supply chain, shop |
| orders, order_items | process, shop, dashboard, forecast |
| stock_movements (reserve, release, ship, receive) | audit trail of every stock change |
| purchase_orders, po_items | supply chain |
| promo_rules | CRM automatic promo |
| carts | shop |
| chat_log | chatbot, hand-off list for staff |

**Stock rule.** `available = stock_qty - reserved_qty`.
Order placed → `reserve` (available goes down). Cancelled before shipping → `release` (available goes up).
Shipped → `ship` (warehouse stock and reservation go down). Supplier order received → `receive` (stock goes up).

**Order process.** Confirmed → Paid → Packed → Shipped → Delivered; Cancelled is possible before shipping.
Cash-on-delivery orders may be packed before payment.

**Why SQLite and plain Python?** The project must run on any laptop with no installation. For a real launch the same design moves to
PostgreSQL and a cloud server (see our Part 2 architecture).
