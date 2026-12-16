"""All screens of the system, grouped by who uses them: public, customer, staff, manager."""

from . import ai, auth, domain
from .db import now
from .domain import ACTIVE_STATUSES, STATUS_LABEL, money, to_int
from .ui import badge, bars, csrf_field, e, packshot, pigment, stock_badge, table
from .web import home_for, redirect, route, session_cookie, Response


def safe_next(url):
    return url if url.startswith("/") and not url.startswith("//") else ""


# =========================================================================== public

@route("GET", "/")
def index(ctx):
    return redirect(home_for(ctx.user))


@route("GET", "/login")
def login_form(ctx):
    return ctx.page("Log in", login_html(ctx, ""))


def login_html(ctx, nxt):
    return f"""<h1>Log in</h1><div class="panel form"><form method="post" action="/login">
<input type="hidden" name="next" value="{e(nxt or ctx.q('next'))}">
<label>Username<input name="username" autocomplete="username" required></label>
<label>Password<input name="password" type="password" autocomplete="current-password" required></label>
<button>Log in</button> <a href="/register">Create an account</a></form></div>
<div class="panel"><h2>Demo accounts (test data)</h2>
{table(['Role', 'Username', 'Password', 'Sees'], [
    ['Customer', 'customer', 'customer123', 'Shop, cart, payment, my orders, assistant (VIP customer with history)'],
    ['Customer', 'newcustomer', 'customer123', 'Same screens, new customer without discounts'],
    ['Staff', 'staff', 'staff123', 'Order queue, stock, purchasing, customers (CRM)'],
    ['Manager', 'manager', 'manager123', 'Everything staff sees, plus dashboard, promos and forecast']])}</div>"""


@route("POST", "/login")
def login_post(ctx):
    token = auth.login(ctx.db, ctx.f("username"), ctx.f("password"))
    if not token:
        return ctx.page("Log in", login_html(ctx, ctx.f("next")), error="Wrong username or password.", status=401)
    user, _ = auth.session_user(ctx.db, token)
    return redirect(safe_next(ctx.f("next")) or home_for(user), cookie=session_cookie(token))


@route("GET", "/register")
def register_form(ctx):
    return ctx.page("Register", register_html({}))


def register_html(v):
    def val(k):
        return e(v.get(k, [""])[0] if v else "")
    return f"""<h1>Create an account</h1><div class="panel form"><form method="post" action="/register">
<label>Full name<input name="full_name" value="{val('full_name')}" required></label>
<label>City<input name="city" value="{val('city') or 'Almaty'}" required></label>
<label>Phone<input name="phone" inputmode="tel" placeholder="+7 777 123 45 67" value="{val('phone')}" required></label>
<label>Username<input name="username" value="{val('username')}" autocomplete="username" required></label>
<label>Password (min 6)<input name="password" type="password" autocomplete="new-password" required></label>
<button>Register</button></form></div>"""


@route("POST", "/register")
def register_post(ctx):
    try:
        auth.register_customer(ctx.db, ctx.f("username"), ctx.f("password"), ctx.f("full_name"),
                               ctx.f("city"), ctx.f("phone"))
    except ValueError as exc:
        return ctx.page("Register", register_html(ctx.form), error=str(exc), status=400)
    token = auth.login(ctx.db, ctx.f("username"), ctx.f("password"))
    return redirect("/shop", "Welcome to NurBeauty!", cookie=session_cookie(token))


@route("POST", "/logout", "any")
def logout(ctx):
    auth.logout(ctx.db, ctx.token)
    return redirect("/login", "You are logged out.", cookie=session_cookie("", clear=True))


# =========================================================================== customer: shop

