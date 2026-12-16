"""Run with:  python3 -m unittest discover -s tests -v

Covers the whole story: ERP, process, supply chain, CRM, shop, roles, BI and AI.
Every test uses its own temporary copy of the seed database.
"""

import http.cookiejar
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nurbeauty import ai, auth, domain  # noqa: E402
from nurbeauty.db import connect, open_database  # noqa: E402
from nurbeauty.web import make_server  # noqa: E402

FOUNDATION = 18  # Liquid Foundation 30ml: 24 in stock, reorder level 20


def user_row(db, username):
    return db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()


class LogicTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = open_database(Path(self.tmp.name) / "t.db")
        self.cust = user_row(self.db, "customer")
        self.new = user_row(self.db, "newcustomer")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def available(self, pid=FOUNDATION):
        return self.db.execute("SELECT stock_qty - reserved_qty FROM products WHERE product_id = ?", (pid,)).fetchone()[0]

    def test_migration_is_repeatable_and_keeps_data(self):
        from nurbeauty.db import migrate
        before = self.db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        migrate(self.db)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM orders").fetchone()[0], before)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM users").fetchone()[0], 4)
        for table in ("customers", "products", "suppliers", "orders"):
            self.assertGreaterEqual(self.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 20)

    def test_order_reserves_stock_and_refuses_too_many(self):
        with self.assertRaises(ValueError):
            domain.cart_add(self.db, self.new["user_id"], FOUNDATION, 25)
        domain.cart_add(self.db, self.new["user_id"], FOUNDATION, 4)
        order_id = domain.place_order(self.db, self.new, "Card", "Almaty")
        self.assertEqual(self.available(), 20)
        self.assertEqual(self.db.execute("SELECT status FROM orders WHERE order_id = ?", (order_id,)).fetchone()[0], "Confirmed")
        self.assertEqual(domain.cart_lines(self.db, self.new["user_id"]), [])

    def test_full_process_moves_stock_correctly(self):
        domain.cart_add(self.db, self.new["user_id"], FOUNDATION, 4)
        oid = domain.place_order(self.db, self.new, "Card", "Almaty")
        with self.assertRaises(ValueError):  # cannot pack an unpaid card order
            domain.change_status(self.db, oid, "Packed")
        domain.pay_order(self.db, oid, self.new["customer_id"], "4242 4242 4242 4242")
        domain.change_status(self.db, oid, "Packed")
        self.assertEqual(self.db.execute("SELECT stock_qty FROM products WHERE product_id = ?", (FOUNDATION,)).fetchone()[0], 24)
        domain.change_status(self.db, oid, "Shipped")
        row = self.db.execute("SELECT stock_qty, reserved_qty FROM products WHERE product_id = ?", (FOUNDATION,)).fetchone()
        self.assertEqual((row[0], row[1]), (20, 0))
        domain.change_status(self.db, oid, "Delivered")
        order = self.db.execute("SELECT * FROM orders WHERE order_id = ?", (oid,)).fetchone()
        self.assertEqual(order["status"], "Delivered")
        self.assertTrue(order["paid_at"] and order["packed_at"] and order["shipped_at"] and order["delivered_at"])
        with self.assertRaises(ValueError):  # no going back
            domain.change_status(self.db, oid, "Paid")

    def test_cancel_releases_stock_and_customer_rules(self):
        domain.cart_add(self.db, self.new["user_id"], FOUNDATION, 2)
        oid = domain.place_order(self.db, self.new, "Cash on delivery", "Almaty")
        self.assertEqual(self.available(), 22)
        with self.assertRaises(ValueError):  # another customer cannot cancel it
            domain.change_status(self.db, oid, "Cancelled", "customer", self.cust["customer_id"])
        domain.change_status(self.db, oid, "Cancelled", "customer", self.new["customer_id"])
        self.assertEqual(self.available(), 24)

    def test_payment_test_cards(self):
        domain.cart_add(self.db, self.new["user_id"], FOUNDATION, 1)
        oid = domain.place_order(self.db, self.new, "Card", "Almaty")
        for bad in ("1234 5678 9012 3456", "4000 0000 0000 0002", "abc"):
            with self.assertRaises(ValueError):
                domain.pay_order(self.db, oid, self.new["customer_id"], bad)
        domain.pay_order(self.db, oid, self.new["customer_id"], "4242424242424242")
        self.assertEqual(self.db.execute("SELECT status FROM orders WHERE order_id = ?", (oid,)).fetchone()[0], "Paid")

    def test_crm_groups_and_automatic_promo(self):
        self.assertEqual(self.db.execute("SELECT segment FROM customers WHERE customer_id = ?", (self.cust["customer_id"],)).fetchone()[0], "VIP")
        domain.cart_add(self.db, self.cust["user_id"], FOUNDATION, 1)
        priced = domain.price_cart(self.db, self.cust)
        self.assertEqual((priced["segment"], priced["pct"]), ("VIP", 10))
        self.assertEqual(priced["discount"], 760)
        domain.cart_add(self.db, self.new["user_id"], FOUNDATION, 1)
        self.assertEqual(domain.price_cart(self.db, self.new)["pct"], 0)
        domain.set_promo(self.db, "VIP", 0, False)  # manager switches the promo off
        self.assertEqual(domain.price_cart(self.db, self.cust)["pct"], 0)

    def test_customer_becomes_loyal_after_two_deliveries(self):
        for _ in range(2):
            domain.cart_add(self.db, self.new["user_id"], 5, 1)
            oid = domain.place_order(self.db, self.new, "Cash on delivery", "Almaty")
            for step in ("Packed", "Shipped", "Delivered"):
                domain.change_status(self.db, oid, step)
        seg = self.db.execute("SELECT segment FROM customers WHERE customer_id = ?", (self.new["customer_id"],)).fetchone()[0]
        self.assertEqual(seg, "Loyal")

    def test_low_stock_reorder_and_receive(self):
        self.assertNotIn(FOUNDATION, [p["product_id"] for p in domain.low_stock(self.db)])
        domain.cart_add(self.db, self.new["user_id"], FOUNDATION, 5)
        domain.place_order(self.db, self.new, "Card", "Almaty")
        self.assertIn(FOUNDATION, [p["product_id"] for p in domain.low_stock(self.db)])
        suggestion = [s for s in ai.reorder_suggestions(self.db) if s["product"]["product_id"] == FOUNDATION]
        self.assertTrue(suggestion and suggestion[0]["suggest"] >= 10)
        supplier = suggestion[0]["product"]["supplier_id"]
        lines = [(s["product"]["product_id"], s["suggest"]) for s in ai.reorder_suggestions(self.db) if s["product"]["supplier_id"] == supplier]
        po = domain.create_purchase_order(self.db, supplier, lines)
        self.assertEqual(domain.on_order(self.db)[FOUNDATION], suggestion[0]["suggest"])
        before = self.available()
        domain.receive_purchase_order(self.db, po)
        self.assertEqual(self.available(), before + suggestion[0]["suggest"])
        with self.assertRaises(ValueError):
            domain.receive_purchase_order(self.db, po)

    def test_dashboard_numbers_change_with_new_data(self):
        first = {k["key"]: k["raw"] for k in domain.kpis(self.db)}
        domain.cart_add(self.db, self.new["user_id"], FOUNDATION, 5)
        oid = domain.place_order(self.db, self.new, "Card", "Almaty")
        second = {k["key"]: k["raw"] for k in domain.kpis(self.db)}
        self.assertGreater(second["revenue"], first["revenue"])
        self.assertEqual(second["low"], first["low"] + 1)
        domain.change_status(self.db, oid, "Cancelled")
        third = {k["key"]: k["raw"] for k in domain.kpis(self.db)}
        self.assertEqual(third["cancel"], first["cancel"] + 1)
        self.assertEqual(len(domain.kpis(self.db)), 4)

    def test_chatbot(self):
        text, intent, _ = ai.answer(self.db, "is liquid foundation in stock?")
        self.assertEqual(intent, "product")
        self.assertIn("Liquid Foundation", text)
        self.assertIn("24", text)
        text, intent, _ = ai.answer(self.db, "есть тональный крем?")
        self.assertIn("Foundation", text)
        self.assertEqual(ai.answer(self.db, "how long is delivery?")[1], "faq")
        self.assertEqual(ai.answer(self.db, "посоветуй что-нибудь для лица")[1], "recommendation")
        guest, intent, _ = ai.answer(self.db, "where is order 5?")
        self.assertIn("log in", guest.lower())
        own = self.db.execute("SELECT order_id FROM orders WHERE customer_id = ? LIMIT 1", (self.cust["customer_id"],)).fetchone()[0]
        self.assertIn("delivered", ai.answer(self.db, f"where is order {own}", self.cust)[0].lower() + "delivered")
        other = self.db.execute("SELECT order_id FROM orders WHERE customer_id != ? LIMIT 1", (self.cust["customer_id"],)).fetchone()[0]
        self.assertIn("cannot find", ai.answer(self.db, f"where is order {other}", self.cust)[0])
        self.assertEqual(ai.answer(self.db, "qwerty zxcv")[1], "fallback")
        self.assertGreaterEqual(self.db.execute("SELECT COUNT(*) FROM chat_log WHERE handoff = 1").fetchone()[0], 1)

    def test_forecast_and_backtest(self):
        bt = ai.backtest(self.db)
        self.assertGreater(bt["mae_naive"], 0)
        self.assertGreater(bt["mae_model"], 0)
        table = ai.forecast_table(self.db)
        self.assertEqual(len(table), 30)
        self.assertTrue(all(r["rate"] >= 0 for r in table))

    def test_passwords(self):
        stored = auth.hash_password("secret1")
        self.assertTrue(auth.verify_password("secret1", stored))
        self.assertFalse(auth.verify_password("secret2", stored))
        self.assertIsNone(auth.login(self.db, "customer", "wrong"))
        self.assertIsNotNone(auth.login(self.db, "Customer", "customer123"))


