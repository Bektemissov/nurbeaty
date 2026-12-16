"""Business logic: ERP (orders and stock), supply chain, CRM and BI numbers.

Every rule lives here, so the web pages stay thin and the tests can call it directly.
"""

from collections import Counter
from datetime import date, datetime, timedelta

from .db import now, today, tx

CHANNELS = ("Instagram", "WhatsApp", "Kaspi Magazin", "Website")
PAYMENTS = ("Card", "Kaspi Pay", "Cash on delivery")
ONLINE_PAYMENTS = ("Card", "Kaspi Pay")
FREE_DELIVERY_FROM = 15_000
DELIVERY_FEE = 1_500
SEGMENTS = ("VIP", "Loyal", "At-risk", "New")
STEPS = ("Confirmed", "Paid", "Packed", "Shipped", "Delivered")
ACTIVE_STATUSES = ("Confirmed", "Paid", "Packed", "Shipped")
# which status may follow which; cash-on-delivery orders may skip the payment step
TRANSITIONS = {
    "Confirmed": ("Paid", "Packed", "Cancelled"),
    "Paid": ("Packed", "Cancelled"),
    "Packed": ("Shipped", "Cancelled"),
    "Shipped": ("Delivered",),
}
STATUS_LABEL = {"Paid": "Mark paid", "Packed": "Mark packed", "Shipped": "Mark shipped",
                "Delivered": "Mark delivered", "Cancelled": "Cancel order"}


def money(value):
    return f"{round(value or 0):,} KZT".replace(",", " ")


def to_int(raw, label, low, high):
    try:
        value = int(str(raw).strip())
    except (ValueError, TypeError):
        raise ValueError(f"Enter a whole number for {label}.") from None
    if not low <= value <= high:
        raise ValueError(f"{label.capitalize()} must be between {low} and {high}.")
    return value


# --------------------------------------------------------------------------- catalogue

AVAILABLE = "(p.stock_qty - p.reserved_qty)"


def catalogue(db, category="", search=""):
    sql = f"""SELECT p.*, {AVAILABLE} AS available, s.supplier_name
              FROM products p JOIN suppliers s USING (supplier_id)
              WHERE (? = '' OR p.category = ?) AND (? = '' OR LOWER(p.product_name) LIKE ?)
              ORDER BY p.category, p.product_name"""
    return db.execute(sql, (category, category, search, f"%{search.lower()}%")).fetchall()


def categories(db):
    return [r[0] for r in db.execute("SELECT DISTINCT category FROM products ORDER BY category")]


def add_movement(db, product_id, kind, quantity, ref_id, stamp):
    db.execute("INSERT INTO stock_movements (product_id, movement_type, qty_change, ref_id, created_at)"
               " VALUES (?,?,?,?,?)", (product_id, kind, quantity, ref_id, stamp))


# --------------------------------------------------------------------------- cart

def cart_add(db, user_id, product_id, quantity):
    quantity = to_int(quantity, "quantity", 1, 99)
    product = db.execute(f"SELECT product_name, {AVAILABLE} AS available FROM products p WHERE product_id = ?",
                         (product_id,)).fetchone()
    if not product:
        raise ValueError("Product not found.")
    row = db.execute("SELECT quantity FROM carts WHERE user_id = ? AND product_id = ?",
                     (user_id, product_id)).fetchone()
    total = quantity + (row["quantity"] if row else 0)
    if total > product["available"]:
        raise ValueError(f"{product['product_name']}: only {product['available']} available "
                         f"(you already have {row['quantity'] if row else 0} in the cart).")
    db.execute("INSERT INTO carts VALUES (?,?,?) ON CONFLICT(user_id, product_id)"
               " DO UPDATE SET quantity = excluded.quantity", (user_id, product_id, total))


