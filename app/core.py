"""SISTMAWY core: SQLite database + business logic. No UI imports."""
import hashlib
import logging
import os
import secrets
import shutil
import sqlite3
import traceback
from datetime import date, datetime, timedelta

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "data", "sistmawy.db")
LOG_PATH = os.path.join(BASE_DIR, "logs", "sistmawy.log")
PAYMENT_METHODS = ["كاش", "كارت", "محفظة", "تحويل"]
ACTIVITIES = ["ملابس", "قطع غيار", "ورشة", "أحذية", "عام"]
CURRENCIES = ["ج.م", "ر.س", "د.إ", "د.ك", "$", "€"]
SCHEMA_VERSION = 3

_logger = None


def get_logger():
    """File logger for errors; never raises if the log folder is unwritable."""
    global _logger
    if _logger is None:
        _logger = logging.getLogger("sistmawy")
        _logger.setLevel(logging.INFO)
        _logger.propagate = False
        try:
            os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
            handler = logging.FileHandler(LOG_PATH, encoding="utf-8")
            handler.setFormatter(logging.Formatter(
                "%(asctime)s %(levelname)s %(message)s"))
            _logger.addHandler(handler)
        except OSError:
            _logger.addHandler(logging.NullHandler())
    return _logger


def log_error(exc, context=""):
    get_logger().error("%s\n%s", context or "خطأ غير متوقع",
                       "".join(traceback.format_exception(
                           type(exc), exc, exc.__traceback__)))


def friendly_error(exc):
    """Arabic, actionable message for an exception. No codes, no tracebacks."""
    if isinstance(exc, ValueError):
        return str(exc)
    if isinstance(exc, sqlite3.IntegrityError):
        msg = str(exc).lower()
        if "barcode" in msg:
            return "الباركود ده مستخدم لمنتج تاني. راجع الباركود وحاول تاني."
        if "username" in msg:
            return "اسم المستخدم ده موجود أصلًا. اختار اسم تاني."
        return "البيانات دي متكررة أو ناقصة. راجعها وحاول تاني."
    if isinstance(exc, sqlite3.OperationalError):
        return ("قاعدة البيانات مشغولة أو مش متاحة دلوقتي. "
                "اقفل أي نسخة تانية من البرنامج وحاول تاني.")
    if isinstance(exc, (OSError, PermissionError)):
        return ("مش قادر أوصل لملف على الجهاز. اتأكد إن فولدر البرنامج "
                "مش للقراءة بس وإن فيه مساحة فاضية.")
    return ("حصل خطأ غير متوقع، والبرنامج لسه شغال. "
            "لو اتكرر، ابعت ملف logs/sistmawy.log للدعم.")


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
 barcode TEXT UNIQUE, cost REAL, price REAL, qty INTEGER, min_qty INTEGER DEFAULT 5,
 archived INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS customers(
 id INTEGER PRIMARY KEY, name TEXT, phone TEXT, notes TEXT,
 archived INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS suppliers(
 id INTEGER PRIMARY KEY, name TEXT, phone TEXT, notes TEXT,
 archived INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS sales(
 id INTEGER PRIMARY KEY, day TEXT, customer_id INTEGER, payment TEXT,
 total REAL, profit REAL, cashier TEXT, paid REAL);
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


def _columns(conn, table):
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}


def _migrate(conn, db_path):
    """Bring an old database to SCHEMA_VERSION without losing data.

    Version is tracked with PRAGMA user_version. A database created before
    migrations existed reports 0. Before changing an existing database we
    copy it to backups/ next to the data folder.
    """
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    has_tables = conn.execute(
        "SELECT COUNT(*) c FROM sqlite_master WHERE type='table'").fetchone()["c"] > 0
    if version >= SCHEMA_VERSION:
        return version
    if has_tables and db_path != ":memory:" and os.path.exists(db_path):
        folder = os.path.join(os.path.dirname(os.path.dirname(
            os.path.abspath(db_path))), "backups")
        os.makedirs(folder, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        shutil.copyfile(db_path, os.path.join(
            folder, f"before-migration-v{version}-to-v{SCHEMA_VERSION}-{stamp}.db"))
    conn.executescript(SCHEMA)
    # v2: archiving instead of hard deletes.
    for table in ("products", "customers", "suppliers"):
        if "archived" not in _columns(conn, table):
            conn.execute(
                f"ALTER TABLE {table} ADD COLUMN archived INTEGER DEFAULT 0")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_products_name ON products(name)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_products_barcode ON products(barcode)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_sales_day ON sales(day)")
    # An existing install already has users: never force the setup wizard
    # on it or lock the owner out of their own data.
    if conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"] > 0:
        conn.execute(
            "INSERT INTO settings(key,value) VALUES('setup_complete','1')"
            " ON CONFLICT(key) DO NOTHING")
    # v3: amount paid on each sale, for receipt change calculation.
    if "paid" not in _columns(conn, "sales"):
        conn.execute("ALTER TABLE sales ADD COLUMN paid REAL")
        conn.execute("UPDATE sales SET paid=total WHERE paid IS NULL")
    conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
    conn.commit()
    return SCHEMA_VERSION


def init_db(db_path=DB_PATH, seed=True):
    """Open (and migrate) the database.

    seed=True is the legacy/demo path: default users + demo data, setup
    marked complete. The desktop app calls init_db(seed=False) so a fresh
    install goes through the first-run wizard instead.
    """
    conn = connect(db_path)
    _migrate(conn, db_path)
    if seed:
        if conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"] == 0:
            conn.execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",
                         ("admin", hash_pw("admin123"), "مدير"))
            conn.execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",
                         ("cashier", hash_pw("1234"), "كاشير"))
        if conn.execute("SELECT COUNT(*) c FROM products").fetchone()["c"] == 0:
            _seed(conn)
        set_setting(conn, "setup_complete", "1")
    conn.commit()
    return conn


