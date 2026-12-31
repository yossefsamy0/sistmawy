"""SISTMAWY core: SQLite database + business logic. No UI imports."""
import hashlib
import os
import secrets
import shutil
import sqlite3
from datetime import date, timedelta

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "data", "sistmawy.db")
PAYMENT_METHODS = ["كاش", "كارت", "محفظة", "تحويل"]


def connect(db_path=DB_PATH):
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
 id INTEGER PRIMARY KEY, username TEXT UNIQUE, password_hash TEXT, role TEXT,
 failed_attempts INTEGER DEFAULT 0, locked_until TEXT);
CREATE TABLE IF NOT EXISTS products(
 id INTEGER PRIMARY KEY, name TEXT, category TEXT, size TEXT, color TEXT,
 barcode TEXT UNIQUE, cost REAL, price REAL, qty INTEGER, min_qty INTEGER DEFAULT 5);
CREATE TABLE IF NOT EXISTS customers(
 id INTEGER PRIMARY KEY, name TEXT, phone TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS suppliers(
 id INTEGER PRIMARY KEY, name TEXT, phone TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS sales(
 id INTEGER PRIMARY KEY, day TEXT, customer_id INTEGER, payment TEXT,
 total REAL, profit REAL, cashier TEXT);
CREATE TABLE IF NOT EXISTS sale_items(
 id INTEGER PRIMARY KEY, sale_id INTEGER REFERENCES sales(id),
 product_id INTEGER, name TEXT, qty INTEGER, price REAL, cost REAL);
CREATE TABLE IF NOT EXISTS purchases(
 id INTEGER PRIMARY KEY, day TEXT, supplier_id INTEGER, total REAL);
CREATE TABLE IF NOT EXISTS purchase_items(
 id INTEGER PRIMARY KEY, purchase_id INTEGER REFERENCES purchases(id),
 product_id INTEGER, name TEXT, qty INTEGER, cost REAL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS audit_log(
 id INTEGER PRIMARY KEY, ts TEXT DEFAULT CURRENT_TIMESTAMP, username TEXT, action TEXT, details TEXT);
"""


def hash_pw(pw, salt=None):
    """PBKDF2-HMAC-SHA256 with a per-password random salt."""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 200_000).hex()
    return f"pbkdf2${salt}${digest}"


def verify_pw(pw, stored):
    try:
        _, salt, _ = stored.split("$", 2)
    except (ValueError, AttributeError):
        return False
    return secrets.compare_digest(hash_pw(pw, salt), stored)


def audit(conn, username, action, details=""):
    conn.execute("INSERT INTO audit_log(username,action,details) VALUES(?,?,?)",
                 (username, action, details))
    conn.commit()


def init_db(db_path=DB_PATH, seed=True):
    conn = connect(db_path)
    conn.executescript(SCHEMA)
    if conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"] == 0:
        conn.execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",
                     ("admin", hash_pw("admin123"), "مدير"))
        conn.execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",
                     ("cashier", hash_pw("1234"), "كاشير"))
    if seed and conn.execute("SELECT COUNT(*) c FROM products").fetchone()["c"] == 0:
        _seed(conn)
    conn.commit()
    return conn


def _seed(conn):
    products = [
        ("تيشيرت قطن", "ملابس", "L", "أسود", "1001", 180, 350, 24, 5),
        ("تيشيرت قطن", "ملابس", "M", "أبيض", "1002", 180, 350, 18, 5),
        ("بنطلون جينز", "ملابس", "32", "أزرق", "1003", 320, 650, 12, 4),
        ("هودي شتوي", "ملابس", "XL", "رمادي", "1004", 300, 600, 7, 4),
        ("كوتشي رياضي", "أحذية", "43", "أبيض", "2001", 550, 1100, 9, 3),
        ("كوتشي رياضي", "أحذية", "42", "أسود", "2002", 550, 1100, 3, 3),
        ("فلتر زيت", "قطع غيار", "-", "-", "3001", 90, 180, 30, 8),
        ("تيل فرامل", "قطع غيار", "-", "-", "3002", 240, 450, 6, 4),
        ("بطارية 70 أمبير", "قطع غيار", "-", "-", "3003", 2100, 2900, 2, 2),
        ("مفك صليبة", "ورشة", "-", "أحمر", "4001", 45, 100, 40, 10),
        ("طقم مفاتيح", "ورشة", "-", "-", "4002", 260, 520, 5, 3),
        ("شنطة ظهر", "إكسسوارات", "-", "كحلي", "5001", 220, 450, 11, 4),
    ]
    conn.executemany(
        "INSERT INTO products(name,category,size,color,barcode,cost,price,qty,min_qty)"
        " VALUES(?,?,?,?,?,?,?,?,?)", products)
    conn.executemany("INSERT INTO customers(name,phone,notes) VALUES(?,?,?)",
                     [("عميل نقدي", "", ""), ("أحمد محمود", "01000000001", ""),
                      ("سارة علي", "01000000002", "")])
    conn.executemany("INSERT INTO suppliers(name,phone,notes) VALUES(?,?,?)",
                     [("مورد الملابس الرئيسي", "01000000003", ""),
                      ("مورد قطع الغيار", "01000000004", "")])
    # Demo sales over the last 7 days so dashboard/reports are alive.
    today = date.today()
    demo = [(6, 1, 2, "كاش"), (5, 5, 1, "كارت"), (4, 3, 1, "كاش"),
            (3, 7, 4, "محفظة"), (2, 2, 1, "كاش"), (1, 10, 3, "تحويل"),
            (0, 1, 1, "كاش"), (0, 8, 1, "كارت")]
    for days_ago, pid, qty, pay in demo:
        p = conn.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        day = (today - timedelta(days=days_ago)).isoformat()
        total, profit = p["price"] * qty, (p["price"] - p["cost"]) * qty
        cur = conn.execute(
            "INSERT INTO sales(day,customer_id,payment,total,profit,cashier)"
            " VALUES(?,1,?,?,?,'admin')", (day, pay, total, profit))
        conn.execute(
            "INSERT INTO sale_items(sale_id,product_id,name,qty,price,cost)"
            " VALUES(?,?,?,?,?,?)",
            (cur.lastrowid, pid, p["name"], qty, p["price"], p["cost"]))


MAX_FAILED = 5
LOCK_MINUTES = 10


def login(conn, username, password):
    """Returns user dict, None for bad credentials, or 'locked' when locked out."""
    from datetime import datetime, timedelta
    row = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    if row is None:
        audit(conn, username, "login_failed", "unknown user")
        return None
    if row["locked_until"] and row["locked_until"] > datetime.now().isoformat():
        audit(conn, username, "login_locked")
        return "locked"
    if verify_pw(password, row["password_hash"]):
        conn.execute("UPDATE users SET failed_attempts=0, locked_until=NULL WHERE id=?",
                     (row["id"],))
        conn.commit()
        audit(conn, username, "login_ok")
        return dict(row)
    failed = (row["failed_attempts"] or 0) + 1
    locked_until = None
    if failed >= MAX_FAILED:
        locked_until = (datetime.now() + timedelta(minutes=LOCK_MINUTES)).isoformat()
        failed = 0
    conn.execute("UPDATE users SET failed_attempts=?, locked_until=? WHERE id=?",
                 (failed, locked_until, row["id"]))
    conn.commit()
    audit(conn, username, "login_failed", f"attempt {failed}")
    return "locked" if locked_until else None


def change_password(conn, username, old_password, new_password):
    if len(new_password) < 8:
        raise ValueError("كلمة المرور لازم 8 حروف على الأقل")
    row = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    if row is None or not verify_pw(old_password, row["password_hash"]):
        raise ValueError("كلمة المرور الحالية غلط")
    conn.execute("UPDATE users SET password_hash=? WHERE id=?",
                 (hash_pw(new_password), row["id"]))
    conn.commit()
    audit(conn, username, "password_changed")


# Role permissions: what each role may open/do.
PERMISSIONS = {
    "مدير": {"dashboard", "pos", "products", "inventory", "parties",
             "purchases", "reports", "settings"},
    "كاشير": {"dashboard", "pos", "products", "inventory"},
}


def can(role, area):
    return area in PERMISSIONS.get(role, set())


def list_products(conn, search=""):
    q = f"%{search}%"
    return [dict(r) for r in conn.execute(
        "SELECT * FROM products WHERE name LIKE ? OR barcode LIKE ? OR category LIKE ?"
        " ORDER BY category,name", (q, q, q))]


def add_product(conn, name, category, size, color, barcode, cost, price, qty, min_qty=5):
    cur = conn.execute(
        "INSERT INTO products(name,category,size,color,barcode,cost,price,qty,min_qty)"
        " VALUES(?,?,?,?,?,?,?,?,?)",
        (name, category, size, color, barcode or None, cost, price, qty, min_qty))
    conn.commit()
    return cur.lastrowid


def update_qty(conn, product_id, delta):
    conn.execute("UPDATE products SET qty=MAX(0,qty+?) WHERE id=?", (delta, product_id))
    conn.commit()


def delete_product(conn, product_id):
    conn.execute("DELETE FROM products WHERE id=?", (product_id,))
    conn.commit()


def low_stock(conn):
    return [dict(r) for r in conn.execute(
        "SELECT * FROM products WHERE qty<=min_qty ORDER BY qty")]


def make_sale(conn, items, payment, customer_id=1, cashier="admin"):
    """items: [(product_id, qty)]. Deducts stock. Returns (sale_id, total)."""
    total = profit = 0.0
    lines = []
    for pid, qty in items:
        p = conn.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        if p is None:
            raise ValueError("منتج غير موجود")
        if p["qty"] < qty:
            raise ValueError(f"المخزون لا يكفي: {p['name']} المتاح {p['qty']}")
        total += p["price"] * qty
        profit += (p["price"] - p["cost"]) * qty
        lines.append((p, qty))
    cur = conn.execute(
        "INSERT INTO sales(day,customer_id,payment,total,profit,cashier) VALUES(?,?,?,?,?,?)",
        (date.today().isoformat(), customer_id, payment, total, profit, cashier))
    sale_id = cur.lastrowid
    for p, qty in lines:
        conn.execute(
            "INSERT INTO sale_items(sale_id,product_id,name,qty,price,cost) VALUES(?,?,?,?,?,?)",
            (sale_id, p["id"], p["name"], qty, p["price"], p["cost"]))
        conn.execute("UPDATE products SET qty=qty-? WHERE id=?", (qty, p["id"]))
    conn.commit()
    audit(conn, cashier, "sale", f"#{sale_id} {total:.0f} {payment}")
    return sale_id, total


def make_purchase(conn, items, supplier_id=1):
    """items: [(product_id, qty, cost)]. Adds stock."""
    total = 0.0
    lines = []
    for pid, qty, cost in items:
        p = conn.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        if p is None:
            raise ValueError("منتج غير موجود")
        total += cost * qty
        lines.append((p, qty, cost))
    cur = conn.execute("INSERT INTO purchases(day,supplier_id,total) VALUES(?,?,?)",
                       (date.today().isoformat(), supplier_id, total))
    purchase_id = cur.lastrowid
    for p, qty, cost in lines:
        conn.execute(
            "INSERT INTO purchase_items(purchase_id,product_id,name,qty,cost) VALUES(?,?,?,?,?)",
            (purchase_id, p["id"], p["name"], qty, cost))
        conn.execute("UPDATE products SET qty=qty+?, cost=? WHERE id=?", (qty, cost, p["id"]))
    conn.commit()
    return purchase_id, total


def add_party(conn, table, name, phone="", notes=""):
    cur = conn.execute(f"INSERT INTO {table}(name,phone,notes) VALUES(?,?,?)",
                       (name, phone, notes))
    conn.commit()
    return cur.lastrowid


def list_parties(conn, table):
    return [dict(r) for r in conn.execute(f"SELECT * FROM {table} ORDER BY name")]


def dashboard(conn):
    today = date.today().isoformat()
    row = conn.execute(
        "SELECT COALESCE(SUM(total),0) t, COALESCE(SUM(profit),0) p, COUNT(*) c"
        " FROM sales WHERE day=?", (today,)).fetchone()
    stock = conn.execute(
        "SELECT COALESCE(SUM(qty*cost),0) v, COUNT(*) c FROM products").fetchone()
    week = []
    for i in range(6, -1, -1):
        day = (date.today() - timedelta(days=i)).isoformat()
        v = conn.execute("SELECT COALESCE(SUM(total),0) t FROM sales WHERE day=?",
                         (day,)).fetchone()["t"]
        week.append((day, v))
    recent = [dict(r) for r in conn.execute(
        "SELECT s.*, c.name customer FROM sales s LEFT JOIN customers c"
        " ON c.id=s.customer_id ORDER BY s.id DESC LIMIT 8")]
    return {"today_total": row["t"], "today_profit": row["p"], "today_count": row["c"],
            "stock_value": stock["v"], "product_count": stock["c"],
            "week": week, "recent": recent, "low": low_stock(conn)}


def reports(conn):
    totals = conn.execute(
        "SELECT COALESCE(SUM(total),0) t, COALESCE(SUM(profit),0) p, COUNT(*) c FROM sales"
    ).fetchone()
    by_payment = [dict(r) for r in conn.execute(
        "SELECT payment, SUM(total) t, COUNT(*) c FROM sales GROUP BY payment ORDER BY t DESC")]
    top = [dict(r) for r in conn.execute(
        "SELECT name, SUM(qty) q, SUM(qty*price) t FROM sale_items"
        " GROUP BY name ORDER BY q DESC LIMIT 10")]
    sales = [dict(r) for r in conn.execute(
        "SELECT s.*, c.name customer FROM sales s LEFT JOIN customers c"
        " ON c.id=s.customer_id ORDER BY s.id DESC LIMIT 100")]
    purchases = [dict(r) for r in conn.execute(
        "SELECT p.*, s.name supplier FROM purchases p LEFT JOIN suppliers s"
        " ON s.id=p.supplier_id ORDER BY p.id DESC LIMIT 50")]
    return {"total": totals["t"], "profit": totals["p"], "count": totals["c"],
            "by_payment": by_payment, "top": top, "sales": sales, "purchases": purchases}


def get_setting(conn, key, default=""):
    row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(conn, key, value):
    conn.execute("INSERT INTO settings(key,value) VALUES(?,?)"
                 " ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
    conn.commit()


def backup(db_path=DB_PATH):
    folder = os.path.join(BASE_DIR, "backups")
    os.makedirs(folder, exist_ok=True)
    dest = os.path.join(folder, f"sistmawy-{date.today().isoformat()}.db")
    shutil.copyfile(db_path, dest)
    return dest