def cart_set(db, user_id, product_id, quantity):
    quantity = to_int(quantity, "quantity", 0, 99)
    if quantity == 0:
        db.execute("DELETE FROM carts WHERE user_id = ? AND product_id = ?", (user_id, product_id))
        return
    product = db.execute(f"SELECT product_name, {AVAILABLE} AS available FROM products p WHERE product_id = ?",
                         (product_id,)).fetchone()
    if not product:
        raise ValueError("Product not found.")
    if quantity > product["available"]:
        raise ValueError(f"{product['product_name']}: only {product['available']} available.")
    db.execute("UPDATE carts SET quantity = ? WHERE user_id = ? AND product_id = ?", (quantity, user_id, product_id))


def cart_lines(db, user_id):
    return db.execute(f"""SELECT c.product_id, c.quantity, p.product_name, p.price_kzt, p.category,
                                 {AVAILABLE} AS available
                          FROM carts c JOIN products p USING (product_id)
                          WHERE c.user_id = ? ORDER BY p.product_name""", (user_id,)).fetchall()


def promo_for(db, customer_id):
    """The automatic promo that applies to a customer's CRM group (or None)."""
    row = db.execute("""SELECT r.segment, r.discount_pct FROM customers c
                        JOIN promo_rules r ON r.segment = c.segment
                        WHERE c.customer_id = ? AND r.active = 1 AND r.discount_pct > 0""",
                     (customer_id,)).fetchone()
    return (row["segment"], row["discount_pct"]) if row else (None, 0)


def price_cart(db, user):
    lines = cart_lines(db, user["user_id"])
    subtotal = sum(l["quantity"] * l["price_kzt"] for l in lines)
    segment, pct = promo_for(db, user["customer_id"])
    discount = round(subtotal * pct / 100)
    after = subtotal - discount
    fee = 0 if not lines or after >= FREE_DELIVERY_FROM else DELIVERY_FEE
    return {"lines": lines, "subtotal": subtotal, "segment": segment, "pct": pct,
            "discount": discount, "fee": fee, "total": after + fee}


# --------------------------------------------------------------------------- orders

def place_order(db, user, payment, city):
    """Turn the customer's cart into a confirmed order and reserve the stock.

    The order is confirmed immediately (no waiting for a manager), which is the
    first problem of the company: slow confirmation.
    """
    if payment not in PAYMENTS:
        raise ValueError("Choose a payment method.")
    city = city.strip()
    if not 2 <= len(city) <= 60:
        raise ValueError("Enter the delivery city.")
    with tx(db):
        lines = cart_lines(db, user["user_id"])
        if not lines:
            raise ValueError("Your cart is empty.")
        for l in lines:
            if l["quantity"] > l["available"]:
                raise ValueError(f"{l['product_name']}: only {l['available']} available now. "
                                 "Please reduce the quantity in the cart.")
        priced = price_cart(db, user)
        stamp = now()
        order_id = db.execute("SELECT COALESCE(MAX(order_id), 0) + 1 FROM orders").fetchone()[0]
        db.execute("""INSERT INTO orders (order_id, customer_id, channel, created_at, confirmed_at, status,
                      cancel_or_return_reason, payment_method, delivery_city, discount_pct, delivery_fee_kzt,
                      promo_segment) VALUES (?,?, 'Website', ?,?, 'Confirmed', '', ?,?,?,?,?)""",
                   (order_id, user["customer_id"], stamp, stamp, payment, city, priced["pct"],
                    priced["fee"], priced["segment"]))
        item_id = db.execute("SELECT COALESCE(MAX(order_item_id), 0) + 1 FROM order_items").fetchone()[0]
        for offset, l in enumerate(lines):
            db.execute("INSERT INTO order_items VALUES (?,?,?,?,?,0)",
                       (item_id + offset, order_id, l["product_id"], l["quantity"], l["price_kzt"]))
            db.execute("UPDATE products SET reserved_qty = reserved_qty + ? WHERE product_id = ?",
                       (l["quantity"], l["product_id"]))
            add_movement(db, l["product_id"], "reserve", l["quantity"], order_id, stamp)
        db.execute("DELETE FROM carts WHERE user_id = ?", (user["user_id"],))
    return order_id


