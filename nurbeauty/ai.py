"""AI features, written with the standard library only.

1. Customer chatbot - answers from the shop's own data. It finds the best FAQ answer
   or the best matching products with TF-IDF + cosine similarity, reads live stock,
   and can tell a logged-in customer where their order is.
   Questions it cannot answer are logged for the staff (human hand-off).
2. Demand forecast - a time-weighted average of daily sales per product. It feeds the
   reorder suggestions of the supply-chain part, and it is checked against a naive baseline.
"""

import math
import re
from collections import Counter
from datetime import date, timedelta

from .db import now
from .domain import AVAILABLE, history_end, low_stock, on_order, money

# --------------------------------------------------------------------------- text tools

WORD = re.compile(r"[a-zа-яё0-9]+", re.IGNORECASE)
STOP = set("the a an is are do you i me my of to for and or in on at it there what how can does have has "
           "что как в на и а у я мы вы это есть ли по с к для или мне ваш ваши".split())
# Russian words customers use -> the English words used in product names
TRANSLATE = {"крем": "cream", "сыворот": "serum", "помад": "lipstick", "туш": "mascara", "пудр": "powder",
             "тональ": "foundation", "духи": "perfume", "парфюм": "perfume", "масл": "oil", "мицелл": "micellar",
             "скраб": "scrub", "бальзам": "balm", "шампун": "shampoo", "маск": "mask", "набор": "kit",
             "подаро": "gift", "уход": "skincare", "волос": "haircare", "макияж": "makeup", "тело": "body",
             "тела": "body", "кожа": "skincare", "лицо": "face", "лица": "face", "глаз": "eye"}


def tokens(text):
    out = []
    for word in WORD.findall(text.lower()):
        if word in STOP or len(word) < 2:
            continue
        stem = word[:5]
        for ru, en in TRANSLATE.items():
            if word.startswith(ru):
                stem = en[:5]
                break
        out.append(stem)
    return out


def is_russian(text):
    return bool(re.search(r"[а-яё]", text.lower()))


class Index:
    """A tiny TF-IDF search index over short documents."""

    def __init__(self, docs):
        self.docs = [Counter(tokens(text)) for text in docs]
        df = Counter(t for d in self.docs for t in d)
        n = len(self.docs)
        self.idf = {t: math.log((1 + n) / (1 + c)) + 1 for t, c in df.items()}
        self.vectors = [self._vec(d) for d in self.docs]

    def _vec(self, counts):
        vec = {t: c * self.idf.get(t, 0) for t, c in counts.items() if t in self.idf}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {t: v / norm for t, v in vec.items()}

    def search(self, text, top=3):
        q = self._vec(Counter(tokens(text)))
        scored = [(sum(w * v.get(t, 0) for t, w in q.items()), i) for i, v in enumerate(self.vectors)]
        return sorted((s for s in scored if s[0] > 0), reverse=True)[:top]


# --------------------------------------------------------------------------- chatbot

FAQ = [
    ("delivery shipping how long days courier city доставка сроки курьер когда привезут",
     "We deliver all over Kazakhstan. Almaty: 1-2 days, other cities: 3-7 days. Delivery costs 1 500 KZT and is free for orders from 15 000 KZT.",
     "Доставляем по всему Казахстану: Алматы 1-2 дня, другие города 3-7 дней. Доставка 1 500 KZT, бесплатно от 15 000 KZT."),
    ("payment pay card kaspi cash cod оплата картой каспи наличными наложенный платеж",
     "You can pay by card, Kaspi Pay or cash on delivery. On this site the payment is in test mode: use card 4242 4242 4242 4242.",
     "Оплата картой, Kaspi Pay или наличными при получении. На этом сайте оплата тестовая: карта 4242 4242 4242 4242."),
    ("return refund exchange money back возврат обмен вернуть деньги",
     "You can return unopened products within 14 days. Write to us with your order number and we will arrange the refund.",
     "Нераспечатанный товар можно вернуть в течение 14 дней. Напишите номер заказа, и мы оформим возврат."),
    ("promo discount coupon sale loyalty vip скидка промокод акция бонус",
     "Our promo is automatic: customers in the VIP group (3+ delivered orders or 40 000+ KZT spent) get 10% off at checkout. You do not need a code.",
     "Скидка применяется автоматически: клиенты VIP (3+ доставленных заказа или от 40 000 KZT) получают 10% при оформлении. Промокод не нужен."),
    ("hours open working time schedule address shop store location график работы часы адрес магазин",
     "We are an online shop in Almaty. Support works every day from 09:00 to 21:00 (Almaty time).",
     "Мы интернет-магазин в Алматы. Поддержка работает ежедневно с 09:00 до 21:00 (время Алматы)."),
    ("original authentic genuine quality fake certificate оригинал подлинность сертификат качество подделка",
     "All products come from our registered suppliers in Korea, Europe, Turkey and Kazakhstan, so you receive original goods.",
     "Все товары от наших официальных поставщиков из Кореи, Европы, Турции и Казахстана, поэтому вы получаете оригинал."),
    ("track order status where parcel tracking отследить статус заказа где посылка",
     "Open 'My orders' to see every step of your order: confirmed, paid, packed, shipped, delivered. Or ask me 'where is order 123'.",
     "Откройте 'My orders', там видны все шаги заказа: подтвержден, оплачен, собран, отправлен, доставлен. Или спросите: 'где заказ 123'."),
    ("cancel change my order отмена отменить заказ изменить",
     "You can cancel an order yourself before it is paid (open the order and press Cancel). After that, please contact support.",
     "Заказ можно отменить самому до оплаты (откройте заказ и нажмите Cancel). После оплаты свяжитесь с поддержкой."),
    ("hello hi hey thanks thank you привет здравствуйте спасибо добрый день",
     "Hello! I am the NurBeauty assistant. Ask me about products, stock, delivery, payment or your order.",
     "Здравствуйте! Я помощник NurBeauty. Спросите про товары, наличие, доставку, оплату или ваш заказ."),
]