def needs_setup(conn):
    return get_setting(conn, "setup_complete", "") != "1"


def complete_setup(conn, shop_name, activity, currency, admin_username,
                   admin_password, demo_data=False):
    """First-run wizard: shop identity + the owner's own admin account."""
    shop_name = (shop_name or "").strip()
    admin_username = (admin_username or "").strip()
    if not shop_name:
        raise ValueError("اكتب اسم المحل")
    if activity not in ACTIVITIES:
        raise ValueError("اختار نوع النشاط")
    if currency not in CURRENCIES:
        raise ValueError("اختار العملة")
    if len(admin_username) < 3:
        raise ValueError("اسم مستخدم المدير لازم 3 حروف على الأقل")
    if len(admin_password or "") < 8:
        raise ValueError("كلمة مرور المدير لازم 8 حروف على الأقل")
    if conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"] > 0:
        raise ValueError("الإعداد الأول اتعمل قبل كده")
    conn.execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",
                 (admin_username, hash_pw(admin_password), "مدير"))
    if demo_data and conn.execute(
            "SELECT COUNT(*) c FROM products").fetchone()["c"] == 0:
        _seed(conn)
    elif conn.execute("SELECT COUNT(*) c FROM customers").fetchone()["c"] == 0:
        conn.execute("INSERT INTO customers(name,phone,notes) VALUES(?,?,?)",
                     ("عميل نقدي", "", ""))
    for key, value in [("shop_name", shop_name), ("activity", activity),
                       ("currency", currency), ("setup_complete", "1")]:
        conn.execute(
            "INSERT INTO settings(key,value) VALUES(?,?)"
            " ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
    conn.commit()
    audit(conn, admin_username, "setup_complete",
          f"{shop_name} / {activity} / demo={bool(demo_data)}")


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
            "INSERT INTO sales(day,customer_id,payment,total,profit,cashier,paid)"
            " VALUES(?,1,?,?,?,'admin',?)", (day, pay, total, profit, total))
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
        "SELECT * FROM products WHERE COALESCE(archived,0)=0 AND"
        " (name LIKE ? OR barcode LIKE ? OR category LIKE ?)"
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
    """Archive, never hard-delete: sales history must keep its product."""
    archive_product(conn, product_id)


