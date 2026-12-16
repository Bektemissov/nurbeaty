"""Database layer: connection, transactions, schema migration and demo users.

One SQLite file is the single source of truth for every part of the system
(ERP, supply chain, CRM, shop, BI and AI), so data entered in one part is
immediately visible in all the others.
"""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

ALMATY = timezone(timedelta(hours=5))
ROOT = Path(__file__).resolve().parent.parent
SEED_DB = ROOT / "data" / "nurbeauty_seed.db"
DEFAULT_DB = ROOT / "data" / "nurbeauty_live.db"


def now():
    return datetime.now(ALMATY).strftime("%Y-%m-%d %H:%M")


def today():
    return datetime.now(ALMATY).strftime("%Y-%m-%d")


def connect(path):
    db = sqlite3.connect(str(path), timeout=15, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


@contextmanager
def tx(db):
    """One atomic write transaction (BEGIN IMMEDIATE ... COMMIT / ROLLBACK)."""
    db.execute("BEGIN IMMEDIATE")
    try:
        yield db
    except BaseException:
        db.execute("ROLLBACK")
        raise
    else:
        db.execute("COMMIT")


SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('customer', 'staff', 'manager')),
    customer_id INTEGER,
    display_name TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(user_id),
    csrf TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS carts (
    user_id INTEGER NOT NULL REFERENCES users(user_id),
    product_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (user_id, product_id)
);

CREATE TABLE IF NOT EXISTS promo_rules (
    segment TEXT PRIMARY KEY,
    discount_pct INTEGER NOT NULL CHECK (discount_pct BETWEEN 0 AND 50),
    active INTEGER NOT NULL DEFAULT 0,
    description TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS purchase_orders (
    po_id INTEGER PRIMARY KEY,
    supplier_id INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('Ordered', 'Received')),
    created_at TEXT NOT NULL,
    expected_at TEXT NOT NULL,
    received_at TEXT
);

CREATE TABLE IF NOT EXISTS po_items (
    po_id INTEGER NOT NULL REFERENCES purchase_orders(po_id),
    product_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_cost_kzt INTEGER NOT NULL,
    PRIMARY KEY (po_id, product_id)
);