def order_total(db, order_id):
    row = db.execute("""SELECT COALESCE(SUM(i.quantity * i.unit_price_kzt), 0) AS sub, o.discount_pct, o.delivery_fee_kzt
                        FROM orders o LEFT JOIN order_items i USING (order_id) WHERE o.order_id = ?""",
                     (order_id,)).fetchone()
    merchandise = row["sub"] * (1 - row["discount_pct"] / 100)
    return {"subtotal": row["sub"], "merchandise": merchandise, "fee": row["delivery_fee_kzt"],
            "total": merchandise + row["delivery_fee_kzt"]}


def luhn_ok(number):
    digits = [int(ch) for ch in number][::-1]
    total = sum(digits[0::2]) + sum(sum(divmod(d * 2, 10)) for d in digits[1::2])
    return total % 10 == 0


def pay_order(db, order_id, customer_id, card_number):
    """Test-mode payment. 4242 4242 4242 4242 succeeds, 4000 0000 0000 0002 is declined."""
    digits = "".join(ch for ch in card_number if ch.isdigit())
    if len(digits) != 16 or not luhn_ok(digits):
        raise ValueError("The card number is not valid. In test mode use 4242 4242 4242 4242.")
    if digits == "4000000000000002":
        raise ValueError("The test bank declined this card. Try 4242 4242 4242 4242.")
    with tx(db):
        order = db.execute("SELECT status, customer_id FROM orders WHERE order_id = ?", (order_id,)).fetchone()
        if not order or order["customer_id"] != customer_id:
            raise ValueError("Order not found.")
        if order["status"] != "Confirmed":
            raise ValueError("This order cannot be paid now.")
        db.execute("UPDATE orders SET status = 'Paid', paid_at = ? WHERE order_id = ?", (now(), order_id))


def change_status(db, order_id, target, role="staff", customer_id=None):
    """Move an order one step forward (or cancel it) and keep the stock in sync.

    reserve  -> when the order is placed          (available stock goes down)
    release  -> when it is cancelled before ship  (available stock goes back up)
    ship     -> when it leaves the shop           (physical stock goes down)
    """
    with tx(db):
        order = db.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()
        if not order:
            raise ValueError("Order not found.")
        if role == "customer" and (order["customer_id"] != customer_id or target != "Cancelled"
                                   or order["status"] != "Confirmed"):
            raise ValueError("You can only cancel your own order before it is paid.")
        previous = order["status"]
        if target not in TRANSITIONS.get(previous, ()):
            raise ValueError(f"An order that is {previous.lower()} cannot become {target.lower()}.")
        if target == "Packed" and previous == "Confirmed" and order["payment_method"] != "Cash on delivery":
            raise ValueError("This order is not paid yet. Only cash-on-delivery orders can be packed unpaid.")
        stamp = now()
        if target == "Cancelled":
            for item in db.execute("SELECT product_id, quantity FROM order_items WHERE order_id = ?", (order_id,)):
                db.execute("UPDATE products SET reserved_qty = reserved_qty - ? WHERE product_id = ?",
                           (item["quantity"], item["product_id"]))
                add_movement(db, item["product_id"], "release", -item["quantity"], order_id, stamp)
            reason = "Cancelled by customer" if role == "customer" else "Cancelled by staff"
            db.execute("UPDATE orders SET status = 'Cancelled', cancel_or_return_reason = ? WHERE order_id = ?",
                       (reason, order_id))
            return
        if target == "Shipped":
            for item in db.execute("SELECT product_id, quantity FROM order_items WHERE order_id = ?", (order_id,)):
                db.execute("UPDATE products SET reserved_qty = reserved_qty - ?, stock_qty = stock_qty - ?"
                           " WHERE product_id = ?", (item["quantity"], item["quantity"], item["product_id"]))
                add_movement(db, item["product_id"], "ship", -item["quantity"], order_id, stamp)
        column = {"Paid": "paid_at", "Packed": "packed_at", "Shipped": "shipped_at",
                  "Delivered": "delivered_at"}[target]
        db.execute(f"UPDATE orders SET status = ?, {column} = ? WHERE order_id = ?", (target, stamp, order_id))
        if target == "Delivered" and not order["paid_at"]:
            db.execute("UPDATE orders SET paid_at = ? WHERE order_id = ?", (stamp, order_id))
    if target == "Delivered":
        recompute_segments(db, order["customer_id"])


