"""HTTP server: routing, sessions, role checks and CSRF protection (standard library only)."""

import re
from contextlib import closing
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlencode, urlsplit

from . import auth
from .db import ROOT, connect
from .ui import layout

ROUTES = []
STATIC = ROOT / "static"
COOKIE = "nb_session"


class Ctx:
    """Everything a page needs: database, user, query string, form fields."""

    def __init__(self, db, user, csrf, query, form, token):
        self.db, self.user, self.csrf, self.query, self.form, self.token = db, user, csrf, query, form, token

    def q(self, name, default=""):
        return self.query.get(name, [default])[0]

    def f(self, name, default=""):
        return self.form.get(name, [default])[0]

    def page(self, title, body, section="", error="", status=200):
        from .domain import cart_lines  # cart badge in the menu
        count = 0
        if self.user and self.user["role"] == "customer":
            count = sum(l["quantity"] for l in cart_lines(self.db, self.user["user_id"]))
        html = layout(title, body, self.user, self.csrf, section, flash=self.q("msg"), error=error, cart_count=count)
        return Response(html, status)


class Response:
    def __init__(self, body="", status=200, ctype="text/html; charset=utf-8", headers=None):
        self.body, self.status, self.ctype, self.headers = body, status, ctype, headers or []


def redirect(url, msg="", cookie=None):
    if msg:
        url += ("&" if "?" in url else "?") + urlencode({"msg": msg})
    headers = [("Location", url)]
    if cookie:
        headers.append(("Set-Cookie", cookie))
    return Response("", 303, headers=headers)


def route(method, pattern, role=None):
    """Register a page. role: None (public), 'any' (logged in), 'customer', 'staff' or 'manager'."""
    def wrap(fn):
        ROUTES.append((method, re.compile("^" + pattern + "$"), role, fn))
        return fn
    return wrap


def home_for(user):
    if not user:
        return "/shop"
    return {"customer": "/shop", "staff": "/staff/orders", "manager": "/manager"}[user["role"]]


class Handler(BaseHTTPRequestHandler):
    server_version = "NurBeauty/1.0"

    def log_message(self, fmt, *args):  # quieter console during a live demo
        pass

    def send(self, response):
        data = response.body.encode("utf-8") if isinstance(response.body, str) else response.body
        self.send_response(response.status)
        self.send_header("Content-Type", response.ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        for key, value in response.headers:
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def token(self):
        jar = cookies.SimpleCookie(self.headers.get("Cookie", ""))
        return jar[COOKIE].value if COOKIE in jar else ""

    def dispatch(self, method):
        parts = urlsplit(self.path)
        query = parse_qs(parts.query)
        if method == "GET" and parts.path.startswith("/static/"):
            return self.static(parts.path[len("/static/"):])
        form = {}
        if method == "POST":
            try:
                size = int(self.headers.get("Content-Length") or 0)
                if not 0 < size <= 32768:
                    raise ValueError
                form = parse_qs(self.rfile.read(size).decode("utf-8"), keep_blank_values=True, max_num_fields=100)
            except (ValueError, UnicodeError):
                return self.send(Response("Invalid form", 400))
        with closing(connect(self.server.db_path)) as db:
            user, csrf = auth.session_user(db, self.token())
            ctx = Ctx(db, user, csrf or "", query, form, self.token())
            for verb, pattern, role, fn in ROUTES:
                match = pattern.match(parts.path)
                if verb != method or not match:
                    continue
                if role not in (None,) and not user:
                    return self.send(redirect("/login?" + urlencode({"next": parts.path}), "Please log in first."))
                if role and not auth.can(user["role"] if user else None, role):
                    return self.send(ctx.page("No access", "<h1>No access</h1><p>Your role cannot open this page.</p>"
                                              f'<p><a href="{home_for(user)}">Go to my start page</a></p>', status=403))
                if method == "POST" and user and parts.path not in ("/login", "/register") and form.get("csrf", [""])[0] != csrf:
                    return self.send(Response("Invalid or missing security token. Go back and reload the page.", 403))
                try:
                    return self.send(fn(ctx, *match.groups()))
                except ValueError as exc:
                    return self.send(ctx.page("Error", f'<h1>Something went wrong</h1><p><a href="javascript:history.back()">Go back</a></p>',
                                              error=str(exc), status=400))
            self.send(ctx.page("Not found", "<h1>Page not found</h1>", status=404))

    def static(self, name):
        path = (STATIC / name).resolve()
        if STATIC.resolve() not in path.parents or not path.is_file():
            return self.send(Response("Not found", 404))
        kind = {"css": "text/css", "js": "text/javascript", "ttf": "font/ttf", "woff2": "font/woff2", "txt": "text/plain"}.get(path.suffix[1:], "application/octet-stream")
        self.send(Response(path.read_bytes(), 200, kind + ("; charset=utf-8" if kind.startswith("text") else "")))

    def do_GET(self):
        self.dispatch("GET")

    def do_POST(self):
        self.dispatch("POST")


def make_server(db_path, host="127.0.0.1", port=8000):
    from . import pages  # noqa: F401  (registers the routes)
    server = ThreadingHTTPServer((host, port), Handler)
    server.db_path = Path(db_path)
    return server


def session_cookie(token, clear=False):
    if clear:
        return f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax"
    return f"{COOKIE}={quote(token)}; Path=/; HttpOnly; SameSite=Lax; Max-Age=86400"