@route("GET", "/shop")
def shop(ctx):
    category, search = ctx.q("category"), ctx.q("q").strip()[:40]
    can_buy = bool(ctx.user and ctx.user["role"] == "customer")
    chips = '<a class="chip" href="/shop"' + (' aria-current="true"' if not category else "") + ">All</a>"
    for c in domain.categories(ctx.db):
        chips += (f'<a class="chip" href="/shop?category={e(c)}"' + (' aria-current="true"' if c == category else "")
                  + f'><i style="background:{pigment(c)[1]}"></i>{e(c)}</a>')
    cards = []
    for p in domain.catalogue(ctx.db, category, search):
        left, bg = p["available"], pigment(p["category"])[0]
        if left <= 0:
            stock, buy = '<span class="stock out">Sold out</span>', '<button class="wide" disabled>Sold out</button>'
        else:
            stock = (f'<span class="stock low">Only {left} left</span>' if left <= 5 else '<span class="stock ok">In stock</span>')
            if can_buy:
                buy = (f'<form method="post" action="/cart/add">{csrf_field(ctx.csrf)}<input type="hidden" name="product_id" '
                       f'value="{p["product_id"]}"><input type="hidden" name="quantity" value="1"><button class="wide">Add to cart</button></form>')
            elif ctx.user is None:
                buy = '<a class="button wide ghost" href="/login?next=/shop">Log in to buy</a>'
            else:
                buy = ""
        cards.append(f'<article class="product"><div class="art" style="background:{bg}">{packshot(p["product_name"], p["category"])}</div>'
                     f'<div class="info"><h3>{e(p["product_name"])}</h3><p class="muted">{e(p["category"])}</p>'
                     f'<div class="line"><span class="price">{money(p["price_kzt"])}</span>{stock}</div>{buy}</div></article>')
    promo = ""
    if can_buy:
        seg, pct = domain.promo_for(ctx.db, ctx.user["customer_id"])
        if seg:
            promo = f'<p class="perk">{e(seg)} customer: {pct}% off, applied at checkout</p>'
    if not category and not search:
        art = "".join(f'<span class="disc d{i}">{packshot(n, c)}</span>' for i, (n, c) in enumerate(
            (("Vitamin C Serum", "Skincare"), ("Keratin Shampoo", "Haircare"), ("Matte Lipstick", "Makeup")), 1))
        head = (f'<section class="hero"><div class="copy"><h1>Beauty that&rsquo;s in stock.</h1>'
                f'<p>See how many are left before you order. Your items are reserved as soon as you check out.</p>{promo}</div>'
                f'<div class="art" aria-hidden="true">{art}</div></section>')
    else:
        head = f'<h1 class="page">{e(category or "Search results")}</h1>{promo}'
    body = (f'{head}<div class="toolbar"><div class="chips">{chips}</div><form method="get" action="/shop" class="search">'
            f'<input type="search" name="q" value="{e(search)}" placeholder="Search products" aria-label="Search products">'
            f'<button class="ghost">Search</button></form></div>'
            f'<div class="products">{"".join(cards) or "<p class=muted>No products match your search.</p>"}</div>')
    return ctx.page("Shop", body, "/shop")


@route("POST", "/cart/add", "customer")
def cart_add(ctx):
    domain.cart_add(ctx.db, ctx.user["user_id"], to_int(ctx.f("product_id"), "product", 1, 10**6), ctx.f("quantity", "1"))
    return redirect("/cart", "Added to cart.")


@route("GET", "/cart", "customer")
def cart(ctx):
    priced = domain.price_cart(ctx.db, ctx.user)
    if not priced["lines"]:
        return ctx.page("Cart", '<h1 class="page">Your cart</h1><div class="empty"><p>Your cart is empty.</p>'
                        '<a class="button" href="/shop">Browse products</a></div>')
    rows = ""
    for l in priced["lines"]:
        rows += (f'<li><div class="thumb" style="background:{pigment(l["category"])[0]}">{packshot(l["product_name"], l["category"])}</div>'
                 f'<div class="what"><b>{e(l["product_name"])}</b><span class="muted">{money(l["price_kzt"])} each</span></div>'
                 f'<form method="post" action="/cart/update" class="qty">{csrf_field(ctx.csrf)}'
                 f'<input type="hidden" name="product_id" value="{l["product_id"]}">'
                 f'<input type="number" name="quantity" value="{l["quantity"]}" min="0" max="{max(l["available"], 1)}" aria-label="Quantity of {e(l["product_name"])}">'
                 f'<button class="ghost small">Update</button></form><b class="sum">{money(l["quantity"] * l["price_kzt"])}</b></li>')
    promo = (f'<div class="sumrow perk-row"><span>{e(priced["segment"])} discount ({priced["pct"]}%)</span><span>&minus;{money(priced["discount"])}</span></div>'
             if priced["discount"] else "")
    free = ("" if priced["fee"] == 0 else f'<p class="muted small-note">Delivery is free from {money(domain.FREE_DELIVERY_FROM)}.</p>')
    body = (f'<h1 class="page">Your cart</h1><div class="cart"><ul class="lines">{rows}</ul><aside class="summary">'
            f'<div class="sumrow"><span>Goods</span><span>{money(priced["subtotal"])}</span></div>{promo}'
            f'<div class="sumrow"><span>Delivery</span><span>{money(priced["fee"])}</span></div>'
            f'<div class="sumrow total"><span>Total</span><span>{money(priced["total"])}</span></div>{free}'
            f'<a class="button wide" href="/checkout">Go to checkout</a><a class="plain-link center" href="/shop">Keep shopping</a></aside></div>')
    return ctx.page("Cart", body, "/cart")