def next_actions(order, role):
    """Buttons offered on an order page for this role."""
    status = order["status"]
    options = []
    for target in TRANSITIONS.get(status, ()):
        if target == "Paid" and role == "customer":
            continue  # customers pay on the payment page
        if target == "Packed" and status == "Confirmed" and order["payment_method"] != "Cash on delivery":
            continue
        if role == "customer" and target != "Cancelled":
            continue
        if role == "customer" and status != "Confirmed":
            continue
        options.append(target)
    return options


def timeline(order):
    stamps = {"Confirmed": order["confirmed_at"] or order["created_at"], "Paid": order["paid_at"],
              "Packed": order["packed_at"], "Shipped": order["shipped_at"], "Delivered": order["delivered_at"]}
    return [(step, stamps[step] or "") for step in STEPS]


# --------------------------------------------------------------------------- CRM

def classify(delivered, spend, days_since_last):
    if delivered >= 2 and days_since_last > 90:
        return "At-risk"
    if delivered >= 3 or spend >= 40_000:
        return "VIP"
    if delivered >= 2:
        return "Loyal"
    return "New"


def history_end(db):
    return datetime.strptime(db.execute("SELECT value FROM meta WHERE key = 'history_end'").fetchone()[0],
                             "%Y-%m-%d").date()


def recompute_segments(db, customer_id=None):
    """CRM groups from order history (delivered orders only).

    The dataset ends on `history_end`, so recency is measured from that date.
    """
    ref = history_end(db)
    sql = """WITH t AS (SELECT order_id, SUM(quantity * unit_price_kzt) AS s FROM order_items GROUP BY order_id)
             SELECT c.customer_id, c.segment, COUNT(o.order_id) AS n,
                    COALESCE(SUM(t.s * (1 - o.discount_pct / 100.0)), 0) AS spend,
                    MAX(substr(o.created_at, 1, 10)) AS last
             FROM customers c
             LEFT JOIN orders o ON o.customer_id = c.customer_id AND o.status = 'Delivered'
             LEFT JOIN t ON t.order_id = o.order_id
             WHERE (? IS NULL OR c.customer_id = ?)
             GROUP BY c.customer_id"""
    for r in db.execute(sql, (customer_id, customer_id)).fetchall():
        days = (ref - date.fromisoformat(r["last"])).days if r["last"] else 0
        segment = classify(r["n"], r["spend"], max(days, 0))
        if segment != r["segment"]:
            db.execute("UPDATE customers SET segment = ? WHERE customer_id = ?", (segment, r["customer_id"]))


def customer_summary(db, customer_id):
    return db.execute("""WITH t AS (SELECT order_id, SUM(quantity * unit_price_kzt) AS s FROM order_items GROUP BY order_id)
        SELECT COUNT(*) AS orders,
               COALESCE(SUM(CASE WHEN o.status = 'Delivered' THEN 1 END), 0) AS delivered,
               COALESCE(SUM(CASE WHEN o.status NOT IN ('Cancelled', 'Returned') THEN t.s * (1 - o.discount_pct / 100.0) END), 0) AS spend
        FROM orders o LEFT JOIN t USING (order_id) WHERE o.customer_id = ?""", (customer_id,)).fetchone()


def segment_overview(db):
    return db.execute("""WITH t AS (SELECT order_id, SUM(quantity * unit_price_kzt) AS s FROM order_items GROUP BY order_id)
        SELECT c.segment, COUNT(DISTINCT c.customer_id) AS customers,
               COALESCE(SUM(CASE WHEN o.status NOT IN ('Cancelled', 'Returned') THEN t.s * (1 - o.discount_pct / 100.0) END), 0) AS revenue,
               r.discount_pct, r.active, r.description
        FROM customers c JOIN promo_rules r ON r.segment = c.segment
        LEFT JOIN orders o ON o.customer_id = c.customer_id LEFT JOIN t ON t.order_id = o.order_id
        GROUP BY c.segment ORDER BY CASE c.segment WHEN 'VIP' THEN 1 WHEN 'Loyal' THEN 2
                                     WHEN 'At-risk' THEN 3 ELSE 4 END""").fetchall()


