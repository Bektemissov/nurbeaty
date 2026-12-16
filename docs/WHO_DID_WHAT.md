# Who did what

Team of 4. Every member must be able to explain and change any part of the system (see the cross-check column).
**Edit this page before submitting** so it shows what each person really did; the table is a proposal based on our earlier parts.

| Member | Role | Main work in this project | Files | Can also explain (cross-check) |
|---|---|---|---|---|
| Bektemissov Iskander | Data and ERP | Database schema and migration, orders, stock reservation, status flow, supplier orders, tests for the core | `nurbeauty/db.py`, `nurbeauty/domain.py` (orders, stock, supply), `tests/` | Dashboard numbers |
| Bagdat Alua | Customer side | Shop, cart, checkout, test payment, order tracking, mobile layout, login and roles | `nurbeauty/pages.py` (customer part), `nurbeauty/auth.py`, `static/style.css` | CRM groups |
| Zhumagazy Temirlan | BI and AI | Dashboard (4 KPIs and decisions), chatbot, demand forecast and backtest | `nurbeauty/ai.py`, dashboard and forecast pages, `domain.kpis` | Supply chain and reorder rule |
| Nokhat Dilyara | Business and presentation | 3 business slides, README, demo script, CRM groups and promo rules, competitor and 12-month plan | `docs/`, `README.md`, `domain` CRM functions | Customer screens |

## How we worked

- One Git repository, small commits with clear messages (`git log --oneline` shows the history).
- The first version of the data, the strategy, the process redesign and the AI notebook came from our earlier group parts (Part 1 to Part 4).
- Before the defense each member practised the full story and answered questions about another member's part.