@route("POST", "/cart/update", "customer")
def cart_update(ctx):
    domain.cart_set(ctx.db, ctx.user["user_id"], to_int(ctx.f("product_id"), "product", 1, 10**6), ctx.f("quantity"))
    return redirect("/cart", "Cart updated.")


@route("GET", "/checkout", "customer")
def checkout(ctx):
    priced = domain.price_cart(ctx.db, ctx.user)
    if not priced["lines"]:
        return redirect("/cart", "Your cart is empty.")
    city = ctx.db.execute("SELECT city FROM customers WHERE customer_id = ?", (ctx.user["customer_id"],)).fetchone()[0]
    options = "".join(f'<option>{p}</option>' for p in domain.PAYMENTS)
    body = (f'<h1>Checkout</h1><div class="panel form"><p>Total to pay: <b>{money(priced["total"])}</b>'
            f'{f" (includes {priced["pct"]}% {e(priced["segment"])} discount)" if priced["discount"] else ""}</p>'
            f'<form method="post" action="/checkout">{csrf_field(ctx.csrf)}'
            f'<label>Delivery city<input name="city" value="{e(city)}" required></label>'
            f'<label>Payment method<select name="payment">{options}</select></label>'
            f'<button>Place order</button></form></div>')
    return ctx.page("Checkout", body, "/cart")


@route("POST", "/checkout", "customer")
def checkout_post(ctx):
    order_id = domain.place_order(ctx.db, ctx.user, ctx.f("payment"), ctx.f("city"))
    if ctx.f("payment") in domain.ONLINE_PAYMENTS:
        return redirect(f"/pay/{order_id}", "Order confirmed. Please pay to continue.")
    return redirect(f"/my/orders/{order_id}", "Order confirmed. You pay when you receive it.")


@route("GET", r"/pay/(\d+)", "customer")
def pay_form(ctx, order_id):
    order = own_order(ctx, int(order_id))
    if order["status"] != "Confirmed":
        return redirect(f"/my/orders/{order_id}", "This order is already paid or closed.")
    total = domain.order_total(ctx.db, order["order_id"])["total"]
    body = (f'<h1>Pay for order #{order["order_id"]}</h1><div class="test"><b>TEST MODE.</b> No real money is charged. '
            f'Card <b>4242 4242 4242 4242</b> works; <b>4000 0000 0000 0002</b> is declined. Any future date and CVC.</div>'
            f'<div class="panel form"><p>Amount: <b>{money(total)}</b> via {e(order["payment_method"])}</p>'
            f'<form method="post" action="/pay/{order["order_id"]}" autocomplete="off">{csrf_field(ctx.csrf)}'
            f'<label>Card number<input name="card" inputmode="numeric" placeholder="4242 4242 4242 4242" required></label>'
            f'<div class="row"><label>Expiry<input name="exp" placeholder="12/30" required></label>'
            f'<label>CVC<input name="cvc" inputmode="numeric" placeholder="123" maxlength="4" required></label></div>'
            f'<button>Pay {money(total)}</button></form></div>')
    return ctx.page("Payment", body, "/my/orders")


@route("POST", r"/pay/(\d+)", "customer")
def pay_post(ctx, order_id):
    try:
        domain.pay_order(ctx.db, int(order_id), ctx.user["customer_id"], ctx.f("card"))
    except ValueError as exc:
        return ctx.page("Payment", f'<h1>Payment failed</h1><p><a class="button" href="/pay/{int(order_id)}">Try again</a></p>',
                        "/my/orders", error=str(exc), status=400)
    return redirect(f"/my/orders/{int(order_id)}", "Payment received. Thank you!")


def own_order(ctx, order_id):
    order = ctx.db.execute("SELECT * FROM orders WHERE order_id = ? AND customer_id = ?",
                           (order_id, ctx.user["customer_id"])).fetchone()
    if not order:
        raise ValueError("Order not found.")
    return order