FAQ_INDEX = Index([f[0] for f in FAQ])
ORDER_RE = re.compile(r"(?:order|заказ\w*)\D{0,12}#?(\d{1,9})|#(\d{1,9})", re.IGNORECASE)
RECOMMEND = ("recommend", "suggest", "best", "popular", "bestsell", "посоветуй", "порекоменд", "лучш", "популярн", "что купить")
PRODUCT_WORDS = ("stock", "available", "price", "cost", "have", "buy", "наличи", "цена", "сколько стоит", "есть", "купить")


def _reply(text_en, text_ru, russian):
    return text_ru if russian else text_en


def _product_line(row, russian):
    left = row["available"]
    if left <= 0:
        state = "нет в наличии" if russian else "out of stock"
    elif left <= 5:
        state = f"осталось {left}" if russian else f"only {left} left"
    else:
        state = f"в наличии: {left}" if russian else f"{left} in stock"
    return f"{row['product_name']} - {money(row['price_kzt'])} ({state})"


def _status_answer(db, order_id, user, russian):
    if not user or user["role"] != "customer":
        return _reply("Please log in so I can check your order.", "Войдите в аккаунт, чтобы я мог проверить заказ.", russian)
    row = db.execute("SELECT status, delivery_city FROM orders WHERE order_id = ? AND customer_id = ?",
                     (order_id, user["customer_id"])).fetchone()
    if not row:
        return _reply(f"I cannot find order {order_id} in your account.", f"Заказ {order_id} в вашем аккаунте не найден.", russian)
    ru = {"Confirmed": "подтвержден", "Paid": "оплачен", "Packed": "собран", "Shipped": "отправлен",
          "Delivered": "доставлен", "Cancelled": "отменен", "Returned": "возвращен"}
    return _reply(f"Order {order_id} is {row['status'].lower()} (delivery to {row['delivery_city']}).",
                  f"Заказ {order_id}: {ru.get(row['status'], row['status'])} (доставка: {row['delivery_city']}).", russian)


def answer(db, question, user=None):
    """Return (text, intent, confidence). Also stores the exchange in chat_log."""
    question = question.strip()[:300]
    if not question:
        raise ValueError("Type a question first.")
    russian = is_russian(question)
    lowered = question.lower()
    text, intent, confidence, handoff = None, "fallback", 0.0, 0

    match = ORDER_RE.search(question)
    if match and any(w in lowered for w in ("order", "заказ", "#", "where", "status", "где", "статус")):
        order_id = int(match.group(1) or match.group(2))
        text, intent, confidence = _status_answer(db, order_id, user, russian), "order_status", 1.0
    else:
        products = db.execute(f"SELECT p.*, {AVAILABLE} AS available FROM products p").fetchall()
        index = Index([f"{p['product_name']} {p['category']} {p['product_name']}" for p in products])
        hits = index.search(question)
        faq_hits = FAQ_INDEX.search(question, top=1)
        product_score = hits[0][0] if hits else 0.0
        faq_score = faq_hits[0][0] if faq_hits else 0.0
        wants_reco = any(w in lowered for w in RECOMMEND)
        wants_product = any(w in lowered for w in PRODUCT_WORDS)

        if wants_reco:
            category = products[hits[0][1]]["category"] if hits else None
            rows = db.execute(f"""SELECT p.*, {AVAILABLE} AS available, SUM(i.quantity) AS sold FROM order_items i
                JOIN orders o USING (order_id) JOIN products p USING (product_id)
                WHERE o.status NOT IN ('Cancelled', 'Returned') AND {AVAILABLE} > 0
                  AND (? IS NULL OR p.category = ?) GROUP BY p.product_id ORDER BY sold DESC LIMIT 3""",
                                (category, category)).fetchall()
            head = _reply("Our best sellers" + (f" in {category}" if category else "") + ":",
                          "Наши бестселлеры" + (f" ({category})" if category else "") + ":", russian)
            text = head + "\n" + "\n".join("- " + _product_line(r, russian) for r in rows)
            intent, confidence = "recommendation", 0.9
        elif product_score >= 0.30 and (product_score >= faq_score or wants_product):
            text = _reply("I found these products:", "Нашел такие товары:", russian) + "\n" + "\n".join(
                "- " + _product_line(products[i], russian) for _, i in hits)
            intent, confidence = "product", product_score
        elif faq_score >= 0.15:
            en, ru = FAQ[faq_hits[0][1]][1:]
            text, intent, confidence = _reply(en, ru, russian), "faq", faq_score
        elif product_score > 0:
            text = _reply("Maybe you mean:", "Возможно, вы имеете в виду:", russian) + "\n" + "\n".join(
                "- " + _product_line(products[i], russian) for _, i in hits)
            intent, confidence = "product", product_score
        else:
            text = _reply("I am not sure about this. I passed your question to our team and they will answer you soon.",
                          "Я не уверен в ответе. Я передал ваш вопрос команде, и вам скоро ответят.", russian)
            handoff = 1
    db.execute("INSERT INTO chat_log (user_id, question, answer, intent, confidence, handoff, created_at)"
               " VALUES (?,?,?,?,?,?,?)", (user["user_id"] if user else None, question, text, intent,
                                           round(confidence, 3), handoff, now()))
    return text, intent, confidence


