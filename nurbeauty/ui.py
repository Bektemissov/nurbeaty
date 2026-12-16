"""Small HTML helpers shared by all pages (everything is escaped by default).

Two layouts share one stylesheet:
  * storefront  - guests and customers: light top bar, cart, product illustrations
  * back office - staff and manager: dark side menu, tables, dashboard
"""

from html import escape

STORE_NAV = {
    "guest": (("/shop", "Shop"), ("/chat", "Assistant")),
    "customer": (("/shop", "Shop"), ("/my/orders", "My orders"), ("/chat", "Assistant")),
}
OFFICE_NAV = {
    "staff": (("/staff/orders", "Orders"), ("/staff/stock", "Stock"), ("/staff/purchase", "Purchasing"),
              ("/staff/customers", "Customers"), ("/staff/questions", "Questions")),
    "manager": (("/manager", "Dashboard"), ("/staff/orders", "Orders"), ("/staff/stock", "Stock"),
                ("/staff/purchase", "Purchasing"), ("/staff/customers", "Customers"),
                ("/manager/promos", "Promos"), ("/manager/forecast", "Forecast")),
}

# every product category has its own pigment: (soft background, packaging colour)
PIGMENT = {
    "Skincare": ("#fce3ec", "#e5679a"),
    "Makeup": ("#ebddf8", "#8e4bd6"),
    "Haircare": ("#d9f1ea", "#2fa88a"),
    "Body": ("#fbf0c4", "#e0ae2e"),
    "Fragrance": ("#dce5fa", "#4e6fe0"),
    "Gift sets": ("#e8e1f0", "#26122f"),
}
INK = "#26122f"


def e(value):
    return escape(str(value if value is not None else ""), quote=True)


def pigment(category):
    return PIGMENT.get(category, ("#ece8f2", "#6b5d7a"))


def shape_for(name):
    n = name.lower()
    for words, shape in (
        (("gift", "kit"), "box"), (("perfume",), "perfume"), (("palette",), "palette"),
        (("lipstick", "pencil"), "stick"), (("mascara",), "mascara"), (("sheet mask",), "pouch"),
        (("serum", "oil", "acid"), "dropper"), (("foundation", "shampoo", "toner", "micellar", "spray"), "bottle"),
        (("lotion", "cleanser", "sunscreen", "balm", "foam"), "tube"),
    ):
        if any(w in n for w in words):
            return shape
    return "jar"


def packshot(name, category, css=""):
    """A flat packaging illustration drawn in the category pigment (no photos needed)."""
    _, c = pigment(category)
    hi = '<rect x="{x}" y="{y}" width="5" height="{h}" rx="2" fill="#fff" opacity=".35"/>'
    label = '<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="3" fill="#fff" opacity=".88"/>'
    shape = shape_for(name)
    ribbon = "#e5679a"
    parts = {
        "jar": f'<rect x="30" y="52" width="60" height="44" rx="9" fill="{c}"/><rect x="28" y="38" width="64" height="17" rx="5" fill="{INK}"/>'
               + label.format(x=40, y=64, w=40, h=18) + hi.format(x=35, y=58, h=32),
        "dropper": f'<rect x="40" y="56" width="40" height="46" rx="11" fill="{c}"/><rect x="52" y="44" width="16" height="14" fill="{INK}"/>'
                   f'<rect x="54" y="20" width="12" height="28" rx="6" fill="{INK}"/>' + label.format(x=46, y=70, w=28, h=20) + hi.format(x=45, y=62, h=34),
        "tube": f'<path d="M40 30h40l-4 62H44z" fill="{c}"/><rect x="38" y="22" width="44" height="9" rx="2" fill="{INK}" opacity=".85"/>'
                f'<rect x="43" y="92" width="34" height="15" rx="4" fill="{INK}"/>' + label.format(x=46, y=52, w=28, h=18) + hi.format(x=45, y=36, h=46),
        "bottle": f'<rect x="38" y="50" width="44" height="54" rx="10" fill="{c}"/><rect x="54" y="40" width="12" height="12" fill="{INK}"/>'
                  f'<rect x="48" y="28" width="28" height="9" rx="3" fill="{INK}"/><rect x="58" y="34" width="5" height="8" fill="{INK}"/>'
                  + label.format(x=45, y=68, w=30, h=22) + hi.format(x=43, y=56, h=40),
        "stick": f'<rect x="46" y="68" width="28" height="36" rx="4" fill="{INK}"/><rect x="46" y="60" width="28" height="10" fill="#cfc4da"/>'
                 f'<path d="M50 62V40l12-12 8 8v26z" fill="{c}"/><rect x="52" y="44" width="4" height="16" rx="2" fill="#fff" opacity=".35"/>',
        "mascara": f'<rect x="52" y="30" width="16" height="74" rx="7" fill="{INK}"/><rect x="52" y="74" width="16" height="18" fill="{c}"/>'
                   f'<rect x="49" y="20" width="22" height="16" rx="5" fill="{c}"/>',
        "palette": f'<rect x="20" y="34" width="80" height="56" rx="9" fill="{INK}"/>' + "".join(
            f'<circle cx="{40 + i % 3 * 20}" cy="{53 + i // 3 * 20}" r="8" fill="{col}"/>'
            for i, col in enumerate((c, "#f2c6d8", "#b88be0", "#6b2fd9", "#e5679a", "#cfc4da"))),
        "perfume": f'<rect x="32" y="54" width="56" height="50" rx="11" fill="{c}" opacity=".95"/><rect x="53" y="46" width="14" height="10" fill="{INK}"/>'
                   f'<rect x="48" y="26" width="24" height="22" rx="4" fill="{INK}"/>' + label.format(x=43, y=70, w=34, h=18) + hi.format(x=37, y=60, h=38),
        "pouch": f'<rect x="30" y="28" width="60" height="72" rx="6" fill="{c}"/><rect x="30" y="28" width="60" height="9" rx="3" fill="{INK}" opacity=".25"/>'
                 '<ellipse cx="60" cy="68" rx="15" ry="19" fill="none" stroke="#fff" stroke-width="3" opacity=".9"/>'
                 '<ellipse cx="54" cy="64" rx="3" ry="2" fill="#fff"/><ellipse cx="66" cy="64" rx="3" ry="2" fill="#fff"/>',
        "box": f'<rect x="26" y="52" width="68" height="50" rx="4" fill="{INK}"/><rect x="22" y="42" width="76" height="16" rx="3" fill="#43264b"/>'
               f'<rect x="54" y="42" width="12" height="60" fill="{ribbon}"/><path d="M60 42c-8-14-24-10-18-2s14 4 18 2zM60 42c8-14 24-10 18-2s-14 4-18 2z" fill="none" stroke="{ribbon}" stroke-width="4" stroke-linejoin="round"/>',
    }
    return (f'<svg class="pack {css}" viewBox="0 0 120 120" role="img" aria-label="{e(name)}" xmlns="http://www.w3.org/2000/svg">'
            f'{parts[shape]}</svg>')