@route("GET", "/my/orders", "customer")
def my_orders(ctx):
    rows = ctx.db.execute("SELECT * FROM orders WHERE customer_id = ? ORDER BY order_id DESC LIMIT 50",
                          (ctx.user["customer_id"],)).fetchall()
    data = [[f'<a href="/my/orders/{o["order_id"]}">#{o["order_id"]}</a>', e(o["created_at"]), badge(o["status"]),
             money(domain.order_total(ctx.db, o["order_id"])["total"])] for o in rows]
    return ctx.page("My orders", f'<h1>My orders</h1>{table(["Order", "Placed", "Status", "Total"], data, "You have no orders yet.")}', "/my/orders")


def order_view(ctx, order, role):
    items = ctx.db.execute("""SELECT p.product_name, i.quantity, i.unit_price_kzt FROM order_items i
                              JOIN products p USING (product_id) WHERE i.order_id = ?""", (order["order_id"],)).fetchall()
    totals = domain.order_total(ctx.db, order["order_id"])
    lines = table(["Product", "Qty", "Price", "Sum"],
                  [[e(i["product_name"]), i["quantity"], money(i["unit_price_kzt"]), money(i["quantity"] * i["unit_price_kzt"])] for i in items])
    done = {s: t for s, t in domain.timeline(order)}
    cancelled = order["status"] in ("Cancelled", "Returned")
    reached = domain.STEPS.index(order["status"]) if order["status"] in domain.STEPS else -1
    steps = "".join(
        f'<li class="{"done" if i <= reached else ""}"><div><b>{s}</b><small>{e(done[s]) if i <= reached and done[s] else ""}</small></div></li>'
        for i, s in enumerate(domain.STEPS))
    buttons = ""
    base = "/my/orders" if role == "customer" else "/staff/orders"
    for target in domain.next_actions(order, role):
        cls = "danger" if target == "Cancelled" else ""
        target_url = f"/my/orders/{order['order_id']}/cancel" if role == "customer" else f"{base}/{order['order_id']}/status"
        buttons += (f'<form method="post" action="{target_url}" class="row">{csrf_field(ctx.csrf)}'
                    f'<input type="hidden" name="status" value="{target}"><button class="{cls}">{STATUS_LABEL[target]}</button></form>')
    if role == "customer" and order["status"] == "Confirmed" and order["payment_method"] in domain.ONLINE_PAYMENTS:
        buttons = f'<a class="button" href="/pay/{order["order_id"]}">Pay now</a> ' + buttons
    note = f'<p class="message error">{e(order["cancel_or_return_reason"] or order["status"])}</p>' if cancelled else ""
    who = ""
    if role != "customer":
        c = ctx.db.execute("SELECT * FROM customers WHERE customer_id = ?", (order["customer_id"],)).fetchone()
        who = (f'<p>Customer: <a href="/staff/customers/{c["customer_id"]}">{e(c["full_name"])}</a> '
               f'{badge(c["segment"])} &middot; {e(c["phone_masked"])}</p>')
    promo = f' &middot; {e(order["promo_segment"])} promo {order["discount_pct"]}%' if order["promo_segment"] else ""
    return (f'<h1>Order #{order["order_id"]} {badge(order["status"])}</h1>{note}{who}'
            f'<p class="muted">{e(order["channel"])} &middot; {e(order["payment_method"])} &middot; {e(order["delivery_city"])}'
            f' &middot; placed {e(order["created_at"])}{promo}</p>'
            f'<div class="grid two"><div class="panel"><h2>Progress</h2><ul class="steps">{steps}</ul>'
            f'<div class="row">{buttons}</div></div><div class="panel"><h2>Items</h2>{lines}'
            f'<p>Delivery: {money(totals["fee"])}<br><b>Total: {money(totals["total"])}</b></p></div></div>')


@route("GET", r"/my/orders/(\d+)", "customer")
def my_order(ctx, order_id):
    return ctx.page(f"Order {order_id}", order_view(ctx, own_order(ctx, int(order_id)), "customer"), "/my/orders")


@route("POST", r"/my/orders/(\d+)/cancel", "customer")
def my_order_cancel(ctx, order_id):
    domain.change_status(ctx.db, int(order_id), "Cancelled", "customer", ctx.user["customer_id"])
    return redirect(f"/my/orders/{int(order_id)}", "Order cancelled. The reserved items are back in stock.")


# =========================================================================== AI assistant (all visitors)

@route("GET", "/chat")
def chat(ctx):
    return ctx.page("Assistant", chat_html(ctx), "/chat")