# --------------------------------------------------------------------------- demand forecast

WINDOW_DAYS = 90
HALF_LIFE = 21.0
HORIZON_DAYS = 14


def _daily_units(db, end, days):
    start = end - timedelta(days=days - 1)
    rows = db.execute("""SELECT i.product_id, substr(o.created_at, 1, 10) AS day, SUM(i.quantity) AS qty
                         FROM order_items i JOIN orders o USING (order_id)
                         WHERE o.status != 'Cancelled' AND substr(o.created_at, 1, 10) BETWEEN ? AND ?
                         GROUP BY i.product_id, day""", (start.isoformat(), end.isoformat())).fetchall()
    series = {}
    for r in rows:
        series.setdefault(r["product_id"], {})[date.fromisoformat(r["day"])] = r["qty"]
    return series


def demand_rates(db, end):
    """Units per day for every product: a weighted average where recent days count more."""
    series = _daily_units(db, end, WINDOW_DAYS)
    weights = [0.5 ** (age / HALF_LIFE) for age in range(WINDOW_DAYS)]
    total = sum(weights)
    rates = {}
    for pid in [r[0] for r in db.execute("SELECT product_id FROM products")]:
        days = series.get(pid, {})
        rates[pid] = sum(w * days.get(end - timedelta(days=age), 0) for age, w in enumerate(weights)) / total
    return rates


def backtest(db):
    """Hide the last 14 days, forecast them, compare with what really happened.

    Baseline: 'the next 14 days will sell like the previous 14 days'.
    """
    end = history_end(db)
    cutoff = end - timedelta(days=HORIZON_DAYS)
    rates = demand_rates(db, cutoff)
    actual = _daily_units(db, end, HORIZON_DAYS)
    previous = _daily_units(db, cutoff, HORIZON_DAYS)
    err_model = err_naive = total_actual = 0.0
    for pid, rate in rates.items():
        real = sum(actual.get(pid, {}).values())
        naive = sum(previous.get(pid, {}).values())
        err_model += abs(rate * HORIZON_DAYS - real)
        err_naive += abs(naive - real)
        total_actual += real
    n = len(rates) or 1
    return {"mae_model": err_model / n, "mae_naive": err_naive / n, "units": total_actual,
            "cutoff": cutoff.isoformat(), "end": end.isoformat()}


def forecast_table(db):
    """One row per product: forecast, days of cover and a suggested purchase quantity."""
    end = history_end(db)
    rates = demand_rates(db, end)
    pending = on_order(db)
    rows = db.execute(f"""SELECT p.*, {AVAILABLE} AS available, s.supplier_name, s.lead_time_days
                          FROM products p JOIN suppliers s USING (supplier_id)""").fetchall()
    out = []
    for p in rows:
        rate = rates[p["product_id"]]
        incoming = pending.get(p["product_id"], 0)
        horizon = p["lead_time_days"] + HORIZON_DAYS
        # order enough for the forecast demand during delivery + 14 days, and at least refill to 2x the reorder level
        need = max(rate * horizon + p["reorder_level"] * 0.5, p["reorder_level"] * 2) - p["available"] - incoming
        cover = (p["available"] + incoming) / rate if rate > 0.01 else None
        urgent = p["available"] <= p["reorder_level"] or (cover is not None and cover < p["lead_time_days"] + 7)
        qty = 0
        if urgent and need > 0:
            qty = max(10, int(math.ceil(need / 5.0) * 5))
        out.append({"product": p, "rate": rate, "next14": rate * HORIZON_DAYS, "cover": cover,
                    "incoming": incoming, "suggest": qty, "urgent": urgent})
    return sorted(out, key=lambda r: (not r["urgent"], r["cover"] if r["cover"] is not None else 9999))


def reorder_suggestions(db):
    return [r for r in forecast_table(db) if r["suggest"] > 0]