def set_promo(db, segment, pct, active):
    if segment not in SEGMENTS:
        raise ValueError("Unknown customer group.")
    pct = to_int(pct, "discount", 0, 50)
    db.execute("UPDATE promo_rules SET discount_pct = ?, active = ?, updated_at = ? WHERE segment = ?",
               (pct, 1 if active else 0, now(), segment))


# --------------------------------------------------------------------------- supply chain

def low_stock(db):
    return db.execute(f"""SELECT p.*, {AVAILABLE} AS available, s.supplier_name, s.lead_time_days
                          FROM products p JOIN suppliers s USING (supplier_id)
                          WHERE {AVAILABLE} <= p.reorder_level
                          ORDER BY {AVAILABLE} - p.reorder_level, p.product_name""").fetchall()


def on_order(db):
    """Units already ordered from suppliers but not received yet, per product."""
    rows = db.execute("""SELECT i.product_id, SUM(i.quantity) AS qty FROM po_items i
                         JOIN purchase_orders o USING (po_id) WHERE o.status = 'Ordered'
                         GROUP BY i.product_id""").fetchall()
    return {r["product_id"]: r["qty"] for r in rows}


def stock_table(db):
    pending = on_order(db)
    rows = db.execute(f"""SELECT p.*, {AVAILABLE} AS available, s.supplier_name, s.lead_time_days
                          FROM products p JOIN suppliers s USING (supplier_id)
                          ORDER BY {AVAILABLE} - p.reorder_level, p.product_name""").fetchall()
    return [(r, pending.get(r["product_id"], 0)) for r in rows]


def suppliers(db):
    return db.execute("""SELECT s.*, COUNT(DISTINCT p.product_id) AS products,
                                COUNT(DISTINCT CASE WHEN o.status = 'Ordered' THEN o.po_id END) AS open_orders
                         FROM suppliers s LEFT JOIN products p USING (supplier_id)
                         LEFT JOIN purchase_orders o ON o.supplier_id = s.supplier_id
                         GROUP BY s.supplier_id ORDER BY s.lead_time_days""").fetchall()


def create_purchase_order(db, supplier_id, lines):
    """lines: list of (product_id, quantity). Creates one order to one supplier."""
    if not lines:
        raise ValueError("Nothing to order.")
    with tx(db):
        supplier = db.execute("SELECT * FROM suppliers WHERE supplier_id = ?", (supplier_id,)).fetchone()
        if not supplier:
            raise ValueError("Supplier not found.")
        expected = (date.fromisoformat(today()) + timedelta(days=supplier["lead_time_days"])).isoformat()
        po_id = db.execute("SELECT COALESCE(MAX(po_id), 0) + 1 FROM purchase_orders").fetchone()[0]
        db.execute("INSERT INTO purchase_orders VALUES (?,?, 'Ordered', ?,?, NULL)",
                   (po_id, supplier_id, now(), expected))
        for product_id, quantity in lines:
            product = db.execute("SELECT cost_kzt, supplier_id FROM products WHERE product_id = ?",
                                 (product_id,)).fetchone()
            if not product or product["supplier_id"] != supplier_id:
                raise ValueError("A product does not belong to this supplier.")
            db.execute("INSERT INTO po_items VALUES (?,?,?,?)", (po_id, product_id, quantity, product["cost_kzt"]))
    return po_id


def receive_purchase_order(db, po_id):
    with tx(db):
        po = db.execute("SELECT status FROM purchase_orders WHERE po_id = ?", (po_id,)).fetchone()
        if not po or po["status"] != "Ordered":
            raise ValueError("This supplier order cannot be received.")
        stamp = now()
        for item in db.execute("SELECT product_id, quantity FROM po_items WHERE po_id = ?", (po_id,)):
            db.execute("UPDATE products SET stock_qty = stock_qty + ? WHERE product_id = ?",
                       (item["quantity"], item["product_id"]))
            add_movement(db, item["product_id"], "receive", item["quantity"], po_id, stamp)
        db.execute("UPDATE purchase_orders SET status = 'Received', received_at = ? WHERE po_id = ?", (stamp, po_id))