def chat_html(ctx, latest=None):
    history = []
    if ctx.user:
        history = ctx.db.execute("SELECT question, answer FROM chat_log WHERE user_id = ? ORDER BY chat_id DESC LIMIT 8",
                                 (ctx.user["user_id"],)).fetchall()[::-1]
    elif latest:
        history = [latest]
    bubbles = "".join(f'<div class="bubble me">{e(h["question"])}</div><div class="bubble bot">{e(h["answer"])}</div>' for h in history)
    hint = ('<p class="muted">Try: "is liquid foundation in stock?", "есть тональный крем?", "how long is delivery?", '
            '"recommend something for skin", "where is order 5?"</p>')
    return (f'<h1>NurBeauty assistant</h1><p class="muted">AI helper: answers from our live stock and FAQ in English and Russian.</p>'
            f'<div class="chat">{bubbles or "<div class=bubble>Hello! Ask me about products, stock, delivery or your order.</div>"}</div>'
            f'<form method="post" action="/chat" class="row"><input name="question" maxlength="300" placeholder="Type your question" '
            f'aria-label="Question" style="flex:1;min-width:200px" required autofocus>{csrf_field(ctx.csrf)}<button>Send</button></form>{hint}')


@route("POST", "/chat")
def chat_post(ctx):
    text, intent, conf = ai.answer(ctx.db, ctx.f("question"), ctx.user)
    return ctx.page("Assistant", chat_html(ctx, {"question": ctx.f("question")[:300], "answer": text}), "/chat")


# =========================================================================== staff: orders

@route("GET", "/staff/orders", "staff")
def staff_orders(ctx):
    status, channel = ctx.q("status"), ctx.q("channel")
    where, params = [], []
    if status == "active":
        where.append("o.status IN (%s)" % ",".join("?" * len(ACTIVE_STATUSES)))
        params += ACTIVE_STATUSES
    elif status:
        where.append("o.status = ?")
        params.append(status)
    if channel:
        where.append("o.channel = ?")
        params.append(channel)
    sql = f"""SELECT o.*, c.full_name FROM orders o JOIN customers c USING (customer_id)
              {"WHERE " + " AND ".join(where) if where else ""} ORDER BY o.order_id DESC LIMIT 100"""
    rows = ctx.db.execute(sql, params).fetchall()
    data = [[f'<a href="/staff/orders/{o["order_id"]}">#{o["order_id"]}</a>', e(o["created_at"]), e(o["full_name"]),
             e(o["channel"]), badge(o["status"]), money(domain.order_total(ctx.db, o["order_id"])["total"])] for o in rows]
    counts = domain.status_counts(ctx.db)
    pills = '<a href="/staff/orders?status=active"%s>To process (%d)</a>' % (
        ' aria-current="true"' if status == "active" else "", sum(counts[s] for s in ACTIVE_STATUSES))
    for s in ("Confirmed", "Paid", "Packed", "Shipped", "Delivered", "Cancelled"):
        pills += f'<a href="/staff/orders?status={s}"' + (' aria-current="true"' if status == s else "") + f">{s} ({counts[s]})</a>"
    pills += '<a href="/staff/orders">All</a>'
    channels = "".join(f'<option{" selected" if c == channel else ""}>{c}</option>' for c in domain.CHANNELS)
    body = (f'{stock_alert(ctx)}<h1>Order queue</h1><div class="pills">{pills}</div>'
            f'<form method="get" action="/staff/orders" class="row"><input type="hidden" name="status" value="{e(status)}">'
            f'<select name="channel" aria-label="Channel"><option value="">All channels</option>{channels}</select>'
            f'<button class="secondary">Filter</button></form>'
            f'{table(["Order", "Placed", "Customer", "Channel", "Status", "Total"], data, "No orders match.")}'
            '<p class="muted">Showing the 100 newest matching orders.</p>')
    return ctx.page("Orders", body, "/staff/orders")


def stock_alert(ctx):
    low = domain.low_stock(ctx.db)
    if not low:
        return ""
    names = ", ".join(f'{e(p["product_name"])} ({p["available"]})' for p in low[:4])
    more = f" and {len(low) - 4} more" if len(low) > 4 else ""
    return f'<div class="alert"><b>Low stock:</b> {names}{more}. <a href="/staff/purchase">Open purchasing</a></div>'


@route("GET", r"/staff/orders/(\d+)", "staff")
def staff_order(ctx, order_id):
    order = ctx.db.execute("SELECT * FROM orders WHERE order_id = ?", (int(order_id),)).fetchone()
    if not order:
        raise ValueError("Order not found.")
    return ctx.page(f"Order {order_id}", order_view(ctx, order, ctx.user["role"]), "/staff/orders")