def archive_product(conn, product_id):
    conn.execute("UPDATE products SET archived=1 WHERE id=?", (product_id,))
    conn.commit()


def archive_party(conn, table, party_id):
    if table not in ("customers", "suppliers"):
        raise ValueError("جدول غير معروف")
    conn.execute(f"UPDATE {table} SET archived=1 WHERE id=?", (party_id,))
    conn.commit()


def low_stock(conn):
    return [dict(r) for r in conn.execute(
        "SELECT * FROM products WHERE COALESCE(archived,0)=0"
        " AND qty<=min_qty ORDER BY qty")]


def make_sale(conn, items, payment, customer_id=1, cashier="admin", paid=None):
    """items: [(product_id, qty)]. Deducts stock. Returns (sale_id, total)."""
    total = profit = 0.0
    lines = []
    for pid, qty in items:
        p = conn.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        if p is None or p["archived"]:
            raise ValueError("منتج غير موجود أو مؤرشف")
        if p["qty"] < qty:
            raise ValueError(f"المخزون لا يكفي: {p['name']} المتاح {p['qty']}")
        total += p["price"] * qty
        profit += (p["price"] - p["cost"]) * qty
        lines.append((p, qty))
    if paid is None:
        paid = total
    if paid < 0:
        raise ValueError("المبلغ المدفوع لا يمكن أن يكون سالبًا")
    cur = conn.execute(
        "INSERT INTO sales(day,customer_id,payment,total,profit,cashier,paid)"
        " VALUES(?,?,?,?,?,?,?)",
        (date.today().isoformat(), customer_id, payment, total, profit, cashier, paid))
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
    if table not in ("customers", "suppliers"):
        raise ValueError("جدول غير معروف")
    return [dict(r) for r in conn.execute(
        f"SELECT * FROM {table} WHERE COALESCE(archived,0)=0 ORDER BY name")]


def dashboard(conn):
    today = date.today().isoformat()
    row = conn.execute(
        "SELECT COALESCE(SUM(total),0) t, COALESCE(SUM(profit),0) p, COUNT(*) c"
        " FROM sales WHERE day=?", (today,)).fetchone()
    stock = conn.execute(
        "SELECT COALESCE(SUM(qty*cost),0) v, COUNT(*) c FROM products"
        " WHERE COALESCE(archived,0)=0").fetchone()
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


# ---------- Receipts (80mm thermal) ----------
RECEIPT_WIDTH_MM = 80
DEFAULT_THANKS = "شكرًا لزيارتكم، نورتونا"


def receipt_data(conn, sale_id):
    """Everything a receipt needs, from the database + shop settings."""
    sale = conn.execute(
        "SELECT s.*, c.name customer FROM sales s LEFT JOIN customers c"
        " ON c.id=s.customer_id WHERE s.id=?", (sale_id,)).fetchone()
    if sale is None:
        raise ValueError("الفاتورة غير موجودة")
    items = [dict(r) for r in conn.execute(
        "SELECT name, qty, price, qty*price AS line_total FROM sale_items"
        " WHERE sale_id=? ORDER BY id", (sale_id,))]
    total = sale["total"] or 0
    paid = sale["paid"] if sale["paid"] is not None else total
    return {
        "shop_name": get_setting(conn, "shop_name", "محلي") or "محلي",
        "shop_phone": get_setting(conn, "shop_phone", ""),
        "shop_address": get_setting(conn, "shop_address", ""),
        "currency": get_setting(conn, "currency", "ج.م") or "ج.م",
        "thanks": get_setting(conn, "receipt_thanks", DEFAULT_THANKS) or DEFAULT_THANKS,
        "sale_id": sale["id"], "day": sale["day"],
        "cashier": sale["cashier"] or "-", "customer": sale["customer"] or "عميل نقدي",
        "payment": sale["payment"], "items": items,
        "items_total": sum(i["line_total"] for i in items),
        "total": total, "paid": paid, "change": max(0.0, paid - total),
        "remaining": max(0.0, total - paid),
    }