def purchase_orders(db):
    return db.execute("""SELECT o.*, s.supplier_name, COUNT(i.product_id) AS lines,
                                SUM(i.quantity) AS units, SUM(i.quantity * i.unit_cost_kzt) AS cost
                         FROM purchase_orders o JOIN suppliers s USING (supplier_id)
                         JOIN po_items i USING (po_id) GROUP BY o.po_id ORDER BY o.po_id DESC""").fetchall()


# --------------------------------------------------------------------------- BI

NET_REVENUE = """WITH t AS (SELECT order_id, SUM(quantity * unit_price_kzt) AS s FROM order_items GROUP BY order_id)
    SELECT COALESCE(SUM(t.s * (1 - o.discount_pct / 100.0)), 0) FROM orders o JOIN t USING (order_id)
    WHERE o.status NOT IN ('Cancelled', 'Returned')"""


def kpis(db):
    """The four dashboard numbers, all computed from the system's own tables."""
    revenue = db.execute(NET_REVENUE).fetchone()[0]
    orders, cancelled = db.execute(
        "SELECT COUNT(*), COUNT(CASE WHEN status = 'Cancelled' THEN 1 END) FROM orders").fetchone()
    buyers, repeaters = db.execute("""SELECT COUNT(*), COUNT(CASE WHEN n >= 2 THEN 1 END) FROM
        (SELECT COUNT(*) AS n FROM orders WHERE status = 'Delivered' GROUP BY customer_id)""").fetchone()
    return [
        {"key": "revenue", "label": "Sales revenue", "value": money(revenue), "raw": revenue,
         "hint": "Goods sold after discounts; cancelled and returned orders excluded.",
         "decision": "Decide which sales channel and which products get the marketing budget next month."},
        {"key": "cancel", "label": "Cancellation rate", "value": f"{100 * cancelled / orders:.1f}%" if orders else "0%",
         "raw": cancelled, "hint": f"{cancelled} of {orders} orders were cancelled.",
         "decision": "If it is high, fix stock accuracy and order confirmation first, before buying more traffic."},
        {"key": "low", "label": "Products to reorder", "value": str(len(low_stock(db))),
         "raw": len(low_stock(db)), "hint": "Products whose available stock is at or below the reorder level.",
         "decision": "Decide what to buy from suppliers this week and how much cash to reserve for it."},
        {"key": "repeat", "label": "Repeat customers", "value": f"{100 * repeaters / buyers:.1f}%" if buyers else "0%",
         "raw": repeaters, "hint": f"{repeaters} of {buyers} buyers have 2+ delivered orders.",
         "decision": "Decide which customer group gets the next automatic promo (loyalty or win-back)."},
    ]


def revenue_by_channel(db):
    return db.execute("""WITH t AS (SELECT order_id, SUM(quantity * unit_price_kzt) AS s FROM order_items GROUP BY order_id)
        SELECT o.channel AS label, COUNT(*) AS orders, SUM(t.s * (1 - o.discount_pct / 100.0)) AS value
        FROM orders o JOIN t USING (order_id) WHERE o.status NOT IN ('Cancelled', 'Returned')
        GROUP BY o.channel ORDER BY value DESC""").fetchall()


def orders_by_status(db):
    return db.execute("SELECT status AS label, COUNT(*) AS value FROM orders GROUP BY status ORDER BY value DESC").fetchall()


def top_products(db, limit=5):
    return db.execute("""SELECT p.product_name AS label, SUM(i.quantity) AS value FROM order_items i
        JOIN orders o USING (order_id) JOIN products p USING (product_id)
        WHERE o.status NOT IN ('Cancelled', 'Returned') GROUP BY p.product_id ORDER BY value DESC LIMIT ?""",
                      (limit,)).fetchall()


def status_counts(db):
    return Counter({r["status"]: r["n"] for r in db.execute("SELECT status, COUNT(*) AS n FROM orders GROUP BY status")})