@route("POST", r"/staff/orders/(\d+)/status", "staff")
def staff_order_status(ctx, order_id):
    domain.change_status(ctx.db, int(order_id), ctx.f("status"), "staff")
    return redirect(f"/staff/orders/{int(order_id)}", f"Order is now {ctx.f('status').lower()}.")


# =========================================================================== staff: stock and suppliers

@route("GET", "/staff/stock", "staff")
def staff_stock(ctx):
    rows = []
    for p, incoming in domain.stock_table(ctx.db):
        rows.append([e(p["product_name"]), e(p["category"]), p["stock_qty"], p["reserved_qty"], f"<b>{p['available']}</b>",
                     p["reorder_level"], stock_badge(p["available"], p["reorder_level"]),
                     f"+{incoming}" if incoming else "", e(p["supplier_name"])])
    body = (f'{stock_alert(ctx)}<h1>Stock</h1><p class="muted">Available = in warehouse minus reserved for open orders. '
            f'A product is low when available is at or below its reorder level.</p>'
            f'{table(["Product", "Category", "In warehouse", "Reserved", "Available", "Reorder at", "State", "On order", "Supplier"], rows)}')
    return ctx.page("Stock", body, "/staff/stock")


@route("GET", "/staff/purchase", "staff")
def purchase(ctx):
    suggestions = ai.reorder_suggestions(ctx.db)
    by_supplier = {}
    for s in suggestions:
        by_supplier.setdefault(s["product"]["supplier_id"], []).append(s)
    blocks = ""
    for supplier_id, items in by_supplier.items():
        sup = items[0]["product"]
        rows = [[e(i["product"]["product_name"]), i["product"]["available"], f"{i['rate']:.2f}/day",
                 "-" if i["cover"] is None else f"{i['cover']:.0f} days", f"<b>{i['suggest']}</b>",
                 money(i["suggest"] * i["product"]["cost_kzt"])] for i in items]
        blocks += (f'<div class="panel"><h2>{e(sup["supplier_name"])} <span class="muted">delivery {sup["lead_time_days"]} days</span></h2>'
                   f'{table(["Product", "Available", "AI demand", "Cover", "Suggested qty", "Cost"], rows)}'
                   f'<form method="post" action="/staff/purchase">{csrf_field(ctx.csrf)}<input type="hidden" name="supplier_id" value="{supplier_id}">'
                   f'<button>Order these from {e(sup["supplier_name"])}</button></form></div>')
    if not blocks:
        blocks = '<p class="message ok">No reorder needed right now: all products have enough stock.</p>'
    pos = []
    for o in domain.purchase_orders(ctx.db):
        action = (f'<form method="post" action="/staff/purchase/{o["po_id"]}/receive">{csrf_field(ctx.csrf)}'
                  f'<button class="secondary">Mark received</button></form>') if o["status"] == "Ordered" else e(o["received_at"])
        pos.append([f'PO-{o["po_id"]}', e(o["supplier_name"]), o["units"], money(o["cost"]), e(o["created_at"]),
                    e(o["expected_at"]), badge(o["status"]), action])
    sup = [[e(s["supplier_name"]), e(s["city"]), e(s["supplier_type"]), f'<b>{s["lead_time_days"]} days</b>', s["products"], s["open_orders"]]
           for s in domain.suppliers(ctx.db)]
    body = (f'<h1>Purchasing</h1><h2>Reorder suggestions</h2>{blocks}<h2>Supplier orders</h2>'
            f'{table(["Order", "Supplier", "Units", "Cost", "Created", "Expected", "Status", ""], pos, "No supplier orders yet.")}'
            f'<h2>Suppliers and delivery times</h2>{table(["Supplier", "City", "Type", "Delivery time", "Products", "Open orders"], sup)}')
    return ctx.page("Purchasing", body, "/staff/purchase")


@route("POST", "/staff/purchase", "staff")
def purchase_post(ctx):
    supplier_id = to_int(ctx.f("supplier_id"), "supplier", 1, 10**6)
    lines = [(s["product"]["product_id"], s["suggest"]) for s in ai.reorder_suggestions(ctx.db)
             if s["product"]["supplier_id"] == supplier_id]
    po_id = domain.create_purchase_order(ctx.db, supplier_id, lines)
    return redirect("/staff/purchase", f"Supplier order PO-{po_id} created.")


@route("POST", r"/staff/purchase/(\d+)/receive", "staff")
def purchase_receive(ctx, po_id):
    domain.receive_purchase_order(ctx.db, int(po_id))
    return redirect("/staff/stock", f"PO-{int(po_id)} received. Stock increased.")