def _fmt(v):
    return f"{v:,.2f}".rstrip("0").rstrip(".")


def receipt_text(data):
    """Plain-text 80mm receipt (also used for tests and fallback printing)."""
    cur = data["currency"]
    lines = [data["shop_name"]]
    if data["shop_address"]:
        lines.append(data["shop_address"])
    if data["shop_phone"]:
        lines.append(f"تليفون: {data['shop_phone']}")
    lines += ["-" * 32,
              f"فاتورة رقم: {data['sale_id']}",
              f"التاريخ: {data['day']}",
              f"الكاشير: {data['cashier']}",
              f"العميل: {data['customer']}",
              "-" * 32]
    for i in data["items"]:
        lines.append(f"{i['name']}")
        lines.append(f"  {i['qty']} × {_fmt(i['price'])} = {_fmt(i['line_total'])} {cur}")
    lines += ["-" * 32,
              f"الإجمالي: {_fmt(data['total'])} {cur}",
              f"طريقة الدفع: {data['payment']}",
              f"المدفوع: {_fmt(data['paid'])} {cur}"]
    if data["change"] > 0:
        lines.append(f"الباقي: {_fmt(data['change'])} {cur}")
    if data["remaining"] > 0:
        lines.append(f"المتبقي: {_fmt(data['remaining'])} {cur}")
    lines += ["-" * 32, data["thanks"], "SISTMAWY"]
    return "\n".join(lines)


def receipt_html(data):
    """RTL HTML sized for an 80mm thermal roll, printed via QTextDocument."""
    import html as _html
    e = _html.escape
    cur = e(data["currency"])
    rows = "".join(
        f"<tr><td>{e(i['name'])}</td><td align='center'>{i['qty']}</td>"
        f"<td align='center'>{_fmt(i['price'])}</td>"
        f"<td align='left'>{_fmt(i['line_total'])}</td></tr>"
        for i in data["items"])
    extra = ""
    if data["change"] > 0:
        extra += f"<div>الباقي: <b>{_fmt(data['change'])} {cur}</b></div>"
    if data["remaining"] > 0:
        extra += f"<div>المتبقي: <b>{_fmt(data['remaining'])} {cur}</b></div>"
    contact = ""
    if data["shop_address"]:
        contact += f"<div>{e(data['shop_address'])}</div>"
    if data["shop_phone"]:
        contact += f"<div>تليفون: {e(data['shop_phone'])}</div>"
    return f"""<html dir="rtl"><head><meta charset="utf-8"><style>
body {{ font-family:'Cairo','Segoe UI'; font-size:11pt; color:#000; }}
.center {{ text-align:center; }} .shop {{ font-size:16pt; font-weight:bold; }}
hr {{ border:none; border-top:1px dashed #000; }}
table {{ width:100%; border-collapse:collapse; }}
td {{ padding:2px 0; }} .total {{ font-size:13pt; font-weight:bold; }}
</style></head><body>
<div class="center shop">{e(data['shop_name'])}</div>
<div class="center">{contact}</div><hr>
<div>فاتورة رقم: <b>{data['sale_id']}</b></div>
<div>التاريخ: {e(str(data['day']))} &nbsp; الكاشير: {e(str(data['cashier']))}</div>
<div>العميل: {e(str(data['customer']))}</div><hr>
<table><tr><td><b>الصنف</b></td><td align='center'><b>كمية</b></td>
<td align='center'><b>سعر</b></td><td align='left'><b>إجمالي</b></td></tr>{rows}</table><hr>
<div class="total">الإجمالي: {_fmt(data['total'])} {cur}</div>
<div>طريقة الدفع: {e(str(data['payment']))}</div>
<div>المدفوع: {_fmt(data['paid'])} {cur}</div>{extra}<hr>
<div class="center">{e(data['thanks'])}</div>
<div class="center" style="font-size:8pt;">SISTMAWY</div>
</body></html>"""
