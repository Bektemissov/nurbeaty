"""Passwords, sessions and the three roles (customer, staff, manager)."""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from .db import ALMATY, now

ITERATIONS = 100_000
SESSION_HOURS = 24
ROLES = ("customer", "staff", "manager")


def hash_password(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS)
    return f"pbkdf2${ITERATIONS}${salt}${digest.hex()}"


def verify_password(password, stored):
    try:
        _, iterations, salt, digest = stored.split("$")
        check = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations))
    except ValueError:
        return False
    return hmac.compare_digest(check.hex(), digest)


def login(db, username, password):
    """Return a new session token for valid credentials, otherwise None."""
    user = db.execute("SELECT * FROM users WHERE username = ?", (username.strip().lower(),)).fetchone()
    if not user or not verify_password(password, user["password_hash"]):
        return None
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(16)
    db.execute("INSERT INTO sessions VALUES (?,?,?,?)", (token, user["user_id"], csrf, now()))
    return token


def logout(db, token):
    db.execute("DELETE FROM sessions WHERE token = ?", (token,))


def session_user(db, token):
    """Return (user_row, csrf) for a valid session token, otherwise (None, None)."""
    if not token:
        return None, None
    row = db.execute("""SELECT u.*, s.csrf, s.created_at AS started FROM sessions s
                        JOIN users u USING (user_id) WHERE s.token = ?""", (token,)).fetchone()
    if not row:
        return None, None
    started = datetime.strptime(row["started"], "%Y-%m-%d %H:%M").replace(tzinfo=ALMATY)
    if datetime.now(ALMATY) - started > timedelta(hours=SESSION_HOURS):
        logout(db, token)
        return None, None
    return row, row["csrf"]


def can(role, needed):
    """Role check: manager > staff > customer; 'staff' pages are open to managers too."""
    if needed in (None, "any"):
        return True
    if needed == "customer":
        return role == "customer"
    if needed == "staff":
        return role in ("staff", "manager")
    return role == needed


def register_customer(db, username, password, full_name, city, phone):
    """Create a customer record and a login for it. Raises ValueError on bad input."""
    from .db import tx, today

    username = username.strip().lower()
    if not (3 <= len(username) <= 30) or not username.replace("_", "").replace(".", "").isalnum():
        raise ValueError("Username: 3-30 letters, digits, dots or underscores.")
    if len(password) < 6:
        raise ValueError("Password must have at least 6 characters.")
    full_name, city = full_name.strip(), city.strip()
    if not 2 <= len(full_name) <= 80 or not 2 <= len(city) <= 60:
        raise ValueError("Enter your full name and city.")
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) < 10:
        raise ValueError("Enter a phone number with at least 10 digits.")
    masked = f"+{digits[0]} {digits[1:4]} ***-**-{digits[-2:]}"
    with tx(db):
        if db.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
            raise ValueError("This username is already taken.")
        customer_id = db.execute("SELECT COALESCE(MAX(customer_id), 0) + 1 FROM customers").fetchone()[0]
        db.execute("INSERT INTO customers (customer_id, full_name, phone_masked, city, preferred_channel,"
                   " registration_date, segment) VALUES (?,?,?,?, 'Website', ?, 'New')",
                   (customer_id, full_name, masked, city, today()))
        db.execute("INSERT INTO users (username, password_hash, role, customer_id, display_name, created_at)"
                   " VALUES (?,?, 'customer', ?,?,?)",
                   (username, hash_password(password), customer_id, full_name, now()))