def layout(title, body, user=None, csrf="", section="", flash="", error="", cart_count=0):
    role = user["role"] if user else "guest"
    notes = ""
    if flash:
        notes += f'<p class="message ok" role="status">{e(flash)}</p>'
    if error:
        notes += f'<p class="message error" role="alert">{e(error)}</p>'
    logout = (f'<form method="post" action="/logout" class="logout">{csrf_field(csrf)}'
              f'<button class="plain">Log out</button></form>') if user else ""
    if role in OFFICE_NAV:
        links = "".join(f'<a href="{u}"' + (' aria-current="page"' if u == section else "") + f">{label}</a>"
                        for u, label in OFFICE_NAV[role])
        inner = (f'<div class="shell"><aside class="side"><a class="logo" href="/">nur<b>beauty</b></a>'
                 f'<span class="area">Back office</span><nav>{links}</nav>'
                 f'<div class="me"><span>{e(user["display_name"])}</span><small>{e(role)}</small>{logout}</div></aside>'
                 f'<main>{notes}{body}</main></div>')
    else:
        links = "".join(f'<a href="{u}"' + (' aria-current="page"' if u == section else "") + f">{label}</a>"
                        for u, label in STORE_NAV[role])
        if user:
            bag = ('<a class="bag" href="/cart" aria-label="Cart"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" '
                   'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
                   '<path d="M5 8h14l-1 12H6z"/><path d="M9 8V6a3 3 0 0 1 6 0v2"/></svg>'
                   + (f'<span class="count">{cart_count}</span>' if cart_count else "") + "</a>")
            tools = f'{bag}<span class="who">{e(user["display_name"])}</span>{logout}'
        else:
            tools = '<a class="plain-link" href="/login">Log in</a><a class="button small" href="/register">Create account</a>'
        inner = (f'<header class="store"><div class="topbar"><a class="logo" href="/">nur<b>beauty</b></a>'
                 f'<nav>{links}</nav><div class="tools">{tools}</div></div></header>'
                 f'<main>{notes}{body}</main>'
                 '<footer>NurBeauty is a demo shop. All data is made up and payments run in test mode.</footer>')
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} | NurBeauty</title><link rel="stylesheet" href="/static/style.css"></head>
<body class="{'office' if role in OFFICE_NAV else 'store'}">{inner}</body></html>"""


def csrf_field(csrf):
    return f'<input type="hidden" name="csrf" value="{e(csrf)}">'


def table(headers, rows, empty="Nothing to show."):
    if not rows:
        return f'<p class="muted">{e(empty)}</p>'
    head = "".join(f"<th>{h}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def badge(text, kind=""):
    return f'<span class="badge {kind or e(str(text).lower().replace(" ", "-"))}">{e(text)}</span>'


def bars(rows, formatter=str, tones=("pink", "violet", "mint", "blue", "butter")):
    """Horizontal bar list from rows that have `label` and `value`."""
    if not rows:
        return '<p class="muted">No data yet.</p>'
    top = max(r["value"] for r in rows) or 1
    items = "".join(
        f'<li><span>{e(r["label"])}</span><div class="bar"><i class="{tones[i % len(tones)]}" style="width:{100 * r["value"] / top:.0f}%"></i></div>'
        f'<b>{e(formatter(r["value"]))}</b></li>' for i, r in enumerate(rows))
    return f'<ul class="bars">{items}</ul>'


def stock_badge(available, reorder_level):
    if available <= 0:
        return badge("Out of stock", "out")
    if available <= reorder_level:
        return badge("Low", "low")
    return badge("OK", "ok")