CREATE TABLE IF NOT EXISTS chat_log (
    chat_id INTEGER PRIMARY KEY,
    user_id INTEGER,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    intent TEXT NOT NULL,
    confidence REAL NOT NULL,
    handoff INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS orders_customer ON orders(customer_id);
CREATE INDEX IF NOT EXISTS items_product ON order_items(product_id);
"""

STOCK_MOVEMENTS = """
CREATE TABLE stock_movements (
    movement_id INTEGER PRIMARY KEY,
    product_id INTEGER NOT NULL REFERENCES products(product_id),
    movement_type TEXT NOT NULL CHECK (movement_type IN ('reserve', 'release', 'ship', 'receive')),
    qty_change INTEGER NOT NULL CHECK (qty_change <> 0),
    ref_id INTEGER NOT NULL,
    created_at TEXT NOT NULL
)
"""

PROMO_DEFAULTS = (
    ("VIP", 10, 1, "Customers with 3+ delivered orders or 40,000+ KZT spent: 10% automatically at checkout."),
    ("Loyal", 5, 0, "Customers with 2 delivered orders: small thank-you discount."),
    ("At-risk", 15, 0, "Win-back offer for loyal customers who have not ordered for 90+ days."),
    ("New", 0, 0, "New customers (no promo by default)."),
)


def columns(db, table):
    return {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}


def add_column(db, table, name, ddl):
    if name not in columns(db, table):
        db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")


def migrate(db):
    """Bring any copy of the seed database up to the current schema (idempotent)."""
    from .auth import hash_password  # local import: auth needs db helpers too

    db.executescript(SCHEMA)
    for name, ddl in (("paid_at", "TEXT"), ("packed_at", "TEXT"), ("promo_segment", "TEXT")):
        add_column(db, "orders", name, ddl)
    add_column(db, "customers", "segment", "TEXT NOT NULL DEFAULT 'New'")

    row = db.execute("SELECT sql FROM sqlite_master WHERE name = 'stock_movements'").fetchone()
    if row is None:
        db.execute(STOCK_MOVEMENTS)
    elif "'receive'" not in row["sql"]:
        old = db.execute("SELECT * FROM stock_movements").fetchall()
        with tx(db):
            db.execute("ALTER TABLE stock_movements RENAME TO stock_movements_old")
            db.execute(STOCK_MOVEMENTS)
            for r in old:
                db.execute("INSERT INTO stock_movements VALUES (?,?,?,?,?,?)", tuple(r))
            db.execute("DROP TABLE stock_movements_old")

    if db.execute("SELECT 1 FROM meta WHERE key = 'history_end'").fetchone() is None:
        end = db.execute("SELECT MAX(substr(created_at, 1, 10)) FROM orders").fetchone()[0]
        db.execute("INSERT INTO meta VALUES ('history_end', ?)", (end or today(),))

    for segment, pct, active, text in PROMO_DEFAULTS:
        db.execute("INSERT OR IGNORE INTO promo_rules VALUES (?,?,?,?,?)", (segment, pct, active, text, now()))

    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        top = db.execute("""
            SELECT customer_id FROM orders WHERE status = 'Delivered'
            GROUP BY customer_id ORDER BY COUNT(*) DESC, customer_id LIMIT 1""").fetchone()
        new_id = db.execute("SELECT COALESCE(MAX(customer_id), 0) + 1 FROM customers").fetchone()[0]
        db.execute("INSERT INTO customers (customer_id, full_name, phone_masked, city, preferred_channel,"
                   " registration_date, segment) VALUES (?, 'Demo Newcomer', '+7 777 ***-**-00',"
                   " 'Almaty', 'Website', ?, 'New')", (new_id, today()))
        demo = (
            ("manager", "manager123", "manager", None, "Demo Manager"),
            ("staff", "staff123", "staff", None, "Demo Staff"),
            ("customer", "customer123", "customer", top["customer_id"], None),
            ("newcustomer", "customer123", "customer", new_id, "Demo Newcomer"),
        )
        for username, password, role, customer_id, name in demo:
            if name is None:
                name = db.execute("SELECT full_name FROM customers WHERE customer_id = ?",
                                  (customer_id,)).fetchone()[0]
            db.execute("INSERT INTO users (username, password_hash, role, customer_id, display_name, created_at)"
                       " VALUES (?,?,?,?,?,?)", (username, hash_password(password), role, customer_id, name, now()))

    add_backup_suppliers(db)
    from .domain import recompute_segments
    recompute_segments(db)


BACKUP_SUPPLIERS = (
    ("Almaty Beauty Hub", "Almaty", "Wholesale", 3), ("Astana Cosmetics Depot", "Astana", "Wholesale", 5),
    ("Shymkent Care Trade", "Shymkent", "Wholesale", 6), ("Karaganda Natural", "Karaganda", "Local producer", 5),
    ("Busan Skin Lab Export", "Busan", "Korea import", 16), ("Daegu K-Cosmetic", "Daegu", "Korea import", 15),
    ("Milan Cosmetic Import", "Milan", "Europe import", 12), ("Paris Beauty Source", "Paris", "Europe import", 13),
    ("Istanbul Derma House", "Istanbul", "Turkey import", 9), ("Izmir Care Products", "Izmir", "Turkey import", 10),
    ("Taraz Herbal Care", "Taraz", "Local producer", 4), ("Aktobe Soap and Care", "Aktobe", "Local producer", 7),
    ("Pavlodar Wholesale", "Pavlodar", "Wholesale", 6), ("Dubai Fragrance Trade", "Dubai", "Fragrance import", 11),
    ("Warsaw Derma Supply", "Warsaw", "Europe import", 12), ("Tashkent Cosmetics Link", "Tashkent", "Regional import", 8),
)


def add_backup_suppliers(db):
    """The seed has 6 main suppliers. Add backup suppliers (no products yet) so the list is realistic."""
    if db.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0] >= 20:
        return
    next_id = db.execute("SELECT COALESCE(MAX(supplier_id), 0) + 1 FROM suppliers").fetchone()[0]
    for offset, (name, city, kind, days) in enumerate(BACKUP_SUPPLIERS):
        db.execute("INSERT INTO suppliers VALUES (?,?,?,?,?)", (next_id + offset, name, city, kind, days))


def open_database(path=None):
    """Open the live database, creating it from the seed dataset on the first run."""
    path = Path(path) if path else DEFAULT_DB
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        import shutil
        shutil.copyfile(SEED_DB, path)
    db = connect(path)
    migrate(db)
    return db