# =========================================================================== staff: CRM

@route("GET", "/staff/customers", "staff")
def customers(ctx):
    segment = ctx.q("segment")
    rows = ctx.db.execute("""SELECT c.*, COUNT(o.order_id) AS orders FROM customers c
                             LEFT JOIN orders o USING (customer_id) WHERE (? = '' OR c.segment = ?)
                             GROUP BY c.customer_id ORDER BY orders DESC, c.customer_id LIMIT 100""", (segment, segment)).fetchall()
    pills = '<a href="/staff/customers">All</a>' + "".join(
        f'<a href="/staff/customers?segment={s}"' + (' aria-current="true"' if s == segment else "") + f">{s}</a>" for s in domain.SEGMENTS)
    data = [[f'<a href="/staff/customers/{c["customer_id"]}">{e(c["full_name"])}</a>', badge(c["segment"]), e(c["city"]),
             e(c["preferred_channel"]), c["orders"]] for c in rows]
    return ctx.page("Customers", f'<h1>Customers (CRM)</h1><div class="pills">{pills}</div>'
                    f'{table(["Customer", "Group", "City", "Channel", "Orders"], data)}'
                    '<p class="muted">Groups are calculated from order history. Showing up to 100 customers.</p>', "/staff/customers")


@route("GET", r"/staff/customers/(\d+)", "staff")
def customer_detail(ctx, customer_id):
    c = ctx.db.execute("SELECT * FROM customers WHERE customer_id = ?", (int(customer_id),)).fetchone()
    if not c:
        raise ValueError("Customer not found.")
    s = domain.customer_summary(ctx.db, c["customer_id"])
    orders = ctx.db.execute("SELECT * FROM orders WHERE customer_id = ? ORDER BY order_id DESC", (c["customer_id"],)).fetchall()
    data = [[f'<a href="/staff/orders/{o["order_id"]}">#{o["order_id"]}</a>', e(o["created_at"]), e(o["channel"]), badge(o["status"]),
             f'{o["discount_pct"]}%' if o["discount_pct"] else "", money(domain.order_total(ctx.db, o["order_id"])["total"])] for o in orders]
    seg, pct = domain.promo_for(ctx.db, c["customer_id"])
    promo = f"Automatic promo: {pct}%" if seg else "No automatic promo for this group right now"
    body = (f'<h1>{e(c["full_name"])} {badge(c["segment"])}</h1><p class="muted">{e(c["city"])} &middot; {e(c["phone_masked"])} &middot; '
            f'prefers {e(c["preferred_channel"])} &middot; registered {e(c["registration_date"])}</p>'
            f'<div class="kpis"><div class="kpi"><div class="label">Orders</div><div class="value">{s["orders"]}</div></div>'
            f'<div class="kpi"><div class="label">Delivered</div><div class="value">{s["delivered"]}</div></div>'
            f'<div class="kpi"><div class="label">Spent</div><div class="value">{money(s["spend"])}</div></div></div>'
            f'<p><b>{promo}</b></p><h2>Order history</h2>{table(["Order", "Placed", "Channel", "Status", "Discount", "Total"], data, "No orders yet.")}')
    return ctx.page("Customer", body, "/staff/customers")


@route("GET", "/staff/questions", "staff")
def questions(ctx):
    rows = ctx.db.execute("""SELECT l.*, u.display_name FROM chat_log l LEFT JOIN users u USING (user_id)
                             WHERE l.handoff = 1 ORDER BY chat_id DESC LIMIT 50""").fetchall()
    stats = ctx.db.execute("SELECT COUNT(*) AS n, COALESCE(SUM(handoff), 0) AS h FROM chat_log").fetchone()
    data = [[e(r["created_at"]), e(r["display_name"] or "Guest"), e(r["question"])] for r in rows]
    return ctx.page("Questions", f'<h1>Questions the assistant could not answer</h1><p class="muted">{stats["n"]} questions asked, '
                    f'{stats["h"]} passed to the team.</p>{table(["When", "Who", "Question"], data, "No open questions.")}', "/staff/questions")


# =========================================================================== manager