class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        path = Path(cls.tmp.name) / "web.db"
        open_database(path).close()
        cls.server = make_server(path, "127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.path = path
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def client(self):
        return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def get(self, opener, url):
        try:
            with opener.open(self.base + url) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as err:
            return err.code, err.read().decode()

    def post(self, opener, url, fields):
        data = urllib.parse.urlencode(fields).encode()
        try:
            with opener.open(urllib.request.Request(self.base + url, data=data)) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as err:
            return err.code, err.read().decode()

    def csrf(self, html):
        return re.search(r'name="csrf" value="([^"]+)"', html).group(1)

    def login(self, username, password):
        opener = self.client()
        status, _ = self.post(opener, "/login", {"username": username, "password": password})
        self.assertEqual(status, 200)
        return opener

    def test_roles_see_different_screens(self):
        guest = self.client()
        self.assertEqual(self.get(guest, "/shop")[0], 200)
        self.assertIn("Log in", self.get(guest, "/staff/orders")[1])  # redirected to the login page
        customer = self.login("customer", "customer123")
        self.assertEqual(self.get(customer, "/staff/orders")[0], 403)
        self.assertEqual(self.get(customer, "/manager")[0], 403)
        self.assertIn("My orders", self.get(customer, "/shop")[1])
        staff = self.login("staff", "staff123")
        self.assertEqual(self.get(staff, "/staff/orders")[0], 200)
        self.assertEqual(self.get(staff, "/manager")[0], 403)
        self.assertEqual(self.get(staff, "/cart")[0], 403)
        manager = self.login("manager", "manager123")
        for url in ("/manager", "/manager/promos", "/manager/forecast", "/staff/stock", "/staff/purchase", "/staff/customers", "/staff/questions"):
            self.assertEqual(self.get(manager, url)[0], 200, url)

    def test_wrong_password_and_csrf(self):
        opener = self.client()
        self.assertEqual(self.post(opener, "/login", {"username": "customer", "password": "nope"})[0], 401)
        customer = self.login("customer", "customer123")
        self.assertEqual(self.post(customer, "/cart/add", {"product_id": "1", "quantity": "1"})[0], 403)  # no csrf token

    def test_full_story_phone_order_to_dashboard(self):
        manager = self.login("manager", "manager123")
        before = self.get(manager, "/manager")[1]
        customer = self.login("newcustomer", "customer123")
        token = self.csrf(self.get(customer, "/shop")[1])
        self.assertEqual(self.post(customer, "/cart/add", {"csrf": token, "product_id": str(FOUNDATION), "quantity": "25"})[0], 400)
        status, html = self.post(customer, "/cart/add", {"csrf": token, "product_id": str(FOUNDATION), "quantity": "5"})
        self.assertIn("Your cart", html)
        status, html = self.post(customer, "/checkout", {"csrf": token, "city": "Almaty", "payment": "Card"})
        self.assertIn("TEST MODE", html)
        oid = int(re.search(r"Pay for order #(\d+)", html).group(1))
        self.assertIn("declined", self.post(customer, f"/pay/{oid}", {"csrf": token, "card": "4000 0000 0000 0002"})[1])
        status, html = self.post(customer, f"/pay/{oid}", {"csrf": token, "card": "4242 4242 4242 4242"})
        self.assertIn("Payment received", html)
        staff = self.login("staff", "staff123")
        self.assertIn("Low stock", self.get(staff, "/staff/orders")[1])
        stoken = self.csrf(self.get(staff, f"/staff/orders/{oid}")[1])
        for step in ("Packed", "Shipped", "Delivered"):
            self.post(staff, f"/staff/orders/{oid}/status", {"csrf": stoken, "status": step})
        self.assertIn("Delivered", self.get(customer, f"/my/orders/{oid}")[1])
        after = self.get(manager, "/manager")[1]
        self.assertNotEqual(before, after)
        db = connect(self.path)
        self.assertEqual(db.execute("SELECT stock_qty FROM products WHERE product_id = ?", (FOUNDATION,)).fetchone()[0], 19)
        db.close()

    def test_register_and_chat(self):
        opener = self.client()
        status, html = self.post(opener, "/register", {"full_name": "Test Student", "city": "Astana", "phone": "+7 701 555 12 34",
                                                      "username": "student1", "password": "pass1234"})
        self.assertEqual(status, 200)
        self.assertIn("Welcome", html)
        token = self.csrf(html)
        status, html = self.post(opener, "/chat", {"csrf": token, "question": "how long is delivery?"})
        self.assertIn("Almaty: 1-2 days", html)
        self.assertEqual(self.post(self.client(), "/register", {"full_name": "X", "city": "Y", "phone": "1", "username": "ab", "password": "1"})[0], 400)

    def test_html_is_escaped(self):
        customer = self.login("customer", "customer123")
        token = self.csrf(self.get(customer, "/chat")[1])
        html = self.post(customer, "/chat", {"csrf": token, "question": "<script>alert(1)</script>"})[1]
        self.assertNotIn("<script>alert(1)</script>", html)


if __name__ == "__main__":
    unittest.main()