@route("GET", "/manager", "manager")
def dashboard(ctx):
    cards = "".join(
        f'<div class="kpi k{i}"><span class="name">{e(k["label"])}</span><b class="value">{e(k["value"])}</b>'
        f'<p class="hint">{e(k["hint"])}</p><p class="use">{e(k["decision"])}</p></div>'
        for i, k in enumerate(domain.kpis(ctx.db)))
    low = [[e(p["product_name"]), p["available"], p["reorder_level"], e(p["supplier_name"]), f'{p["lead_time_days"]} days']
           for p in domain.low_stock(ctx.db)]
    body = (f'<h1>Manager dashboard</h1><p class="muted">Live numbers from the same database the shop and the warehouse use. '
            f'Place an order in the shop and refresh this page.</p><div class="kpis">{cards}</div>'
            f'<div class="grid two"><div class="panel"><h2>Revenue by channel</h2>{bars(domain.revenue_by_channel(ctx.db), money)}</div>'
            f'<div class="panel"><h2>Orders by status</h2>{bars(domain.orders_by_status(ctx.db))}</div>'
            f'<div class="panel"><h2>Top products (units)</h2>{bars(domain.top_products(ctx.db))}</div>'
            f'<div class="panel" style="grid-column:1/-1"><h2>Low-stock products</h2>{table(["Product", "Available", "Reorder at", "Supplier", "Delivery"], low, "Nothing to reorder.")}'
            f'<p><a href="/staff/purchase">Go to purchasing</a></p></div></div>')
    return ctx.page("Dashboard", body, "/manager")


@route("GET", "/manager/promos", "manager")
def promos(ctx):
    cards = ""
    for r in domain.segment_overview(ctx.db):
        used = ctx.db.execute("SELECT COUNT(*) FROM orders WHERE promo_segment = ?", (r["segment"],)).fetchone()[0]
        cards += (f'<div class="panel"><h2>{badge(r["segment"])} <span class="muted">{r["customers"]} customers</span></h2>'
                  f'<p class="muted">{e(r["description"])}</p><p>Revenue: <b>{money(r["revenue"])}</b> &middot; orders with this promo: <b>{used}</b></p>'
                  f'<form method="post" action="/manager/promos" class="row">{csrf_field(ctx.csrf)}<input type="hidden" name="segment" value="{r["segment"]}">'
                  f'<label>Discount %<input type="number" name="discount" min="0" max="50" value="{r["discount_pct"]}"></label>'
                  f'<label><input type="checkbox" name="active" value="1" {"checked" if r["active"] else ""} style="display:inline;width:auto;min-height:0"> Active</label>'
                  f'<button>Save</button></form></div>')
    return ctx.page("Promos", f'<h1>Customer groups and automatic promos</h1><p class="muted">An active promo is applied '
                    f'automatically at checkout to every customer in that group. No code needed.</p><div class="grid two">{cards}</div>', "/manager/promos")


@route("POST", "/manager/promos", "manager")
def promos_post(ctx):
    domain.set_promo(ctx.db, ctx.f("segment"), ctx.f("discount"), ctx.f("active") == "1")
    return redirect("/manager/promos", f"Promo for {ctx.f('segment')} saved.")


@route("GET", "/manager/forecast", "manager")
def forecast(ctx):
    bt = ai.backtest(ctx.db)
    rows = [[e(r["product"]["product_name"]), r["product"]["available"], f"{r['rate']:.2f}", f"{r['next14']:.1f}",
             "-" if r["cover"] is None else f"{r['cover']:.0f}", f"{r['product']['lead_time_days']}",
             badge("Reorder", "low") if r["urgent"] else badge("OK", "ok"), r["suggest"] or ""] for r in ai.forecast_table(ctx.db)]
    better = bt["mae_model"] <= bt["mae_naive"]
    verdict = ("The forecast is closer to reality than the naive baseline." if better
               else "On this short window the naive baseline was closer. More history will help the model.")
    body = (f'<h1>AI demand forecast</h1><p class="muted">Method: each day of the last {ai.WINDOW_DAYS} days is weighted, recent days count more '
            f'(half-life {int(ai.HALF_LIFE)} days). The result is units per day for each product. History ends on {e(bt["end"])}.</p>'
            f'<div class="panel"><h2>How good is it? (backtest)</h2><p>We hid the last {ai.HORIZON_DAYS} days ({e(bt["cutoff"])} to {e(bt["end"])}) and forecast them. '
            f'Average error per product: <b>{bt["mae_model"]:.2f} units</b> for the forecast versus <b>{bt["mae_naive"]:.2f} units</b> for the '
            f'baseline "same as the previous 14 days". {verdict}</p></div>'
            f'{table(["Product", "Available", "Units/day", "Next 14 days", "Days of cover", "Delivery days", "State", "Suggested order"], rows)}')
    return ctx.page("Forecast", body, "/manager/forecast")
