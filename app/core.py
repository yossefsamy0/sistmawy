"""SISTMAWY core: SQLite database + business logic. No UI imports."""
import hashlib
import logging
import os
import secrets
import shutil
import sqlite3
import traceback
from datetime import date, datetime, timedelta

from . import paths

BASE_DIR = paths.project_root()
DB_PATH = paths.db_path()
LOG_PATH = paths.log_path()
PAYMENT_METHODS = ["كاش", "كارت", "محفظة", "تحويل"]
CREDIT_METHOD = "آجل"  # remaining balance -> customer debt, not cash received
ALL_PAYMENT_METHODS = PAYMENT_METHODS + [CREDIT_METHOD]
ACTIVITIES = ["ملابس", "قطع غيار", "ورشة", "أحذية", "بقالة", "قماش", "عام"]
UNITS = ["قطعة", "كيلو", "جرام", "متر", "لتر", "علبة", "طقم", "كرتونة"]
FRACTIONAL_UNITS = {"كيلو", "جرام", "متر", "لتر"}
CURRENCIES = ["ج.م", "ر.س", "د.إ", "د.ك", "$", "€"]
SCHEMA_VERSION = 9
SALE_ACTIVE = "مكتملة"
SALE_CANCELLED = "ملغاة"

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
            "لو اتكرر، ابعت ملف sistmawy.log من فولدر logs للدعم.")


def connect(db_path=DB_PATH):
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
 id INTEGER PRIMARY KEY, username TEXT UNIQUE, password_hash TEXT, role TEXT,
 failed_attempts INTEGER DEFAULT 0, locked_until TEXT,
 active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS products(
 id INTEGER PRIMARY KEY, name TEXT, category TEXT, size TEXT, color TEXT,
 barcode TEXT UNIQUE, cost REAL, price REAL, qty REAL, min_qty REAL DEFAULT 5,
 archived INTEGER DEFAULT 0, expiry_date TEXT, unit TEXT DEFAULT 'قطعة',
 wholesale_price REAL);
CREATE TABLE IF NOT EXISTS customers(
 id INTEGER PRIMARY KEY, name TEXT, phone TEXT, notes TEXT,
 archived INTEGER DEFAULT 0, credit_limit REAL,
 is_walkin INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS suppliers(
 id INTEGER PRIMARY KEY, name TEXT, phone TEXT, notes TEXT,
 archived INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS sales(
 id INTEGER PRIMARY KEY, day TEXT, customer_id INTEGER, payment TEXT,
 total REAL, profit REAL, cashier TEXT, paid REAL,
 subtotal REAL, discount_type TEXT DEFAULT '', discount_value REAL DEFAULT 0,
 discount_amount REAL DEFAULT 0, tax_rate REAL DEFAULT 0,
 tax_amount REAL DEFAULT 0, status TEXT DEFAULT 'مكتملة',
 cancelled_by TEXT, cancelled_at TEXT, cancel_reason TEXT);
CREATE TABLE IF NOT EXISTS sale_items(
 id INTEGER PRIMARY KEY, sale_id INTEGER REFERENCES sales(id),
 product_id INTEGER, name TEXT, qty REAL, price REAL, cost REAL,
 returned_qty REAL DEFAULT 0, unit TEXT DEFAULT 'قطعة',
 discount_amount REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sale_payments(
 id INTEGER PRIMARY KEY, sale_id INTEGER REFERENCES sales(id),
 method TEXT, amount REAL, tendered REAL);
CREATE TABLE IF NOT EXISTS returns(
 id INTEGER PRIMARY KEY, sale_id INTEGER REFERENCES sales(id), day TEXT,
 total REAL, profit REAL, username TEXT, reason TEXT);
CREATE TABLE IF NOT EXISTS return_items(
 id INTEGER PRIMARY KEY, return_id INTEGER REFERENCES returns(id),
 sale_item_id INTEGER, product_id INTEGER, name TEXT, qty INTEGER,
 price REAL, cost REAL);
CREATE TABLE IF NOT EXISTS purchases(
 id INTEGER PRIMARY KEY, day TEXT, supplier_id INTEGER, total REAL,
 paid REAL, payment TEXT, username TEXT);
CREATE TABLE IF NOT EXISTS purchase_items(
 id INTEGER PRIMARY KEY, purchase_id INTEGER REFERENCES purchases(id),
 product_id INTEGER, name TEXT, qty REAL, cost REAL,
 returned_qty REAL DEFAULT 0, unit TEXT DEFAULT 'قطعة');
CREATE TABLE IF NOT EXISTS supplier_payments(
 id INTEGER PRIMARY KEY, supplier_id INTEGER REFERENCES suppliers(id),
 purchase_id INTEGER, day TEXT, amount REAL, method TEXT, note TEXT,
 username TEXT);
CREATE TABLE IF NOT EXISTS supplier_returns(
 id INTEGER PRIMARY KEY, purchase_id INTEGER REFERENCES purchases(id),
 supplier_id INTEGER, day TEXT, total REAL, username TEXT, reason TEXT);
CREATE TABLE IF NOT EXISTS supplier_return_items(
 id INTEGER PRIMARY KEY, return_id INTEGER REFERENCES supplier_returns(id),
 purchase_item_id INTEGER, product_id INTEGER, name TEXT, qty REAL,
 cost REAL);
CREATE TABLE IF NOT EXISTS debt_payments(
 id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id),
 day TEXT, amount REAL, method TEXT, note TEXT, username TEXT);
CREATE TABLE IF NOT EXISTS treasury_movements(
 id INTEGER PRIMARY KEY, day TEXT, kind TEXT, amount REAL, method TEXT,
 ref_type TEXT, ref_id INTEGER, username TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS day_closings(
 id INTEGER PRIMARY KEY, day TEXT UNIQUE, opening_cash REAL DEFAULT 0,
 cash_sales REAL DEFAULT 0, cash_debt_collected REAL DEFAULT 0,
 cash_returns REAL DEFAULT 0, cash_supplier_paid REAL DEFAULT 0,
 expected_cash REAL DEFAULT 0,
 counted_cash REAL, difference REAL, username TEXT, note TEXT,
 created_at TEXT DEFAULT CURRENT_TIMESTAMP);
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
    # v4: discounts, split payments, returns, cancellation.
    sales_cols = _columns(conn, "sales")
    for col, ddl in [("subtotal", "REAL"), ("discount_type", "TEXT DEFAULT ''"),
                     ("discount_value", "REAL DEFAULT 0"),
                     ("discount_amount", "REAL DEFAULT 0"),
                     ("status", "TEXT DEFAULT 'مكتملة'"),
                     ("cancelled_by", "TEXT"), ("cancelled_at", "TEXT"),
                     ("cancel_reason", "TEXT")]:
        if col not in sales_cols:
            conn.execute(f"ALTER TABLE sales ADD COLUMN {col} {ddl}")
    conn.execute("UPDATE sales SET subtotal=total WHERE subtotal IS NULL")
    conn.execute("UPDATE sales SET status=? WHERE status IS NULL OR status=''",
                 (SALE_ACTIVE,))
    conn.execute("UPDATE sales SET discount_amount=COALESCE(discount_amount,0)")
    if "returned_qty" not in _columns(conn, "sale_items"):
        conn.execute(
            "ALTER TABLE sale_items ADD COLUMN returned_qty INTEGER DEFAULT 0")
    conn.execute("UPDATE sale_items SET returned_qty=COALESCE(returned_qty,0)")
    # Backfill one payment row per old sale, capped at the invoice total
    # (any excess tendered was change, not revenue).
    conn.execute(
        "INSERT INTO sale_payments(sale_id,method,amount)"
        " SELECT s.id, COALESCE(s.payment,'كاش'),"
        " MIN(COALESCE(s.paid,s.total), s.total) FROM sales s"
        " WHERE NOT EXISTS (SELECT 1 FROM sale_payments p WHERE p.sale_id=s.id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_payments_sale ON sale_payments(sale_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_returns_sale ON returns(sale_id)")
    # v5: customer credit (آجل), debt repayments, treasury movements.
    cust_cols = _columns(conn, "customers")
    if "credit_limit" not in cust_cols:
        conn.execute("ALTER TABLE customers ADD COLUMN credit_limit REAL")
    if "is_walkin" not in cust_cols:
        conn.execute(
            "ALTER TABLE customers ADD COLUMN is_walkin INTEGER DEFAULT 0")
    conn.execute("UPDATE customers SET is_walkin=1 WHERE name='عميل نقدي'")
    conn.execute("UPDATE customers SET is_walkin=COALESCE(is_walkin,0)")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_sales_customer ON sales(customer_id)")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_debt_payments_customer"
        " ON debt_payments(customer_id)")
    # v6: product expiry dates (صلاحية) for expiry alerts.
    if "expiry_date" not in _columns(conn, "products"):
        conn.execute("ALTER TABLE products ADD COLUMN expiry_date TEXT")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_products_expiry"
                 " ON products(expiry_date)")
    # v7: tendered = what the customer actually handed over per method.
    # amount stays the part applied to the invoice (revenue/debt/reports);
    # tendered - amount is change, shown on the receipt as paid + change.
    if "tendered" not in _columns(conn, "sale_payments"):
        conn.execute("ALTER TABLE sale_payments ADD COLUMN tendered REAL")
    conn.execute("UPDATE sale_payments SET tendered=amount"
                 " WHERE tendered IS NULL")
    # v8: user activation + day closing (تقفيل اليوم والخزنة).
    if "active" not in _columns(conn, "users"):
        conn.execute("ALTER TABLE users ADD COLUMN active INTEGER DEFAULT 1")
    conn.execute("UPDATE users SET active=COALESCE(active,1)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_day_closings_day"
                 " ON day_closings(day)")
    # v9: supplier credit, units/fractional qty, wholesale, tax, item discount.
    prod_cols = _columns(conn, "products")
    if "unit" not in prod_cols:
        conn.execute("ALTER TABLE products ADD COLUMN unit TEXT DEFAULT 'قطعة'")
    if "wholesale_price" not in prod_cols:
        conn.execute("ALTER TABLE products ADD COLUMN wholesale_price REAL")
    conn.execute("UPDATE products SET unit='قطعة' WHERE unit IS NULL OR unit=''")
    sales_cols = _columns(conn, "sales")
    for col in ("tax_rate", "tax_amount"):
        if col not in sales_cols:
            conn.execute(f"ALTER TABLE sales ADD COLUMN {col} REAL DEFAULT 0")
    si_cols = _columns(conn, "sale_items")
    if "unit" not in si_cols:
        conn.execute("ALTER TABLE sale_items ADD COLUMN unit TEXT DEFAULT 'قطعة'")
    if "discount_amount" not in si_cols:
        conn.execute("ALTER TABLE sale_items ADD COLUMN"
                     " discount_amount REAL DEFAULT 0")
    purch_cols = _columns(conn, "purchases")
    for col, ddl in [("paid", "REAL"), ("payment", "TEXT"), ("username", "TEXT")]:
        if col not in purch_cols:
            conn.execute(f"ALTER TABLE purchases ADD COLUMN {col} {ddl}")
    pi_cols = _columns(conn, "purchase_items")
    if "returned_qty" not in pi_cols:
        conn.execute("ALTER TABLE purchase_items ADD COLUMN"
                     " returned_qty REAL DEFAULT 0")
    if "unit" not in pi_cols:
        conn.execute("ALTER TABLE purchase_items ADD COLUMN"
                     " unit TEXT DEFAULT 'قطعة'")
    if "cash_supplier_paid" not in _columns(conn, "day_closings"):
        conn.execute("ALTER TABLE day_closings ADD COLUMN"
                     " cash_supplier_paid REAL DEFAULT 0")
    # Old purchases were cash-paid in full (no credit existed): backfill
    # one supplier payment each so old supplier balances start at zero.
    conn.execute("UPDATE purchases SET paid=total WHERE paid IS NULL")
    conn.execute(
        "INSERT INTO supplier_payments(supplier_id,purchase_id,day,amount,"
        "method,note,username) SELECT supplier_id,id,day,total,'كاش',"
        "'شراء قديم قبل الآجل','' FROM purchases"
        " WHERE supplier_id IS NOT NULL AND NOT EXISTS"
        " (SELECT 1 FROM supplier_payments sp WHERE sp.purchase_id=purchases.id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_supplier_payments_supplier"
                 " ON supplier_payments(supplier_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_purchases_supplier"
                 " ON purchases(supplier_id)")
    # Existing installs get a fresh trial window from the upgrade, never
    # an instant lockout.
    if conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"] > 0:
        conn.execute(
            "INSERT INTO settings(key,value) VALUES('trial_start',?)"
            " ON CONFLICT(key) DO NOTHING", (date.today().isoformat(),))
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
        conn.execute(
            "INSERT INTO customers(name,phone,notes,is_walkin) VALUES(?,?,?,1)",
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
    conn.executemany(
        "INSERT INTO customers(name,phone,notes,credit_limit,is_walkin)"
        " VALUES(?,?,?,?,?)",
        [("عميل نقدي", "", "", None, 1),
         ("أحمد محمود", "01000000001", "", 5000, 0),
         ("سارة علي", "01000000002", "", 3000, 0)])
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
            "INSERT INTO sales(day,customer_id,payment,total,profit,cashier,paid,"
            "subtotal,status) VALUES(?,1,?,?,?,'admin',?,?,?)",
            (day, pay, total, profit, total, total, SALE_ACTIVE))
        conn.execute(
            "INSERT INTO sale_items(sale_id,product_id,name,qty,price,cost)"
            " VALUES(?,?,?,?,?,?)",
            (cur.lastrowid, pid, p["name"], qty, p["price"], p["cost"]))
        conn.execute("INSERT INTO sale_payments(sale_id,method,amount,tendered)"
                     " VALUES(?,?,?,?)", (cur.lastrowid, pay, total, total))


MAX_FAILED = 5
LOCK_MINUTES = 10


def login(conn, username, password):
    """Returns user dict, None for bad credentials, or 'locked' when locked out."""
    from datetime import datetime, timedelta
    row = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    if row is None:
        audit(conn, username, "login_failed", "unknown user")
        return None
    if not row["active"]:
        audit(conn, username, "login_failed", "inactive user")
        return "inactive"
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
ROLES = ["مدير", "كاشير", "مخزن"]
PERMISSIONS = {
    "مدير": {"dashboard", "pos", "products", "inventory", "parties",
             "debts", "supplier_debts", "purchases", "reports", "settings",
             "discount", "returns", "cancel_sale", "closing", "users"},
    "كاشير": {"dashboard", "pos", "products", "inventory", "discount",
              "debts", "closing"},
    "مخزن": {"dashboard", "products", "inventory", "purchases",
             "supplier_debts"},
}


def can(role, area):
    return area in PERMISSIONS.get(role, set())


def list_products(conn, search=""):
    q = f"%{search}%"
    return [dict(r) for r in conn.execute(
        "SELECT * FROM products WHERE COALESCE(archived,0)=0 AND"
        " (name LIKE ? OR barcode LIKE ? OR category LIKE ?)"
        " ORDER BY category,name", (q, q, q))]


def _clean_expiry(value):
    """Validate an expiry date; returns ISO date string or None."""
    value = (value or "").strip() if isinstance(value, str) else value
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError:
        raise ValueError("تاريخ انتهاء الصلاحية لازم يكون بصيغة YYYY-MM-DD")


def _validate_price_cost(cost, price):
    # A product with no price used to save as 0 and sell for 0: goods
    # left the shop free. Price must be positive, cost never negative.
    try:
        cost, price = float(cost), float(price)
    except (TypeError, ValueError):
        raise ValueError("التكلفة وسعر البيع لازم يكونوا أرقام")
    if price <= 0:
        raise ValueError("سعر البيع لازم يكون أكبر من صفر. "
                         "اكتب سعر المنتج قبل الحفظ عشان ما يتباعش ببلاش.")
    if cost < 0:
        raise ValueError("التكلفة لا يمكن أن تكون سالبة")
    return cost, price


def _validate_qty_unit(qty, unit):
    if unit not in UNITS:
        raise ValueError("اختار وحدة قياس صحيحة: " + "، ".join(UNITS))
    try:
        qty = float(qty)
    except (TypeError, ValueError):
        raise ValueError("الكمية لازم تكون رقم")
    if qty < 0:
        raise ValueError("الكمية لا يمكن أن تكون سالبة")
    return qty


def _validate_wholesale(wholesale_price):
    if wholesale_price is None or wholesale_price == "":
        return None
    wholesale_price = float(wholesale_price)
    if wholesale_price <= 0:
        raise ValueError("سعر الجملة لازم يكون أكبر من صفر أو يفضل فاضي")
    return wholesale_price


def add_product(conn, name, category, size, color, barcode, cost, price, qty,
                min_qty=5, expiry_date=None, unit="قطعة",
                wholesale_price=None):
    if not (name or "").strip():
        raise ValueError("اكتب اسم المنتج")
    cost, price = _validate_price_cost(cost, price)
    qty = _validate_qty_unit(qty, unit)
    cur = conn.execute(
        "INSERT INTO products(name,category,size,color,barcode,cost,price,qty,"
        "min_qty,expiry_date,unit,wholesale_price)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (name, category, size, color, barcode or None, cost, price, qty,
         float(min_qty), _clean_expiry(expiry_date), unit,
         _validate_wholesale(wholesale_price)))
    conn.commit()
    return cur.lastrowid


def update_product(conn, product_id, name, category, size, color, barcode,
                   cost, price, qty, min_qty=5, expiry_date=None,
                   unit="قطعة", wholesale_price=None):
    """Edit every field of a saved product (price/size mistakes included)."""
    if not (name or "").strip():
        raise ValueError("اكتب اسم المنتج")
    cost, price = _validate_price_cost(cost, price)
    qty = _validate_qty_unit(qty, unit)
    row = conn.execute("SELECT id FROM products WHERE id=?",
                       (product_id,)).fetchone()
    if row is None:
        raise ValueError("المنتج غير موجود")
    conn.execute(
        "UPDATE products SET name=?,category=?,size=?,color=?,barcode=?,"
        "cost=?,price=?,qty=?,min_qty=?,expiry_date=?,unit=?,"
        "wholesale_price=? WHERE id=?",
        (name.strip(), category, size, color, barcode or None, cost, price,
         qty, float(min_qty), _clean_expiry(expiry_date), unit,
         _validate_wholesale(wholesale_price), product_id))
    conn.commit()
    return product_id


def find_by_barcode(conn, barcode):
    """Exact barcode match for the scanner; None if unknown/archived."""
    code = (barcode or "").strip()
    if not code:
        return None
    row = conn.execute(
        "SELECT * FROM products WHERE barcode=? AND COALESCE(archived,0)=0",
        (code,)).fetchone()
    return dict(row) if row else None


def expiry_alert_days(conn):
    try:
        return max(0, int(float(get_setting(conn, "expiry_alert_days", "30"))))
    except ValueError:
        return 30


def expiring_products(conn, days=None):
    """Products expired or expiring within the alert window, soonest first."""
    if days is None:
        days = expiry_alert_days(conn)
    today = date.today()
    limit = (today + timedelta(days=days)).isoformat()
    out = []
    for r in conn.execute(
            "SELECT * FROM products WHERE COALESCE(archived,0)=0"
            " AND expiry_date IS NOT NULL AND expiry_date!=''"
            " AND expiry_date<=? ORDER BY expiry_date", (limit,)):
        d = dict(r)
        try:
            d["days_left"] = (date.fromisoformat(d["expiry_date"]) - today).days
        except ValueError:
            continue
        d["expired"] = d["days_left"] < 0
        out.append(d)
    return out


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


def _setting_float(conn, key, default):
    try:
        return float(get_setting(conn, key, str(default)) or default)
    except ValueError:
        return float(default)


def discount_limits(conn):
    """(overall max %, cashier max %) — both configurable in settings."""
    return (_setting_float(conn, "discount_max_percent", 20),
            _setting_float(conn, "discount_cashier_max_percent", 5))


def calc_discount(conn, subtotal, discount_type, discount_value, role="مدير"):
    """Validate a discount; return its amount. Raises ValueError in Arabic."""
    if not discount_type or not discount_value:
        return 0.0
    if discount_type not in ("percent", "amount"):
        raise ValueError("نوع الخصم غير معروف")
    if discount_value < 0:
        raise ValueError("الخصم لا يمكن أن يكون سالبًا")
    if discount_type == "percent":
        if discount_value > 100:
            raise ValueError("نسبة الخصم لا يمكن أن تتجاوز 100%")
        amount = subtotal * discount_value / 100.0
    else:
        amount = float(discount_value)
    if amount > subtotal:
        raise ValueError("الخصم أكبر من إجمالي الفاتورة")
    pct = (amount / subtotal * 100.0) if subtotal else 0.0
    max_pct, cashier_max = discount_limits(conn)
    if pct > max_pct:
        raise ValueError(
            f"الخصم {pct:.1f}% أكبر من الحد الأقصى المسموح {max_pct:.0f}% "
            "(يتعدل من الإعدادات)")
    if role != "مدير" and pct > cashier_max:
        raise ValueError(
            f"الكاشير يقدر يخصم لحد {cashier_max:.0f}% بس، "
            "الخصم الأكبر محتاج مدير")
    return round(amount, 2)


def tax_rate(conn):
    """Optional VAT % from settings (0 = no tax line). This is a plain
    tax line on the receipt, NOT official e-invoicing integration."""
    return max(0.0, _setting_float(conn, "tax_rate", 0))


def make_sale(conn, items, payment, customer_id=1, cashier="admin", paid=None,
              discount_type="", discount_value=0, payments=None, role="مدير",
              allow_over_credit_limit=False, price_mode="retail",
              tax_rate_value=None):
    """items: [(product_id, qty)] or [(product_id, qty, item_discount_%)].

    qty may be fractional for kilo/metre/litre products. price_mode
    'wholesale' uses wholesale_price. Deducts stock, returns (id, total).
    """
    from . import license as _license
    _license.require_active(conn)
    if price_mode == "wholesale":
        status = _license.license_status(conn)
        if not _license.feature_allowed(status, "wholesale"):
            raise ValueError("سعر الجملة من مميزات الباقة الاحترافية")
    subtotal = profit = 0.0
    lines = []
    for item in items:
        pid, qty = item[0], float(item[1])
        item_disc_pct = float(item[2]) if len(item) > 2 and item[2] else 0.0
        p = conn.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        if p is None or p["archived"]:
            raise ValueError("منتج غير موجود أو مؤرشف")
        if qty <= 0:
            raise ValueError("الكمية لازم تكون أكبر من صفر")
        if p["qty"] < qty - 1e-9:
            raise ValueError(
                f"المخزون لا يكفي: {p['name']} المتاح {_fmt(p['qty'])} "
                f"{p['unit'] or 'قطعة'}")
        price = p["price"]
        if price_mode == "wholesale":
            if not p["wholesale_price"] or p["wholesale_price"] <= 0:
                raise ValueError(
                    f"«{p['name']}» ملوش سعر جملة. ضيفه من صفحة المنتجات "
                    "أو بيع بالقطاعي.")
            price = p["wholesale_price"]
        if not price or price <= 0:
            raise ValueError(
                f"«{p['name']}» ملوش سعر بيع. عدّل سعره من صفحة المنتجات "
                "قبل ما تبيعه عشان ما يخرجش ببلاش.")
        if (p["cost"] or 0) < 0:
            raise ValueError(f"تكلفة «{p['name']}» سالبة، عدّلها الأول")
        if item_disc_pct < 0 or item_disc_pct > 100:
            raise ValueError("خصم الصنف لازم يكون نسبة بين 0 و100")
        gross = price * qty
        item_discount = round(gross * item_disc_pct / 100.0, 2)
        if item_discount:
            # Item discount counts toward the same discount limits.
            calc_discount(conn, gross, "percent", item_disc_pct, role)
        subtotal += gross - item_discount
        profit += gross - item_discount - p["cost"] * qty
        lines.append((p, qty, price, item_discount))
    if not lines:
        raise ValueError("الفاتورة فاضية")
    subtotal = round(subtotal, 2)
    discount_amount = calc_discount(conn, subtotal, discount_type,
                                    discount_value, role)
    taxable = round(subtotal - discount_amount, 2)
    rate = tax_rate(conn) if tax_rate_value is None else float(tax_rate_value)
    if rate < 0 or rate > 100:
        raise ValueError("نسبة الضريبة لازم تكون بين 0 و100")
    tax_amount = round(taxable * rate / 100.0, 2)
    total = round(taxable + tax_amount, 2)
    profit = round(profit - discount_amount, 2)  # tax is not profit
    if payments:
        tenders = []
        for method, amount in payments:
            if method not in ALL_PAYMENT_METHODS:
                raise ValueError(f"طريقة دفع غير معروفة: {method}")
            if amount is None or amount < 0:
                raise ValueError("مبلغ الدفع لا يمكن أن يكون سالبًا")
            if amount > 0:
                tenders.append((method, float(amount)))
        if not tenders:
            raise ValueError("اكتب مبلغ الدفع")
        # آجل is not money received: it names the remaining debt only.
        paid = round(sum(a for m, a in tenders if m != CREDIT_METHOD), 2)
    else:
        if payment == CREDIT_METHOD:
            paid = 0.0
            tenders = [(CREDIT_METHOD, 0.0)]
        elif paid is None:
            paid = total
        if paid < 0:
            raise ValueError("المبلغ المدفوع لا يمكن أن يكون سالبًا")
        tenders = [(payment, float(paid))]
    # Credit (آجل): any remaining balance becomes the customer's debt, so
    # it needs a registered customer — never the walk-in cash customer.
    remaining_due = round(total - min(paid, total), 2)
    customer = None
    if customer_id:
        customer = conn.execute("SELECT * FROM customers WHERE id=?",
                                (customer_id,)).fetchone()
    if remaining_due > 0:
        if customer is None or customer["is_walkin"]:
            raise ValueError(
                "المتبقي آجل لازم يكون على عميل مسجل. "
                "اختار العميل من القائمة أو ادفع الفاتورة كاملة.")
        if customer["archived"]:
            raise ValueError("العميل ده مؤرشف، ما ينفعش ياخد آجل")
        limit = customer["credit_limit"]
        if limit is not None and not allow_over_credit_limit:
            new_balance = round(customer_balance(conn, customer_id)
                                + remaining_due, 2)
            if new_balance > limit:
                raise ValueError(
                    f"تحذير حد ائتمان: مديونية {customer['name']} هتبقى "
                    f"{new_balance:,.0f} وحد الائتمان {limit:,.0f}. "
                    "أكد التجاوز عشان تكمل البيع الآجل.")
    payment_label = " + ".join(m for m, _ in tenders)
    cur = conn.execute(
        "INSERT INTO sales(day,customer_id,payment,total,profit,cashier,paid,"
        "subtotal,discount_type,discount_value,discount_amount,tax_rate,"
        "tax_amount,status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (date.today().isoformat(), customer_id, payment_label, total, profit,
         cashier, paid, subtotal, discount_type or "", discount_value or 0,
         discount_amount, rate, tax_amount, SALE_ACTIVE))
    sale_id = cur.lastrowid
    for p, qty, price, item_discount in lines:
        conn.execute(
            "INSERT INTO sale_items(sale_id,product_id,name,qty,price,cost,"
            "unit,discount_amount) VALUES(?,?,?,?,?,?,?,?)",
            (sale_id, p["id"], p["name"], qty, price, p["cost"],
             p["unit"] or "قطعة", item_discount))
        conn.execute("UPDATE products SET qty=qty-? WHERE id=?", (qty, p["id"]))
    remaining = total
    for method, amount in tenders:
        if method == CREDIT_METHOD:
            continue
        applied = round(min(amount, remaining), 2)
        if amount > 0 or total == 0:
            conn.execute(
                "INSERT INTO sale_payments(sale_id,method,amount,tendered)"
                " VALUES(?,?,?,?)",
                (sale_id, method, applied, round(amount, 2)))
        remaining = round(remaining - applied, 2)
    conn.commit()
    audit(conn, cashier, "sale",
          f"#{sale_id} {total:.0f} {payment_label}"
          + (f" خصم {discount_amount:.0f}" if discount_amount else "")
          + (f" آجل {remaining_due:.0f} على {customer['name']}"
             if remaining_due > 0 and customer else ""))
    return sale_id, total


def sale_items_of(conn, sale_id):
    return [dict(r) for r in conn.execute(
        "SELECT *, qty-COALESCE(returned_qty,0) AS returnable FROM sale_items"
        " WHERE sale_id=? ORDER BY id", (sale_id,))]


def return_sale(conn, sale_id, items=None, username="admin", role="مدير",
                reason=""):
    """Return items from a sale. items=[(sale_item_id, qty)]; None = full.

    Restocks, records a return linked to the original sale, manager only.
    Refund is proportional to the discount actually paid. Returns
    (return_id, refund_total).
    """
    if role != "مدير":
        raise ValueError("المرتجع بصلاحية المدير بس")
    sale = conn.execute("SELECT * FROM sales WHERE id=?", (sale_id,)).fetchone()
    if sale is None:
        raise ValueError("الفاتورة غير موجودة")
    if (sale["status"] or SALE_ACTIVE) == SALE_CANCELLED:
        raise ValueError("الفاتورة دي ملغاة، مفيش مرتجع عليها")
    lines = {i["id"]: i for i in sale_items_of(conn, sale_id)}
    if items is None:
        items = [(i["id"], i["returnable"]) for i in lines.values()
                 if i["returnable"] > 0]
    if not items:
        raise ValueError("مفيش أصناف قابلة للإرجاع في الفاتورة دي")
    # Refund share of the line net: invoice discount lowers it, tax
    # raises it back — total/subtotal captures both in one ratio.
    ratio = (sale["total"] / sale["subtotal"]) if sale["subtotal"] else 1.0
    refund = profit = 0.0
    prepared = []
    for item_id, qty in items:
        line = lines.get(item_id)
        if line is None:
            raise ValueError("صنف مش من الفاتورة دي")
        if qty <= 0 or qty > line["returnable"] + 1e-9:
            raise ValueError(
                f"كمية مرتجع {line['name']} لازم تكون أكبر من صفر "
                f"ولحد {_fmt(line['returnable'])}")
        line_net = line["price"] * line["qty"] - (line["discount_amount"] or 0)
        amount = round(line_net * (qty / line["qty"]) * ratio, 2)
        refund += amount
        profit += amount - line["cost"] * qty
        prepared.append((line, qty, amount))
    cur = conn.execute(
        "INSERT INTO returns(sale_id,day,total,profit,username,reason)"
        " VALUES(?,?,?,?,?,?)",
        (sale_id, date.today().isoformat(), round(refund, 2),
         round(profit, 2), username, reason or ""))
    return_id = cur.lastrowid
    for line, qty, amount in prepared:
        conn.execute(
            "INSERT INTO return_items(return_id,sale_item_id,product_id,name,"
            "qty,price,cost) VALUES(?,?,?,?,?,?,?)",
            (return_id, line["id"], line["product_id"], line["name"], qty,
             round(amount / qty, 2) if qty else 0, line["cost"]))
        conn.execute(
            "UPDATE sale_items SET returned_qty=COALESCE(returned_qty,0)+?"
            " WHERE id=?", (qty, line["id"]))
        if line["product_id"]:
            conn.execute("UPDATE products SET qty=qty+? WHERE id=?",
                         (qty, line["product_id"]))
    conn.commit()
    audit(conn, username, "return",
          f"مرتجع #{return_id} من فاتورة #{sale_id} بقيمة {refund:.0f}"
          + (f" — {reason}" if reason else ""))
    return return_id, round(refund, 2)


def cancel_sale(conn, sale_id, username="admin", role="مدير", reason=""):
    """Cancel a whole invoice: restock everything, keep the record, audit."""
    if role != "مدير":
        raise ValueError("إلغاء الفاتورة بصلاحية المدير بس")
    sale = conn.execute("SELECT * FROM sales WHERE id=?", (sale_id,)).fetchone()
    if sale is None:
        raise ValueError("الفاتورة غير موجودة")
    if (sale["status"] or SALE_ACTIVE) == SALE_CANCELLED:
        raise ValueError("الفاتورة ملغاة أصلًا")
    if conn.execute("SELECT COUNT(*) c FROM returns WHERE sale_id=?",
                    (sale_id,)).fetchone()["c"]:
        raise ValueError("الفاتورة دي عليها مرتجع، كمّل مرتجع بدل الإلغاء")
    for line in sale_items_of(conn, sale_id):
        if line["product_id"] and line["returnable"] > 0:
            conn.execute("UPDATE products SET qty=qty+? WHERE id=?",
                         (line["returnable"], line["product_id"]))
    conn.execute(
        "UPDATE sales SET status=?, cancelled_by=?, cancelled_at=?,"
        " cancel_reason=? WHERE id=?",
        (SALE_CANCELLED, username, datetime.now().isoformat(timespec="seconds"),
         reason or "", sale_id))
    conn.commit()
    audit(conn, username, "cancel_sale",
          f"إلغاء فاتورة #{sale_id} بقيمة {sale['total']:.0f}"
          + (f" — {reason}" if reason else ""))
    return sale_id


def make_purchase(conn, items, supplier_id=1, paid=None, payment="كاش",
                  username="admin"):
    """items: [(product_id, qty, cost)]. Adds stock.

    paid=None pays in full; paid < total buys on credit (شراء آجل) and
    the remainder becomes what the shop owes the supplier.
    """
    from . import license as _license
    _license.require_active(conn)
    if payment not in PAYMENT_METHODS:
        raise ValueError(f"طريقة دفع غير معروفة: {payment}")
    total = 0.0
    lines = []
    for pid, qty, cost in items:
        qty, cost = float(qty), float(cost)
        p = conn.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        if p is None:
            raise ValueError("منتج غير موجود")
        if qty <= 0:
            raise ValueError("كمية الشراء لازم تكون أكبر من صفر")
        if cost < 0:
            raise ValueError("تكلفة الشراء لا يمكن أن تكون سالبة")
        total += cost * qty
        lines.append((p, qty, cost))
    if not lines:
        raise ValueError("فاتورة الشراء فاضية")
    total = round(total, 2)
    if paid is None:
        paid = total
    paid = round(float(paid), 2)
    if paid < 0 or paid > total:
        raise ValueError("المبلغ المدفوع للمورد لازم يكون بين صفر وإجمالي الشراء")
    supplier = conn.execute("SELECT * FROM suppliers WHERE id=?",
                            (supplier_id,)).fetchone()
    remaining = round(total - paid, 2)
    if remaining > 0:
        if supplier is None:
            raise ValueError("الشراء الآجل لازم يكون من مورد مسجل")
        if supplier["archived"]:
            raise ValueError("المورد ده مؤرشف، ما ينفعش تشتري منه آجل")
        status = _license.license_status(conn)
        if not _license.feature_allowed(status, "supplier_debts"):
            raise ValueError("الشراء الآجل من الموردين من مميزات الباقة الاحترافية")
    day = date.today().isoformat()
    cur = conn.execute(
        "INSERT INTO purchases(day,supplier_id,total,paid,payment,username)"
        " VALUES(?,?,?,?,?,?)",
        (day, supplier_id, total, paid, payment, username))
    purchase_id = cur.lastrowid
    for p, qty, cost in lines:
        conn.execute(
            "INSERT INTO purchase_items(purchase_id,product_id,name,qty,cost,"
            "unit) VALUES(?,?,?,?,?,?)",
            (purchase_id, p["id"], p["name"], qty, cost, p["unit"] or "قطعة"))
        conn.execute("UPDATE products SET qty=qty+?, cost=? WHERE id=?",
                     (qty, cost, p["id"]))
    if paid > 0:
        conn.execute(
            "INSERT INTO supplier_payments(supplier_id,purchase_id,day,"
            "amount,method,note,username) VALUES(?,?,?,?,?,?,?)",
            (supplier_id, purchase_id, day, paid, payment,
             "دفعة مع الشراء", username))
        conn.execute(
            "INSERT INTO treasury_movements(day,kind,amount,method,ref_type,"
            "ref_id,username,note) VALUES(?,?,?,?,?,?,?,?)",
            (day, "supplier_payment", -paid, payment, "purchase",
             purchase_id, username,
             f"شراء من {supplier['name'] if supplier else 'مورد'}"))
    conn.commit()
    audit(conn, username, "purchase",
          f"#{purchase_id} {total:.0f} مدفوع {paid:.0f}"
          + (f" آجل {remaining:.0f}" if remaining else ""))
    return purchase_id, total


# ---------- Supplier credit (ديون الموردين) ----------
def supplier_balance(conn, supplier_id):
    """What the shop owes the supplier: purchases - returns - payments."""
    row = conn.execute(
        "SELECT COALESCE((SELECT SUM(total) FROM purchases"
        " WHERE supplier_id=?),0)"
        " - COALESCE((SELECT SUM(total) FROM supplier_returns"
        "  WHERE supplier_id=?),0)"
        " - COALESCE((SELECT SUM(amount) FROM supplier_payments"
        "  WHERE supplier_id=?),0) AS balance",
        (supplier_id, supplier_id, supplier_id)).fetchone()
    return round(row["balance"] or 0.0, 2)


def list_supplier_debts(conn, search=""):
    q = f"%{search}%"
    rows = conn.execute(
        "SELECT * FROM suppliers WHERE name LIKE ?"
        " OR COALESCE(phone,'') LIKE ?", (q, q)).fetchall()
    today = date.today()
    out = []
    for sup in rows:
        balance = supplier_balance(conn, sup["id"])
        last = conn.execute(
            "SELECT MAX(day) d FROM ("
            " SELECT day FROM purchases WHERE supplier_id=?"
            " UNION ALL SELECT day FROM supplier_payments WHERE supplier_id=?"
            " UNION ALL SELECT day FROM supplier_returns WHERE supplier_id=?)",
            (sup["id"], sup["id"], sup["id"])).fetchone()["d"]
        oldest = None
        if balance > 0:
            credits = conn.execute(
                "SELECT COALESCE((SELECT SUM(total) FROM supplier_returns"
                " WHERE supplier_id=?),0)"
                " + COALESCE((SELECT SUM(amount) FROM supplier_payments"
                " WHERE supplier_id=?),0) AS c",
                (sup["id"], sup["id"])).fetchone()["c"]
            for pur in conn.execute(
                    "SELECT day,total FROM purchases WHERE supplier_id=?"
                    " ORDER BY day,id", (sup["id"],)):
                if credits >= pur["total"]:
                    credits = round(credits - pur["total"], 2)
                else:
                    oldest = pur["day"]
                    break
        age = None
        if oldest:
            try:
                age = (today - date.fromisoformat(oldest)).days
            except ValueError:
                pass
        out.append({**dict(sup), "balance": balance,
                    "last_movement": last, "oldest_unpaid_day": oldest,
                    "oldest_age_days": age})
    out.sort(key=lambda d: (-d["balance"], d["name"]))
    return out


def record_supplier_payment(conn, supplier_id, amount, method="كاش",
                            note="", username="admin"):
    """Pay the supplier: lowers what we owe, hits treasury + audit."""
    sup = conn.execute("SELECT * FROM suppliers WHERE id=?",
                       (supplier_id,)).fetchone()
    if sup is None:
        raise ValueError("المورد غير موجود")
    if method not in PAYMENT_METHODS:
        raise ValueError(f"طريقة دفع غير معروفة: {method}")
    if amount is None or float(amount) <= 0:
        raise ValueError("مبلغ السداد لازم يكون أكبر من صفر")
    amount = round(float(amount), 2)
    balance = supplier_balance(conn, supplier_id)
    if balance <= 0:
        raise ValueError(f"ما عليكش حاجة لـ{sup['name']}")
    if amount > balance:
        raise ValueError(
            f"مبلغ السداد أكبر من اللي عليك للمورد ({balance:,.0f})")
    day = date.today().isoformat()
    cur = conn.execute(
        "INSERT INTO supplier_payments(supplier_id,purchase_id,day,amount,"
        "method,note,username) VALUES(?,NULL,?,?,?,?,?)",
        (supplier_id, day, amount, method, note or "", username))
    payment_id = cur.lastrowid
    conn.execute(
        "INSERT INTO treasury_movements(day,kind,amount,method,ref_type,"
        "ref_id,username,note) VALUES(?,?,?,?,?,?,?,?)",
        (day, "supplier_payment", -amount, method, "supplier_payment",
         payment_id, username,
         f"سداد لـ{sup['name']}" + (f" — {note}" if note else "")))
    conn.commit()
    audit(conn, username, "supplier_payment",
          f"سداد {amount:.0f} {method} لـ{sup['name']}"
          f" — المتبقي {balance - amount:.0f}")
    return payment_id, round(balance - amount, 2)


def purchase_items_of(conn, purchase_id):
    return [dict(r) for r in conn.execute(
        "SELECT *, qty-COALESCE(returned_qty,0) AS returnable"
        " FROM purchase_items WHERE purchase_id=? ORDER BY id",
        (purchase_id,))]


def return_to_supplier(conn, purchase_id, items=None, username="admin",
                       role="مدير", reason=""):
    """Return goods to the supplier: stock down, debt down. Manager only.
    items=[(purchase_item_id, qty)]; None = everything returnable."""
    if role != "مدير":
        raise ValueError("مرتجع المورد بصلاحية المدير بس")
    purchase = conn.execute("SELECT * FROM purchases WHERE id=?",
                            (purchase_id,)).fetchone()
    if purchase is None:
        raise ValueError("فاتورة الشراء غير موجودة")
    lines = {i["id"]: i for i in purchase_items_of(conn, purchase_id)}
    if items is None:
        items = [(i["id"], i["returnable"]) for i in lines.values()
                 if i["returnable"] > 0]
    if not items:
        raise ValueError("مفيش أصناف قابلة للإرجاع في فاتورة الشراء دي")
    total = 0.0
    prepared = []
    for item_id, qty in items:
        qty = float(qty)
        line = lines.get(item_id)
        if line is None:
            raise ValueError("صنف مش من فاتورة الشراء دي")
        if qty <= 0 or qty > line["returnable"] + 1e-9:
            raise ValueError(
                f"كمية مرتجع {line['name']} لازم تكون أكبر من صفر "
                f"ولحد {_fmt(line['returnable'])}")
        product = conn.execute("SELECT qty FROM products WHERE id=?",
                               (line["product_id"],)).fetchone()
        if product is not None and product["qty"] < qty - 1e-9:
            raise ValueError(
                f"المخزون الحالي من {line['name']} "
                f"({_fmt(product['qty'])}) أقل من كمية المرتجع، "
                "البضاعة دي اتباعت خلاص")
        total += line["cost"] * qty
        prepared.append((line, qty))
    total = round(total, 2)
    cur = conn.execute(
        "INSERT INTO supplier_returns(purchase_id,supplier_id,day,total,"
        "username,reason) VALUES(?,?,?,?,?,?)",
        (purchase_id, purchase["supplier_id"], date.today().isoformat(),
         total, username, reason or ""))
    return_id = cur.lastrowid
    for line, qty in prepared:
        conn.execute(
            "INSERT INTO supplier_return_items(return_id,purchase_item_id,"
            "product_id,name,qty,cost) VALUES(?,?,?,?,?,?)",
            (return_id, line["id"], line["product_id"], line["name"], qty,
             line["cost"]))
        conn.execute(
            "UPDATE purchase_items SET returned_qty="
            "COALESCE(returned_qty,0)+? WHERE id=?", (qty, line["id"]))
        if line["product_id"]:
            conn.execute("UPDATE products SET qty=qty-? WHERE id=?",
                         (qty, line["product_id"]))
    conn.commit()
    audit(conn, username, "supplier_return",
          f"مرتجع للمورد #{return_id} من شراء #{purchase_id}"
          f" بقيمة {total:.0f}" + (f" — {reason}" if reason else ""))
    return return_id, total


def supplier_statement(conn, supplier_id):
    """Ledger from the shop's side: purchases raise what we owe,
    payments and returns lower it. Balance = still owed."""
    sup = conn.execute("SELECT * FROM suppliers WHERE id=?",
                       (supplier_id,)).fetchone()
    if sup is None:
        raise ValueError("المورد غير موجود")
    entries = []
    for pur in conn.execute(
            "SELECT * FROM purchases WHERE supplier_id=? ORDER BY day,id",
            (supplier_id,)):
        entries.append({"day": pur["day"], "sort": (pur["day"], 0, pur["id"]),
                        "kind": "شراء", "ref": pur["id"],
                        "desc": f"شراء رقم {pur['id']}",
                        "debit": round(pur["total"] or 0, 2), "credit": 0.0})
    for pay in conn.execute(
            "SELECT * FROM supplier_payments WHERE supplier_id=?"
            " ORDER BY day,id", (supplier_id,)):
        entries.append({"day": pay["day"], "sort": (pay["day"], 1, pay["id"]),
                        "kind": "سداد", "ref": pay["id"],
                        "desc": f"سداد {pay['method']}"
                                + (f" — {pay['note']}" if pay["note"] else ""),
                        "debit": 0.0, "credit": round(pay["amount"], 2)})
    for ret in conn.execute(
            "SELECT * FROM supplier_returns WHERE supplier_id=?"
            " ORDER BY day,id", (supplier_id,)):
        entries.append({"day": ret["day"], "sort": (ret["day"], 2, ret["id"]),
                        "kind": "مرتجع", "ref": ret["purchase_id"],
                        "desc": f"مرتجع للمورد من شراء {ret['purchase_id']}",
                        "debit": 0.0, "credit": round(ret["total"] or 0, 2)})
    entries.sort(key=lambda e: e["sort"])
    balance = 0.0
    for e in entries:
        balance = round(balance + e["debit"] - e["credit"], 2)
        e["balance"] = balance
        del e["sort"]
    return {"supplier": dict(sup), "entries": entries,
            "balance": supplier_balance(conn, supplier_id),
            "currency": get_setting(conn, "currency", "ج.م") or "ج.م",
            "shop_name": get_setting(conn, "shop_name", "محلي") or "محلي"}


def add_party(conn, table, name, phone="", notes="", credit_limit=None):
    if table not in ("customers", "suppliers"):
        raise ValueError("جدول غير معروف")
    if credit_limit is not None and credit_limit < 0:
        raise ValueError("حد الائتمان لا يمكن أن يكون سالبًا")
    if table == "customers":
        cur = conn.execute(
            "INSERT INTO customers(name,phone,notes,credit_limit)"
            " VALUES(?,?,?,?)", (name, phone, notes, credit_limit))
    else:
        cur = conn.execute(f"INSERT INTO {table}(name,phone,notes) VALUES(?,?,?)",
                           (name, phone, notes))
    conn.commit()
    return cur.lastrowid


def set_credit_limit(conn, customer_id, credit_limit):
    """credit_limit=None means no limit; a number caps the customer's debt."""
    if credit_limit is not None and credit_limit < 0:
        raise ValueError("حد الائتمان لا يمكن أن يكون سالبًا")
    conn.execute("UPDATE customers SET credit_limit=? WHERE id=?",
                 (credit_limit, customer_id))
    conn.commit()


# ---------- Customer credit / debts (آجل) ----------
def customer_balance(conn, customer_id):
    """What the customer owes now.

    Active invoice totals, minus returns on them, minus amounts paid at
    the till, minus later debt repayments. Walk-in cash customer: always 0.
    """
    cust = conn.execute("SELECT is_walkin FROM customers WHERE id=?",
                        (customer_id,)).fetchone()
    if cust is None or cust["is_walkin"]:
        return 0.0
    row = conn.execute(
        "SELECT"
        " COALESCE((SELECT SUM(total) FROM sales WHERE customer_id=?"
        "  AND COALESCE(status,?)!=?),0)"
        " - COALESCE((SELECT SUM(r.total) FROM returns r JOIN sales s"
        "  ON s.id=r.sale_id WHERE s.customer_id=?"
        "  AND COALESCE(s.status,?)!=?),0)"
        " - COALESCE((SELECT SUM(p.amount) FROM sale_payments p"
        "  JOIN sales s ON s.id=p.sale_id WHERE s.customer_id=?"
        "  AND COALESCE(s.status,?)!=?),0)"
        " - COALESCE((SELECT SUM(amount) FROM debt_payments"
        "  WHERE customer_id=?),0) AS balance",
        (customer_id, SALE_ACTIVE, SALE_CANCELLED,
         customer_id, SALE_ACTIVE, SALE_CANCELLED,
         customer_id, SALE_ACTIVE, SALE_CANCELLED,
         customer_id)).fetchone()
    return round(row["balance"] or 0.0, 2)


def _oldest_unpaid_day(conn, customer_id):
    """FIFO: apply all credits to oldest net invoices; return the day of
    the oldest invoice still (partly) unpaid, or None."""
    sales = conn.execute(
        "SELECT s.day, s.total - COALESCE((SELECT SUM(total) FROM returns r"
        " WHERE r.sale_id=s.id),0) AS net FROM sales s"
        " WHERE s.customer_id=? AND COALESCE(s.status,?)!=?"
        " ORDER BY s.day, s.id",
        (customer_id, SALE_ACTIVE, SALE_CANCELLED)).fetchall()
    credits = conn.execute(
        "SELECT COALESCE((SELECT SUM(p.amount) FROM sale_payments p"
        " JOIN sales s ON s.id=p.sale_id WHERE s.customer_id=?"
        " AND COALESCE(s.status,?)!=?),0)"
        " + COALESCE((SELECT SUM(amount) FROM debt_payments"
        " WHERE customer_id=?),0) AS c",
        (customer_id, SALE_ACTIVE, SALE_CANCELLED, customer_id)).fetchone()["c"]
    for s in sales:
        net = round(s["net"] or 0, 2)
        if credits >= net:
            credits = round(credits - net, 2)
        else:
            return s["day"]
    return None


def debt_alert_days(conn):
    try:
        return max(1, int(float(get_setting(conn, "debt_alert_days", "30"))))
    except ValueError:
        return 30


def list_debts(conn, search=""):
    """Every registered customer with balance, limit, last movement and
    age of the oldest unpaid invoice. Biggest debt first."""
    q = f"%{search}%"
    rows = conn.execute(
        "SELECT * FROM customers WHERE COALESCE(is_walkin,0)=0"
        " AND (name LIKE ? OR COALESCE(phone,'') LIKE ?)", (q, q)).fetchall()
    today = date.today()
    out = []
    for c in rows:
        balance = customer_balance(conn, c["id"])
        last = conn.execute(
            "SELECT MAX(day) d FROM ("
            " SELECT day FROM sales WHERE customer_id=?"
            " UNION ALL SELECT day FROM debt_payments WHERE customer_id=?"
            " UNION ALL SELECT r.day FROM returns r JOIN sales s"
            "  ON s.id=r.sale_id WHERE s.customer_id=?)",
            (c["id"], c["id"], c["id"])).fetchone()["d"]
        oldest = _oldest_unpaid_day(conn, c["id"]) if balance > 0 else None
        age = None
        if oldest:
            try:
                age = (today - date.fromisoformat(oldest)).days
            except ValueError:
                age = None
        out.append({**dict(c), "balance": balance, "last_movement": last,
                    "oldest_unpaid_day": oldest, "oldest_age_days": age,
                    "over_limit": bool(c["credit_limit"] is not None
                                       and balance > c["credit_limit"])})
    out.sort(key=lambda d: (-d["balance"], d["name"]))
    return out


def old_debts(conn):
    """Customers whose oldest unpaid invoice passed the alert age."""
    limit_days = debt_alert_days(conn)
    return [d for d in list_debts(conn)
            if d["balance"] > 0 and (d["oldest_age_days"] or 0) >= limit_days]


def record_debt_payment(conn, customer_id, amount, method="كاش", note="",
                        username="admin"):
    """Collect a repayment: lowers the debt, hits treasury + audit."""
    cust = conn.execute("SELECT * FROM customers WHERE id=?",
                        (customer_id,)).fetchone()
    if cust is None or cust["is_walkin"]:
        raise ValueError("السداد لازم يكون على عميل مسجل")
    if method not in PAYMENT_METHODS:
        raise ValueError(f"طريقة دفع غير معروفة: {method}")
    if amount is None or amount <= 0:
        raise ValueError("مبلغ السداد لازم يكون أكبر من صفر")
    amount = round(float(amount), 2)
    balance = customer_balance(conn, customer_id)
    if balance <= 0:
        raise ValueError(f"{cust['name']} ما عليهوش مديونية")
    if amount > balance:
        raise ValueError(
            f"مبلغ السداد أكبر من المديونية ({balance:,.0f}). "
            "اكتب مبلغ السداد الصح.")
    day = date.today().isoformat()
    cur = conn.execute(
        "INSERT INTO debt_payments(customer_id,day,amount,method,note,username)"
        " VALUES(?,?,?,?,?,?)",
        (customer_id, day, amount, method, note or "", username))
    payment_id = cur.lastrowid
    conn.execute(
        "INSERT INTO treasury_movements(day,kind,amount,method,ref_type,"
        "ref_id,username,note) VALUES(?,?,?,?,?,?,?,?)",
        (day, "debt_payment", amount, method, "debt_payment", payment_id,
         username, f"سداد من {cust['name']}" + (f" — {note}" if note else "")))
    conn.commit()
    audit(conn, username, "debt_payment",
          f"سداد {amount:.0f} {method} من {cust['name']}"
          f" — المتبقي {balance - amount:.0f}"
          + (f" — {note}" if note else ""))
    return payment_id, round(balance - amount, 2)


def customer_statement(conn, customer_id):
    """Chronological ledger: invoices, till payments, returns, repayments,
    with a running balance (positive = customer owes the shop)."""
    cust = conn.execute("SELECT * FROM customers WHERE id=?",
                        (customer_id,)).fetchone()
    if cust is None:
        raise ValueError("العميل غير موجود")
    entries = []
    for s in conn.execute(
            "SELECT * FROM sales WHERE customer_id=?"
            " AND COALESCE(status,?)!=? ORDER BY day,id",
            (customer_id, SALE_ACTIVE, SALE_CANCELLED)):
        entries.append({"day": s["day"], "sort": (s["day"], 0, s["id"]),
                        "kind": "فاتورة", "ref": s["id"],
                        "desc": f"فاتورة رقم {s['id']}",
                        "debit": round(s["total"] or 0, 2), "credit": 0.0})
        for p in conn.execute(
                "SELECT * FROM sale_payments WHERE sale_id=? ORDER BY id",
                (s["id"],)):
            if p["amount"]:
                entries.append({
                    "day": s["day"], "sort": (s["day"], 1, p["id"]),
                    "kind": "دفع", "ref": s["id"],
                    "desc": f"دفع {p['method']} مع فاتورة {s['id']}",
                    "debit": 0.0, "credit": round(p["amount"], 2)})
    for r in conn.execute(
            "SELECT r.* FROM returns r JOIN sales s ON s.id=r.sale_id"
            " WHERE s.customer_id=? AND COALESCE(s.status,?)!=?"
            " ORDER BY r.day,r.id",
            (customer_id, SALE_ACTIVE, SALE_CANCELLED)):
        entries.append({"day": r["day"], "sort": (r["day"], 2, r["id"]),
                        "kind": "مرتجع", "ref": r["sale_id"],
                        "desc": f"مرتجع من فاتورة {r['sale_id']}",
                        "debit": 0.0, "credit": round(r["total"] or 0, 2)})
    for p in conn.execute(
            "SELECT * FROM debt_payments WHERE customer_id=? ORDER BY day,id",
            (customer_id,)):
        entries.append({"day": p["day"], "sort": (p["day"], 3, p["id"]),
                        "kind": "سداد", "ref": p["id"],
                        "desc": f"سداد {p['method']}"
                                + (f" — {p['note']}" if p["note"] else ""),
                        "debit": 0.0, "credit": round(p["amount"], 2)})
    entries.sort(key=lambda e: e["sort"])
    balance = 0.0
    for e in entries:
        balance = round(balance + e["debit"] - e["credit"], 2)
        e["balance"] = balance
        del e["sort"]
    return {"customer": dict(cust), "entries": entries,
            "balance": customer_balance(conn, customer_id),
            "currency": get_setting(conn, "currency", "ج.م") or "ج.م",
            "shop_name": get_setting(conn, "shop_name", "محلي") or "محلي"}


def list_parties(conn, table):
    if table not in ("customers", "suppliers"):
        raise ValueError("جدول غير معروف")
    return [dict(r) for r in conn.execute(
        f"SELECT * FROM {table} WHERE COALESCE(archived,0)=0 ORDER BY name")]


def dashboard(conn):
    today = date.today().isoformat()
    row = conn.execute(
        "SELECT COALESCE(SUM(total),0) t, COALESCE(SUM(profit),0) p, COUNT(*) c"
        " FROM sales WHERE day=? AND COALESCE(status,?)!=?",
        (today, SALE_ACTIVE, SALE_CANCELLED)).fetchone()
    ret = conn.execute(
        "SELECT COALESCE(SUM(total),0) t, COALESCE(SUM(profit),0) p"
        " FROM returns WHERE day=?", (today,)).fetchone()
    stock = conn.execute(
        "SELECT COALESCE(SUM(qty*cost),0) v, COUNT(*) c FROM products"
        " WHERE COALESCE(archived,0)=0").fetchone()
    week = []
    for i in range(6, -1, -1):
        day = (date.today() - timedelta(days=i)).isoformat()
        v = conn.execute(
            "SELECT COALESCE(SUM(total),0) t FROM sales WHERE day=?"
            " AND COALESCE(status,?)!=?",
            (day, SALE_ACTIVE, SALE_CANCELLED)).fetchone()["t"]
        r = conn.execute(
            "SELECT COALESCE(SUM(total),0) t FROM returns WHERE day=?",
            (day,)).fetchone()["t"]
        week.append((day, v - r))
    recent = [dict(r) for r in conn.execute(
        "SELECT s.*, c.name customer FROM sales s LEFT JOIN customers c"
        " ON c.id=s.customer_id ORDER BY s.id DESC LIMIT 8")]
    debts = list_debts(conn)
    owing = [d for d in debts if d["balance"] > 0]
    collected = conn.execute(
        "SELECT COALESCE(SUM(amount),0) t FROM debt_payments WHERE day=?",
        (today,)).fetchone()["t"]
    return {"today_total": row["t"] - ret["t"],
            "today_profit": row["p"] - ret["p"], "today_count": row["c"],
            "today_returns": ret["t"],
            "stock_value": stock["v"], "product_count": stock["c"],
            "week": week, "recent": recent, "low": low_stock(conn),
            "total_debt": round(sum(d["balance"] for d in owing), 2),
            "debt_customers": len(owing),
            "old_debts": old_debts(conn),
            "today_debt_collected": collected,
            "total_supplier_debt": round(sum(
                d["balance"] for d in list_supplier_debts(conn)
                if d["balance"] > 0), 2),
            "expiring": expiring_products(conn)}


def period_range(period, today=None):
    """(from, to) ISO dates for today/week/month; None = all time."""
    today = today or date.today()
    if period == "today":
        return today.isoformat(), today.isoformat()
    if period == "week":
        return (today - timedelta(days=6)).isoformat(), today.isoformat()
    if period == "month":
        return today.replace(day=1).isoformat(), today.isoformat()
    return None, None


def search_sales(conn, search="", page=1, page_size=25):
    """Invoice log with search (number/customer/date) and pagination.

    Returns (rows, total_count). Every invoice stays reachable, not
    just the last 100.
    """
    page = max(1, int(page)); page_size = max(1, min(200, int(page_size)))
    q = f"%{(search or '').strip()}%"
    where = ("WHERE (CAST(s.id AS TEXT) LIKE ? OR COALESCE(c.name,'') LIKE ?"
             " OR s.day LIKE ? OR COALESCE(s.cashier,'') LIKE ?)")
    total = conn.execute(
        "SELECT COUNT(*) c FROM sales s LEFT JOIN customers c"
        f" ON c.id=s.customer_id {where}", (q, q, q, q)).fetchone()["c"]
    rows = [dict(r) for r in conn.execute(
        "SELECT s.*, c.name customer,"
        " COALESCE((SELECT SUM(total) FROM returns r WHERE r.sale_id=s.id),0)"
        " AS returned_total FROM sales s LEFT JOIN customers c"
        f" ON c.id=s.customer_id {where} ORDER BY s.id DESC LIMIT ? OFFSET ?",
        (q, q, q, q, page_size, (page - 1) * page_size))]
    return rows, total


def reports(conn, date_from=None, date_to=None):
    """Net figures for a period: cancelled excluded, returns subtracted.

    date_from/date_to are ISO dates (inclusive); None = all time, so
    "profit this month" is answerable instead of only since install.
    """
    def rng(col):
        cond, args = [], []
        if date_from:
            cond.append(f"{col}>=?"); args.append(date_from)
        if date_to:
            cond.append(f"{col}<=?"); args.append(date_to)
        return (" AND " + " AND ".join(cond)) if cond else "", args
    s_rng, s_args = rng("day")
    totals = conn.execute(
        "SELECT COALESCE(SUM(total),0) t, COALESCE(SUM(profit),0) p,"
        " COALESCE(SUM(discount_amount),0) d, COUNT(*) c FROM sales"
        " WHERE COALESCE(status,?)!=?" + s_rng,
        (SALE_ACTIVE, SALE_CANCELLED, *s_args)).fetchone()
    ret = conn.execute(
        "SELECT COALESCE(SUM(total),0) t, COALESCE(SUM(profit),0) p,"
        " COUNT(*) c FROM returns WHERE 1=1" + s_rng, s_args).fetchone()
    cancelled = conn.execute(
        "SELECT COUNT(*) c FROM sales WHERE status=?" + s_rng,
        (SALE_CANCELLED, *s_args)).fetchone()["c"]
    sp_rng, sp_args = rng("s.day")
    dp_rng, dp_args = rng("day")
    by_payment = [dict(r) for r in conn.execute(
        "SELECT method AS payment, SUM(amount) t, COUNT(*) c FROM ("
        " SELECT p.method AS method, p.amount AS amount FROM sale_payments p"
        " JOIN sales s ON s.id=p.sale_id"
        " WHERE COALESCE(s.status,?)!=?" + sp_rng +
        " UNION ALL SELECT method, amount FROM debt_payments WHERE 1=1"
        + dp_rng + ") GROUP BY method ORDER BY t DESC",
        (SALE_ACTIVE, SALE_CANCELLED, *sp_args, *dp_args))]
    ri_rng, ri_args = rng("r.day")
    top = [dict(r) for r in conn.execute(
        "SELECT name, SUM(q) q, SUM(t) t FROM ("
        " SELECT i.name AS name, i.qty AS q, i.qty*i.price AS t"
        " FROM sale_items i JOIN sales s ON s.id=i.sale_id"
        " WHERE COALESCE(s.status,?)!=?" + sp_rng +
        " UNION ALL"
        " SELECT ri.name, -ri.qty, -ri.qty*ri.price FROM return_items ri"
        " JOIN returns r ON r.id=ri.return_id WHERE 1=1" + ri_rng +
        ") GROUP BY name HAVING q>0 ORDER BY q DESC LIMIT 10",
        (SALE_ACTIVE, SALE_CANCELLED, *sp_args, *ri_args))]
    sales, sales_total = search_sales(conn, "", 1, 25)
    returns = [dict(r) for r in conn.execute(
        "SELECT * FROM returns WHERE 1=1" + s_rng +
        " ORDER BY id DESC LIMIT 50", s_args)]
    purchases = [dict(r) for r in conn.execute(
        "SELECT p.*, s.name supplier FROM purchases p LEFT JOIN suppliers s"
        " ON s.id=p.supplier_id WHERE 1=1" + rng("p.day")[0] +
        " ORDER BY p.id DESC LIMIT 50", rng("p.day")[1])]
    return {"total": totals["t"] - ret["t"], "gross_total": totals["t"],
            "profit": totals["p"] - ret["p"], "count": totals["c"],
            "discount_total": totals["d"], "returns_total": ret["t"],
            "returns_count": ret["c"], "cancelled_count": cancelled,
            "by_payment": by_payment, "top": top, "sales": sales,
            "sales_total": sales_total,
            "returns": returns, "purchases": purchases,
            "date_from": date_from, "date_to": date_to,
            "total_debt": round(sum(d["balance"] for d in list_debts(conn)
                                    if d["balance"] > 0), 2),
            "debt_collected": conn.execute(
                "SELECT COALESCE(SUM(amount),0) t FROM debt_payments"
                " WHERE 1=1" + dp_rng, dp_args).fetchone()["t"],
            "total_supplier_debt": round(sum(
                d["balance"] for d in list_supplier_debts(conn)
                if d["balance"] > 0), 2),
            "supplier_paid": conn.execute(
                "SELECT COALESCE(SUM(amount),0) t FROM supplier_payments"
                " WHERE 1=1" + dp_rng, dp_args).fetchone()["t"],
            "tax_total": conn.execute(
                "SELECT COALESCE(SUM(tax_amount),0) t FROM sales"
                " WHERE COALESCE(status,?)!=?" + s_rng,
                (SALE_ACTIVE, SALE_CANCELLED, *s_args)).fetchone()["t"]}


def get_setting(conn, key, default=""):
    row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(conn, key, value):
    conn.execute("INSERT INTO settings(key,value) VALUES(?,?)"
                 " ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
    conn.commit()


BACKUP_KEEP = 30


def backup_folder(conn=None):
    """Chosen backup folder (flash/Drive) or the default backups dir."""
    if conn is not None:
        chosen = (get_setting(conn, "backup_folder", "") or "").strip()
        if chosen:
            return chosen
    return paths.backups_dir()


def backup(db_path=DB_PATH, conn=None, folder=None):
    """Timestamped backup: never overwrites the same day's earlier copy,
    keeps the newest BACKUP_KEEP copies in the folder."""
    folder = folder or backup_folder(conn)
    os.makedirs(folder, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")
    dest = os.path.join(folder, f"sistmawy-{stamp}.db")
    n = 1
    while os.path.exists(dest):
        n += 1
        dest = os.path.join(folder, f"sistmawy-{stamp}-{n}.db")
    shutil.copyfile(db_path, dest)
    copies = sorted(
        (os.path.join(folder, f) for f in os.listdir(folder)
         if f.startswith("sistmawy-") and f.endswith(".db")),
        key=os.path.getmtime, reverse=True)
    for old_copy in copies[BACKUP_KEEP:]:
        try:
            os.remove(old_copy)
        except OSError:
            pass
    if conn is not None:
        audit(conn, "backup", "backup_created", dest)
    return dest


def list_backups(conn=None, folder=None):
    folder = folder or backup_folder(conn)
    if not os.path.isdir(folder):
        return []
    out = []
    for f in os.listdir(folder):
        if f.startswith("sistmawy-") and f.endswith(".db"):
            path = os.path.join(folder, f)
            out.append({"path": path, "name": f,
                        "size": os.path.getsize(path),
                        "mtime": datetime.fromtimestamp(
                            os.path.getmtime(path)).isoformat(
                                timespec="seconds")})
    return sorted(out, key=lambda b: b["mtime"], reverse=True)


def _is_sistmawy_db(path):
    try:
        probe = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            tables = {r[0] for r in probe.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            ok = probe.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            probe.close()
    except sqlite3.Error:
        return False
    return ok == "ok" and {"users", "products", "sales"} <= tables


def restore_backup(backup_path, db_path=DB_PATH):
    """Restore a backup over the live database.

    Validates the file first and keeps a safety copy of the current
    database next to it, so a bad restore is itself recoverable.
    Caller must close any open connection to db_path first.
    Returns the safety-copy path.
    """
    if not os.path.exists(backup_path):
        raise ValueError("ملف النسخة الاحتياطية مش موجود")
    if not _is_sistmawy_db(backup_path):
        raise ValueError("الملف ده مش نسخة احتياطية سليمة من سيستماوي، "
                         "ما اتعملش أي تغيير على بياناتك")
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    safety = None
    if os.path.exists(db_path):
        folder = paths.backups_dir()
        os.makedirs(folder, exist_ok=True)
        stamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")
        safety = os.path.join(folder, f"sistmawy-before-restore-{stamp}.db")
        shutil.copyfile(db_path, safety)
    shutil.copyfile(backup_path, db_path)
    return safety


# ---------- Users (إدارة المستخدمين) ----------
def list_users(conn):
    return [dict(r) for r in conn.execute(
        "SELECT id,username,role,active,failed_attempts,locked_until"
        " FROM users ORDER BY role,username")]


def create_user(conn, username, password, role, actor="admin"):
    username = (username or "").strip()
    if len(username) < 3:
        raise ValueError("اسم المستخدم لازم 3 حروف على الأقل")
    if len(password or "") < 8:
        raise ValueError("كلمة المرور لازم 8 حروف على الأقل")
    if role not in ROLES:
        raise ValueError("اختار دور صحيح: مدير أو كاشير أو مخزن")
    if conn.execute("SELECT 1 FROM users WHERE username=?",
                    (username,)).fetchone():
        raise ValueError("اسم المستخدم ده موجود أصلًا. اختار اسم تاني.")
    cur = conn.execute(
        "INSERT INTO users(username,password_hash,role,active)"
        " VALUES(?,?,?,1)", (username, hash_pw(password), role))
    conn.commit()
    audit(conn, actor, "user_created", f"{username} ({role})")
    return cur.lastrowid


def _active_managers(conn, exclude_id=None):
    q = "SELECT COUNT(*) c FROM users WHERE role='مدير' AND COALESCE(active,1)=1"
    args = []
    if exclude_id:
        q += " AND id!=?"; args.append(exclude_id)
    return conn.execute(q, args).fetchone()["c"]


def set_user_active(conn, user_id, active, actor="admin"):
    row = conn.execute("SELECT * FROM users WHERE id=?",
                       (user_id,)).fetchone()
    if row is None:
        raise ValueError("المستخدم غير موجود")
    if not active and row["role"] == "مدير"             and _active_managers(conn, user_id) == 0:
        raise ValueError("ما ينفعش تعطل آخر مدير شغال، "
                         "المحل هيتقفل بره النظام")
    conn.execute("UPDATE users SET active=? WHERE id=?",
                 (1 if active else 0, user_id))
    conn.commit()
    audit(conn, actor, "user_activated" if active else "user_deactivated",
          row["username"])


def set_user_role(conn, user_id, role, actor="admin"):
    if role not in ROLES:
        raise ValueError("اختار دور صحيح: مدير أو كاشير أو مخزن")
    row = conn.execute("SELECT * FROM users WHERE id=?",
                       (user_id,)).fetchone()
    if row is None:
        raise ValueError("المستخدم غير موجود")
    if row["role"] == "مدير" and role != "مدير" and row["active"]             and _active_managers(conn, user_id) == 0:
        raise ValueError("ما ينفعش تنزل آخر مدير شغال من دوره")
    conn.execute("UPDATE users SET role=? WHERE id=?", (role, user_id))
    conn.commit()
    audit(conn, actor, "user_role_changed", f"{row['username']} -> {role}")


def admin_reset_password(conn, user_id, new_password, actor="admin"):
    """Manager resets a cashier's password (no old password needed)."""
    if len(new_password or "") < 8:
        raise ValueError("كلمة المرور لازم 8 حروف على الأقل")
    row = conn.execute("SELECT * FROM users WHERE id=?",
                       (user_id,)).fetchone()
    if row is None:
        raise ValueError("المستخدم غير موجود")
    conn.execute(
        "UPDATE users SET password_hash=?, failed_attempts=0,"
        " locked_until=NULL WHERE id=?", (hash_pw(new_password), user_id))
    conn.commit()
    audit(conn, actor, "password_reset_by_manager", row["username"])


# ---------- Day closing / drawer (تقفيل اليوم والخزنة) ----------
def day_summary(conn, day=None, opening_cash=0.0):
    """Expected drawer cash for a day: opening float + cash taken at the
    till (applied amounts, change already excluded) + cash debt
    collected - cash refunds on returns."""
    day = day or date.today().isoformat()
    cash_sales = conn.execute(
        "SELECT COALESCE(SUM(p.amount),0) t FROM sale_payments p"
        " JOIN sales s ON s.id=p.sale_id WHERE s.day=? AND p.method='كاش'"
        " AND COALESCE(s.status,?)!=?",
        (day, SALE_ACTIVE, SALE_CANCELLED)).fetchone()["t"]
    cash_debt = conn.execute(
        "SELECT COALESCE(SUM(amount),0) t FROM debt_payments"
        " WHERE day=? AND method='كاش'", (day,)).fetchone()["t"]
    cash_returns = conn.execute(
        "SELECT COALESCE(SUM(total),0) t FROM returns WHERE day=?",
        (day,)).fetchone()["t"]
    cash_supplier = conn.execute(
        "SELECT COALESCE(SUM(amount),0) t FROM supplier_payments"
        " WHERE day=? AND method='كاش'", (day,)).fetchone()["t"]
    sales = conn.execute(
        "SELECT COALESCE(SUM(total),0) t, COALESCE(SUM(profit),0) p,"
        " COUNT(*) c FROM sales WHERE day=? AND COALESCE(status,?)!=?",
        (day, SALE_ACTIVE, SALE_CANCELLED)).fetchone()
    by_method = [dict(r) for r in conn.execute(
        "SELECT method, SUM(amount) t FROM ("
        " SELECT p.method AS method, p.amount AS amount"
        " FROM sale_payments p JOIN sales s ON s.id=p.sale_id"
        " WHERE s.day=? AND COALESCE(s.status,?)!=?"
        " UNION ALL SELECT method, amount FROM debt_payments WHERE day=?)"
        " GROUP BY method ORDER BY t DESC",
        (day, SALE_ACTIVE, SALE_CANCELLED, day))]
    expected = round(float(opening_cash or 0) + cash_sales + cash_debt
                     - cash_returns - cash_supplier, 2)
    return {"day": day, "opening_cash": round(float(opening_cash or 0), 2),
            "cash_sales": round(cash_sales, 2),
            "cash_debt_collected": round(cash_debt, 2),
            "cash_returns": round(cash_returns, 2),
            "cash_supplier_paid": round(cash_supplier, 2),
            "expected_cash": expected,
            "sales_total": round(sales["t"] - cash_returns, 2),
            "profit": round(sales["p"], 2), "invoice_count": sales["c"],
            "by_method": by_method}


def close_day(conn, opening_cash, counted_cash, username="admin",
              day=None, note=""):
    """Count the drawer and record expected vs counted vs difference."""
    if counted_cash is None or float(counted_cash) < 0:
        raise ValueError("اكتب المبلغ اللي عديته في الدرج")
    if float(opening_cash or 0) < 0:
        raise ValueError("الرصيد الافتتاحي لا يمكن أن يكون سالبًا")
    summary = day_summary(conn, day, opening_cash)
    counted = round(float(counted_cash), 2)
    difference = round(counted - summary["expected_cash"], 2)
    conn.execute(
        "INSERT INTO day_closings(day,opening_cash,cash_sales,"
        "cash_debt_collected,cash_returns,cash_supplier_paid,expected_cash,"
        "counted_cash,difference,username,note)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?)"
        " ON CONFLICT(day) DO UPDATE SET opening_cash=excluded.opening_cash,"
        " cash_sales=excluded.cash_sales,"
        " cash_debt_collected=excluded.cash_debt_collected,"
        " cash_returns=excluded.cash_returns,"
        " cash_supplier_paid=excluded.cash_supplier_paid,"
        " expected_cash=excluded.expected_cash,"
        " counted_cash=excluded.counted_cash,"
        " difference=excluded.difference, username=excluded.username,"
        " note=excluded.note, created_at=CURRENT_TIMESTAMP",
        (summary["day"], summary["opening_cash"], summary["cash_sales"],
         summary["cash_debt_collected"], summary["cash_returns"],
         summary["cash_supplier_paid"], summary["expected_cash"], counted,
         difference, username,
         note or ""))
    conn.commit()
    audit(conn, username, "day_closed",
          f"{summary['day']} متوقع {summary['expected_cash']:.0f}"
          f" معدود {counted:.0f} فرق {difference:.0f}")
    return {**summary, "counted_cash": counted, "difference": difference}


def list_closings(conn, limit=30):
    return [dict(r) for r in conn.execute(
        "SELECT * FROM day_closings ORDER BY day DESC LIMIT ?", (limit,))]


def closing_text(result, currency="ج.م"):
    lines = [f"تقفيل يوم {result['day']}", "-" * 32,
             f"رصيد افتتاحي: {_fmt(result['opening_cash'])} {currency}",
             f"مبيعات كاش: {_fmt(result['cash_sales'])} {currency}",
             f"سداد آجل كاش: {_fmt(result['cash_debt_collected'])} {currency}",
             f"مرتجعات: -{_fmt(result['cash_returns'])} {currency}",
             f"مدفوع للموردين كاش: -{_fmt(result.get('cash_supplier_paid', 0))} {currency}",
             f"المتوقع في الدرج: {_fmt(result['expected_cash'])} {currency}"]
    if result.get("counted_cash") is not None:
        lines += [f"المعدود فعليًا: {_fmt(result['counted_cash'])} {currency}",
                  f"الفرق: {_fmt(result['difference'])} {currency}"]
    lines += [f"فواتير اليوم: {result['invoice_count']}",
              f"صافي مبيعات اليوم: {_fmt(result['sales_total'])} {currency}",
              "SISTMAWY"]
    return "\n".join(lines)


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
        "SELECT name, qty, price, COALESCE(unit,'قطعة') AS unit,"
        " COALESCE(discount_amount,0) AS discount_amount,"
        " qty*price-COALESCE(discount_amount,0) AS line_total"
        " FROM sale_items WHERE sale_id=? ORDER BY id", (sale_id,))]
    total = sale["total"] or 0
    paid = sale["paid"] if sale["paid"] is not None else total
    payments = [dict(r) for r in conn.execute(
        "SELECT method, amount, tendered FROM sale_payments"
        " WHERE sale_id=? ORDER BY id", (sale_id,))]
    # Receipt shows what the customer actually handed over per method
    # (tendered), not the part applied to the invoice; change is separate.
    payments = [{"method": p["method"],
                 "amount": p["tendered"] if p["tendered"] is not None
                 else p["amount"],
                 "applied": p["amount"]}
                for p in payments if p["amount"] or p["tendered"]]
    if not payments and paid:
        payments = [{"method": sale["payment"], "amount": paid,
                     "applied": min(paid, total)}]
    # Old sales (pre-v7) only stored applied amounts: the excess tendered
    # was capped off the last method, so put the change back on it.
    excess = round(paid - sum(p["amount"] for p in payments), 2)
    if excess > 0 and payments:
        payments[-1]["amount"] = round(payments[-1]["amount"] + excess, 2)
    if total - paid > 0:
        payments.append({"method": CREDIT_METHOD,
                         "amount": round(total - paid, 2)})
    return {
        "shop_name": get_setting(conn, "shop_name", "محلي") or "محلي",
        "shop_phone": get_setting(conn, "shop_phone", ""),
        "shop_address": get_setting(conn, "shop_address", ""),
        "currency": get_setting(conn, "currency", "ج.م") or "ج.م",
        "thanks": get_setting(conn, "receipt_thanks", DEFAULT_THANKS) or DEFAULT_THANKS,
        "sale_id": sale["id"], "day": sale["day"],
        "cashier": sale["cashier"] or "-", "customer": sale["customer"] or "عميل نقدي",
        "payment": sale["payment"], "payments": payments, "items": items,
        "status": sale["status"] or SALE_ACTIVE,
        "subtotal": sale["subtotal"] if sale["subtotal"] is not None else total,
        "discount_amount": sale["discount_amount"] or 0,
        "discount_type": sale["discount_type"] or "",
        "discount_value": sale["discount_value"] or 0,
        "tax_rate": sale["tax_rate"] or 0,
        "tax_amount": sale["tax_amount"] or 0,
        "tax_registration": get_setting(conn, "tax_registration", ""),
        "items_total": sum(i["line_total"] for i in items),
        "total": total, "paid": paid, "change": max(0.0, paid - total),
        "remaining": max(0.0, total - paid),
        "customer_id": sale["customer_id"],
        "customer_balance": (customer_balance(conn, sale["customer_id"])
                             if sale["customer_id"] else 0.0),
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
        lines.append(f"  {_fmt(i['qty'])} {i.get('unit') or 'قطعة'}"
                     f" × {_fmt(i['price'])} = {_fmt(i['line_total'])} {cur}")
        if i.get("discount_amount"):
            lines.append(f"  خصم صنف: -{_fmt(i['discount_amount'])} {cur}")
    if data.get("status") == SALE_CANCELLED:
        lines.append("*** فاتورة ملغاة ***")
    lines.append("-" * 32)
    if data.get("discount_amount"):
        lines.append(f"قبل الخصم: {_fmt(data['subtotal'])} {cur}")
        lines.append(f"الخصم: -{_fmt(data['discount_amount'])} {cur}")
    if data.get("tax_amount"):
        lines.append(f"قبل الضريبة: {_fmt(data['total'] - data['tax_amount'])} {cur}")
        lines.append(f"ضريبة القيمة المضافة {_fmt(data['tax_rate'])}%: "
                     f"{_fmt(data['tax_amount'])} {cur}")
        if data.get("tax_registration"):
            lines.append(f"رقم التسجيل الضريبي: {data['tax_registration']}")
    lines.append(f"الإجمالي: {_fmt(data['total'])} {cur}")
    for pay in data.get("payments", []):
        lines.append(f"دفع {pay['method']}: {_fmt(pay['amount'])} {cur}")
    lines.append(f"المدفوع: {_fmt(data['paid'])} {cur}")
    if data["change"] > 0:
        lines.append(f"الباقي: {_fmt(data['change'])} {cur}")
    if data["remaining"] > 0:
        lines.append(f"المتبقي آجل: {_fmt(data['remaining'])} {cur}")
        if data.get("customer_balance"):
            lines.append(
                f"إجمالي مديونية العميل: {_fmt(data['customer_balance'])} {cur}")
    lines += ["-" * 32, data["thanks"], "SISTMAWY"]
    return "\n".join(lines)


def _num(v):
    """Number isolated LTR so Arabic text never flips digits/separators."""
    text = v if isinstance(v, str) else _fmt(v)
    return f"<span dir='ltr' class='num'>{text}</span>"


def receipt_html(data, paper="80"):
    """RTL HTML for an 80mm thermal roll or a full A4 invoice page.

    Qt rich text ignores percentage column widths, so every column here
    has a fixed width in points that sums to the printable width
    (80mm roll with 3mm margins = ~200pt; A4 with 15mm margins = 510pt).
    On 80mm each item gets a full-width name row (wraps once at most for
    normal names) plus a detail row, instead of squeezing the name into
    a narrow column where it broke over 3 lines and the header clipped.
    Every number is bidi-isolated LTR so totals line up.
    """
    import html as _html
    e = _html.escape
    cur = e(data["currency"])
    a4 = paper == "A4"
    if a4:
        rows = "".join(
            f"<tr><td class='name'>{e(i['name'])}</td>"
            f"<td class='qty'>{_num(i['qty'])} {e(i.get('unit') or 'قطعة')}</td>"
            f"<td class='price'>{_num(i['price'])}</td>"
            f"<td class='line'>{_num(i['line_total'])}</td></tr>"
            for i in data["items"])
        items_table = (
            "<table class='items'>"
            "<tr class='head'><td class='name'>الصنف</td>"
            "<td class='qty'>الكمية</td><td class='price'>السعر</td>"
            "<td class='line'>الإجمالي</td></tr>" + rows + "</table>")
        meta = (
            "<table class='meta'>"
            f"<tr><td class='meta-r'>فاتورة رقم: <b>{_num(data['sale_id'])}</b></td>"
            f"<td class='meta-l'>التاريخ: {_num(data['day'])}</td></tr>"
            f"<tr><td class='meta-r'>العميل: {e(str(data['customer']))}</td>"
            f"<td class='meta-l'>الكاشير: {e(str(data['cashier']))}</td></tr>"
            "</table>")
    else:
        rows = "".join(
            f"<tr><td class='name' colspan='3'>{e(i['name'])}</td></tr>"
            f"<tr class='detail'><td class='qty'>عدد {_num(i['qty'])} {e(i.get('unit') or 'قطعة')}</td>"
            f"<td class='price'>سعر {_num(i['price'])}</td>"
            f"<td class='line'>إجمالي {_num(i['line_total'])}</td></tr>"
            for i in data["items"])
        items_table = "<table class='items'>" + rows + "</table>"
        meta = (
            f"<div>فاتورة رقم: <b>{_num(data['sale_id'])}</b>"
            f" &nbsp; التاريخ: {_num(data['day'])}</div>"
            f"<div>العميل: {e(str(data['customer']))}"
            f" &nbsp; الكاشير: {e(str(data['cashier']))}</div>")

    def money_row(label, value, bold=False, minus=False):
        sign = "-" if minus else ""
        cls = " class='total'" if bold else ""
        return (f"<tr{cls}><td class='label'>{label}</td>"
                f"<td class='value'>{sign}{_num(value)} {cur}</td></tr>")

    totals = ""
    if data.get("discount_amount"):
        totals += money_row("قبل الخصم", data["subtotal"])
        totals += money_row("الخصم", data["discount_amount"], minus=True)
    if data.get("tax_amount"):
        totals += money_row("قبل الضريبة",
                            data["total"] - data["tax_amount"])
        totals += money_row(
            f"ضريبة القيمة المضافة {_fmt(data['tax_rate'])}%",
            data["tax_amount"])
    totals += money_row("الإجمالي", data["total"], bold=True)
    for pay in data.get("payments", []):
        # amount = tendered (what the customer handed over); change below.
        totals += money_row(f"دفع {e(str(pay['method']))}", pay["amount"])
    totals += money_row("المدفوع", data["paid"])
    if data["change"] > 0:
        totals += money_row("الباقي", data["change"], bold=True)
    if data["remaining"] > 0:
        totals += money_row("المتبقي آجل", data["remaining"], bold=True)
        if data.get("customer_balance"):
            totals += money_row("إجمالي مديونية العميل",
                                data["customer_balance"], bold=True)
    cancelled_row = ("<div class='center'><b>*** فاتورة ملغاة ***</b></div>"
                     if data.get("status") == SALE_CANCELLED else "")
    contact = ""
    if data["shop_address"]:
        contact += f"<div>{e(data['shop_address'])}</div>"
    if data["shop_phone"]:
        contact += (f"<div>تليفون: <span dir='ltr' class='num'>"
                    f"{e(data['shop_phone'])}</span></div>")
    body_pt = 13 if a4 else 9.5
    shop_pt = 24 if a4 else 15
    total_pt = 18 if a4 else 12
    pad = "8px 4px" if a4 else "2px 1px"
    # Fixed point widths (Qt ignores % widths). Sums = printable width.
    if a4:
        table_w, name_w, qty_w, price_w, line_w = 500, 232, 58, 98, 112
        label_w, value_w, meta_w = 332, 168, 250
    else:
        table_w, name_w, qty_w, price_w, line_w = 200, 200, 44, 68, 88
        label_w, value_w, meta_w = 118, 82, 100
    return f"""<html dir="rtl"><head><meta charset="utf-8"><style>
body {{ font-family:'Cairo','Segoe UI',sans-serif; font-size:{body_pt}pt; color:#000; margin:0; }}
.center {{ text-align:center; }} .shop {{ font-size:{shop_pt}pt; font-weight:bold; }}
hr {{ border:none; border-top:1px dashed #000; margin:4px 0; }}
table {{ width:{table_w}pt; border-collapse:collapse; table-layout:fixed; }}
td {{ padding:{pad}; vertical-align:top; overflow-wrap:break-word; }}
.num {{ direction:ltr; unicode-bidi:isolate; white-space:nowrap; }}
tr.head td {{ font-weight:bold; white-space:nowrap; }}
td.name {{ {'width:%dpt; ' % name_w if a4 else ''}text-align:right; font-weight:bold; }}
td.qty {{ width:{qty_w}pt; text-align:center; white-space:nowrap; }}
td.price {{ width:{price_w}pt; text-align:left; white-space:nowrap; }}
td.line {{ width:{line_w}pt; text-align:left; font-weight:bold; white-space:nowrap; }}
tr.detail td {{ padding-bottom:5px; font-size:9pt; }}
table.totals td.label {{ width:{label_w}pt; text-align:right; }}
table.totals td.value {{ width:{value_w}pt; text-align:left; white-space:nowrap; }}
tr.total td {{ font-size:{total_pt}pt; font-weight:bold; }}
table.meta td {{ padding:2px 0; }}
table.meta td.meta-r {{ width:{meta_w}pt; text-align:right; }}
table.meta td.meta-l {{ width:{meta_w}pt; text-align:left; }}
</style></head><body>
<div class="center shop">{e(data['shop_name'])}</div>
<div class="center">{contact}</div><hr>
{meta}<hr>
{items_table}<hr>
{cancelled_row}
<table class="totals">{totals}</table><hr>
<div class="center">{e(data['thanks'])}</div>
<div class="center" style="font-size:8pt;">SISTMAWY</div>
</body></html>"""


# ---------- Debt repayment receipt + customer statement ----------
def repayment_data(conn, payment_id):
    p = conn.execute(
        "SELECT d.*, c.name customer FROM debt_payments d"
        " LEFT JOIN customers c ON c.id=d.customer_id WHERE d.id=?",
        (payment_id,)).fetchone()
    if p is None:
        raise ValueError("إيصال السداد غير موجود")
    return {
        "shop_name": get_setting(conn, "shop_name", "محلي") or "محلي",
        "shop_phone": get_setting(conn, "shop_phone", ""),
        "currency": get_setting(conn, "currency", "ج.م") or "ج.م",
        "payment_id": p["id"], "day": p["day"], "customer": p["customer"],
        "amount": p["amount"], "method": p["method"], "note": p["note"] or "",
        "username": p["username"] or "-",
        "balance_after": customer_balance(conn, p["customer_id"]),
    }


def repayment_text(data):
    cur = data["currency"]
    lines = [data["shop_name"], "إيصال سداد آجل", "-" * 32,
             f"رقم الإيصال: {data['payment_id']}",
             f"التاريخ: {data['day']}",
             f"العميل: {data['customer']}",
             f"المبلغ المسدد: {_fmt(data['amount'])} {cur}",
             f"طريقة الدفع: {data['method']}"]
    if data["note"]:
        lines.append(f"ملحوظة: {data['note']}")
    lines += [f"المتبقي على العميل: {_fmt(data['balance_after'])} {cur}",
              "-" * 32, "شكرًا، نورتونا", "SISTMAWY"]
    return "\n".join(lines)


def _doc_html(title, body):
    return f"""<html dir="rtl"><head><meta charset="utf-8"><style>
body {{ font-family:'Cairo','Segoe UI'; font-size:11pt; color:#000; }}
.center {{ text-align:center; }} .shop {{ font-size:16pt; font-weight:bold; }}
hr {{ border:none; border-top:1px dashed #000; }}
table {{ width:100%; border-collapse:collapse; }}
td {{ padding:2px 0; }} .total {{ font-size:13pt; font-weight:bold; }}
</style></head><body>{body}</body></html>"""


def repayment_html(data):
    import html as _html
    e = _html.escape
    cur = e(data["currency"])
    note = f"<div>ملحوظة: {e(data['note'])}</div>" if data["note"] else ""
    return _doc_html("إيصال سداد", f"""
<div class="center shop">{e(data['shop_name'])}</div>
<div class="center"><b>إيصال سداد آجل</b></div><hr>
<div>رقم الإيصال: <b>{data['payment_id']}</b></div>
<div>التاريخ: {e(str(data['day']))}</div>
<div>العميل: {e(str(data['customer']))}</div><hr>
<div class="total">المبلغ المسدد: {_fmt(data['amount'])} {cur}</div>
<div>طريقة الدفع: {e(str(data['method']))}</div>{note}
<div>المتبقي على العميل: <b>{_fmt(data['balance_after'])} {cur}</b></div><hr>
<div class="center">شكرًا، نورتونا</div>
<div class="center" style="font-size:8pt;">SISTMAWY</div>""")


def statement_text(stmt):
    cur = stmt["currency"]
    c = stmt["customer"]
    lines = [stmt["shop_name"], f"كشف حساب: {c['name']}", "-" * 32]
    for e in stmt["entries"]:
        amount = e["debit"] or e["credit"]
        sign = "+" if e["debit"] else "-"
        lines.append(f"{e['day']} {e['desc']}: {sign}{_fmt(amount)}"
                     f" | الرصيد {_fmt(e['balance'])} {cur}")
    lines += ["-" * 32,
              f"الرصيد المستحق: {_fmt(stmt['balance'])} {cur}", "SISTMAWY"]
    return "\n".join(lines)


def statement_html(stmt):
    import html as _html
    e = _html.escape
    cur = e(stmt["currency"])
    c = stmt["customer"]
    rows = "".join(
        f"<tr><td>{e(x['day'])}</td><td>{e(x['desc'])}</td>"
        f"<td align='center'>{_fmt(x['debit']) if x['debit'] else '-'}</td>"
        f"<td align='center'>{_fmt(x['credit']) if x['credit'] else '-'}</td>"
        f"<td align='left'>{_fmt(x['balance'])}</td></tr>"
        for x in stmt["entries"])
    phone = f"<div>موبايل: {e(c['phone'])}</div>" if c.get("phone") else ""
    return _doc_html("كشف حساب", f"""
<div class="center shop">{e(stmt['shop_name'])}</div>
<div class="center"><b>كشف حساب عميل</b></div><hr>
<div>العميل: <b>{e(c['name'])}</b></div>{phone}<hr>
<table><tr><td><b>اليوم</b></td><td><b>الحركة</b></td>
<td align='center'><b>عليه</b></td><td align='center'><b>له</b></td>
<td align='left'><b>الرصيد</b></td></tr>{rows}</table><hr>
<div class="total">الرصيد المستحق: {_fmt(stmt['balance'])} {cur}</div>
<div class="center" style="font-size:8pt;">SISTMAWY</div>""")


# ---------- Product import (Excel .xlsx / CSV, stdlib only) ----------
# No openpyxl on the shop PC and no downloads allowed, so .xlsx is read
# with zipfile + XML from the standard library. A .xlsx file is a zip of
# XML parts; we read the first sheet and its shared strings.
IMPORT_HEADERS = {
    "name": ("الاسم", "اسم المنتج", "المنتج", "name", "product"),
    "category": ("القسم", "التصنيف", "category"),
    "size": ("المقاس", "size"),
    "color": ("اللون", "color"),
    "barcode": ("الباركود", "barcode", "الكود"),
    "cost": ("التكلفة", "سعر الشراء", "cost"),
    "price": ("سعر البيع", "السعر", "price"),
    "qty": ("الكمية", "qty", "quantity", "المخزون"),
    "min_qty": ("حد التنبيه", "min_qty"),
    "expiry_date": ("تاريخ انتهاء الصلاحية", "تاريخ الصلاحية", "الصلاحية",
                    "expiry_date", "expiry"),
    "unit": ("الوحدة", "unit"),
    "wholesale_price": ("سعر الجملة", "wholesale_price", "wholesale"),
}
IMPORT_TEMPLATE_CSV = (
    "الاسم,القسم,المقاس,اللون,الباركود,التكلفة,سعر البيع,سعر الجملة,الكمية,"
    "الوحدة,حد التنبيه,تاريخ انتهاء الصلاحية\n"
    "تيشيرت قطن,ملابس,L,أسود,1001,180,350,300,24,قطعة,5,\n"
    "لبن كامل الدسم,ألبان,1 لتر,-,6221001,28,40,35,50,لتر,10,2027-01-15\n"
    "جبنة قريش,ألبان,-,-,6221002,90,140,120,12.5,كيلو,2,\n")


def _xlsx_rows(path):
    import re
    import zipfile
    import xml.etree.ElementTree as ET
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
          "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        shared = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", ns):
                shared.append("".join(t.text or ""
                                      for t in si.iterfind(".//m:t", ns)))
        sheets = sorted(n for n in names
                        if re.match(r"xl/worksheets/sheet\d+\.xml$", n))
        if not sheets:
            raise ValueError("ملف الإكسل مفيهوش ورقة بيانات")
        root = ET.fromstring(z.read(sheets[0]))
    rows = []
    for row in root.iterfind(".//m:row", ns):
        cells = {}
        for c in row.findall("m:c", ns):
            ref = c.get("r", "")
            col = 0
            for ch in ref:
                if ch.isalpha():
                    col = col * 26 + (ord(ch.upper()) - 64)
                else:
                    break
            kind = c.get("t")
            if kind == "inlineStr":
                value = "".join(t.text or ""
                                for t in c.iterfind(".//m:t", ns))
            else:
                v = c.find("m:v", ns)
                value = v.text if v is not None else ""
                if kind == "s" and value not in (None, ""):
                    try:
                        value = shared[int(float(value))]
                    except (ValueError, IndexError):
                        value = ""
            cells[col - 1] = value if value is not None else ""
        if cells:
            rows.append([cells.get(i, "") for i in range(max(cells) + 1)])
    return rows


def _csv_rows(path):
    import csv
    with open(path, encoding="utf-8-sig", newline="") as f:
        sample = f.read(4096)
        f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        return [row for row in csv.reader(f, dialect)]


def _excel_date(value):
    """Excel serial date -> ISO date; pass ISO strings through."""
    value = str(value).strip()
    try:
        serial = float(value)
    except ValueError:
        return value
    if 20000 < serial < 80000:  # plausible Excel date serial
        return (date(1899, 12, 30) + timedelta(days=int(serial))).isoformat()
    return value


def parse_product_import(path):
    """Read an .xlsx/.csv product file. Returns (rows, errors).

    rows are dicts ready for import_products; errors are Arabic strings
    naming the file row, so the preview can show them before saving.
    Nothing is written to the database here.
    """
    ext = os.path.splitext(path)[1].lower()
    if ext == ".xlsx":
        raw = _xlsx_rows(path)
    elif ext in (".csv", ".txt"):
        raw = _csv_rows(path)
    else:
        raise ValueError("الملف لازم يكون Excel بصيغة xlsx أو CSV")
    raw = [r for r in raw if any(str(c).strip() for c in r)]
    if not raw:
        raise ValueError("الملف فاضي")
    header = [str(c).strip().lower() for c in raw[0]]
    col = {}
    for field, aliases in IMPORT_HEADERS.items():
        for i, h in enumerate(header):
            if h in [a.lower() for a in aliases]:
                col[field] = i
                break
    if "name" not in col:
        raise ValueError(
            "أول صف لازم يكون عناوين الأعمدة وفيه عمود «الاسم». "
            "استخدم القالب الجاهز من صفحة المنتجات.")
    rows, errors = [], []
    for n, raw_row in enumerate(raw[1:], start=2):
        def get(field):
            i = col.get(field)
            return str(raw_row[i]).strip() if i is not None and i < len(raw_row) else ""
        if not any(get(f) for f in col):
            continue
        name = get("name")
        if not name:
            errors.append(f"صف {n}: الاسم فاضي، اتخطى")
            continue
        try:
            cost = float(get("cost") or 0)
            price = float(get("price") or 0)
            qty = float(get("qty") or 0)
            min_qty = float(get("min_qty") or 5)
            wholesale = get("wholesale_price")
            wholesale = float(wholesale) if wholesale else None
            if cost < 0 or price <= 0 or qty < 0:
                raise ValueError
            if wholesale is not None and wholesale <= 0:
                raise ValueError
        except ValueError:
            errors.append(f"صف {n} ({name}): السعر لازم يكون أكبر من صفر والتكلفة والكمية مش سالبة، اتخطى")
            continue
        unit = get("unit") or "قطعة"
        if unit not in UNITS:
            errors.append(f"صف {n} ({name}): وحدة «{unit}» غير معروفة، اتخطى")
            continue
        expiry = get("expiry_date")
        try:
            expiry = _clean_expiry(_excel_date(expiry)) if expiry else None
        except ValueError:
            errors.append(f"صف {n} ({name}): تاريخ الصلاحية مش مفهوم، اتخطى")
            continue
        barcode = get("barcode")
        if barcode.endswith(".0"):
            barcode = barcode[:-2]
        rows.append({"name": name, "category": get("category"),
                     "size": get("size"), "color": get("color"),
                     "barcode": barcode or None, "cost": cost,
                     "price": price, "qty": qty, "min_qty": min_qty,
                     "expiry_date": expiry, "unit": unit,
                     "wholesale_price": wholesale, "_row": n})
    return rows, errors


def import_products(conn, rows, username="admin"):
    """Insert parsed rows; a known barcode updates that product instead
    of duplicating it. Returns (added, updated, errors)."""
    added = updated = 0
    errors = []
    for r in rows:
        try:
            existing = None
            if r.get("barcode"):
                existing = conn.execute(
                    "SELECT id FROM products WHERE barcode=?",
                    (r["barcode"],)).fetchone()
            if existing:
                conn.execute(
                    "UPDATE products SET name=?,category=?,size=?,color=?,"
                    "cost=?,price=?,qty=?,min_qty=?,expiry_date=?,unit=?,"
                    "wholesale_price=?,archived=0 WHERE id=?",
                    (r["name"], r["category"], r["size"], r["color"],
                     r["cost"], r["price"], r["qty"], r["min_qty"],
                     r["expiry_date"], r.get("unit") or "قطعة",
                     r.get("wholesale_price"), existing["id"]))
                updated += 1
            else:
                conn.execute(
                    "INSERT INTO products(name,category,size,color,barcode,"
                    "cost,price,qty,min_qty,expiry_date,unit,wholesale_price)"
                    " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (r["name"], r["category"], r["size"], r["color"],
                     r["barcode"], r["cost"], r["price"], r["qty"],
                     r["min_qty"], r["expiry_date"],
                     r.get("unit") or "قطعة", r.get("wholesale_price")))
                added += 1
        except Exception as e:
            errors.append(f"صف {r.get('_row', '?')} ({r['name']}): "
                          f"{friendly_error(e)}")
    conn.commit()
    audit(conn, username, "import_products",
          f"أضاف {added} وحدّث {updated} وأخطاء {len(errors)}")
    return added, updated, errors


# ---------- Export (Excel .xlsx / CSV, stdlib only) ----------
def _export_rows(conn, kind, date_from=None, date_to=None):
    """(headers, rows) for the accountant: sales/products/debts."""
    if kind == "products":
        headers = ["الاسم", "القسم", "المقاس", "اللون", "الباركود",
                   "التكلفة", "سعر البيع", "سعر الجملة", "الكمية",
                   "الوحدة", "حد التنبيه", "تاريخ انتهاء الصلاحية"]
        rows = [[p["name"], p["category"], p["size"], p["color"],
                 p["barcode"] or "", p["cost"], p["price"],
                 p["wholesale_price"] or "", p["qty"],
                 p["unit"] or "قطعة", p["min_qty"],
                 p["expiry_date"] or ""]
                for p in list_products(conn)]
    elif kind == "sales":
        headers = ["رقم الفاتورة", "اليوم", "العميل", "الكاشير", "الدفع",
                   "قبل الخصم", "الخصم", "الضريبة", "الإجمالي",
                   "المدفوع", "الربح", "الحالة"]
        cond, args = [], []
        if date_from:
            cond.append("s.day>=?"); args.append(date_from)
        if date_to:
            cond.append("s.day<=?"); args.append(date_to)
        where = (" WHERE " + " AND ".join(cond)) if cond else ""
        rows = [[r["id"], r["day"], r["customer"] or "", r["cashier"],
                 r["payment"], r["subtotal"], r["discount_amount"] or 0,
                 r["tax_amount"] or 0, r["total"], r["paid"],
                 r["profit"], r["status"] or SALE_ACTIVE]
                for r in conn.execute(
                    "SELECT s.*, c.name customer FROM sales s"
                    " LEFT JOIN customers c ON c.id=s.customer_id"
                    + where + " ORDER BY s.id", args)]
    elif kind == "customer_debts":
        headers = ["العميل", "الموبايل", "المديونية", "حد الائتمان",
                   "آخر حركة", "أقدم دين (يوم)"]
        rows = [[d["name"], d["phone"] or "", d["balance"],
                 d["credit_limit"] if d["credit_limit"] is not None else "",
                 d["last_movement"] or "",
                 d["oldest_age_days"] if d["oldest_age_days"] is not None
                 else ""]
                for d in list_debts(conn) if d["balance"] > 0]
    elif kind == "supplier_debts":
        headers = ["المورد", "الموبايل", "اللي علينا", "آخر حركة",
                   "أقدم دين (يوم)"]
        rows = [[d["name"], d["phone"] or "", d["balance"],
                 d["last_movement"] or "",
                 d["oldest_age_days"] if d["oldest_age_days"] is not None
                 else ""]
                for d in list_supplier_debts(conn) if d["balance"] > 0]
    else:
        raise ValueError("نوع تصدير غير معروف")
    return headers, rows


def _write_xlsx(path, headers, rows):
    """Minimal .xlsx writer (zip + inline strings), no dependencies."""
    import html as _html
    import zipfile

    def cell(ref, value):
        if isinstance(value, (int, float)):
            return f'<c r="{ref}"><v>{value}</v></c>'
        return (f'<c r="{ref}" t="inlineStr"><is><t>'
                f'{_html.escape(str(value))}</t></is></c>')

    def col_name(i):
        name = ""
        i += 1
        while i:
            i, rem = divmod(i - 1, 26)
            name = chr(65 + rem) + name
        return name

    sheet_rows = []
    for r, row in enumerate([headers] + rows, start=1):
        cells = "".join(cell(f"{col_name(c)}{r}", v)
                        for c, v in enumerate(row))
        sheet_rows.append(f'<row r="{r}">{cells}</row>')
    sheet = ('<?xml version="1.0" encoding="UTF-8"?>'
             '<worksheet xmlns="http://schemas.openxmlformats.org/'
             'spreadsheetml/2006/main"><sheetData>'
             + "".join(sheet_rows) + "</sheetData></worksheet>")
    workbook = ('<?xml version="1.0" encoding="UTF-8"?>'
                '<workbook xmlns="http://schemas.openxmlformats.org/'
                'spreadsheetml/2006/main" xmlns:r="http://schemas.'
                'openxmlformats.org/officeDocument/2006/relationships">'
                '<sheets><sheet name="SISTMAWY" sheetId="1" r:id="rId1"/>'
                "</sheets></workbook>")
    rels = ('<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/'
            'package/2006/relationships"><Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/'
            'relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>")
    wb_rels = ('<?xml version="1.0" encoding="UTF-8"?>'
               '<Relationships xmlns="http://schemas.openxmlformats.org/'
               'package/2006/relationships"><Relationship Id="rId1" '
               'Type="http://schemas.openxmlformats.org/officeDocument/'
               '2006/relationships/worksheet" '
               'Target="worksheets/sheet1.xml"/></Relationships>')
    content_types = ('<?xml version="1.0" encoding="UTF-8"?>'
                     '<Types xmlns="http://schemas.openxmlformats.org/'
                     'package/2006/content-types">'
                     '<Default Extension="rels" ContentType="application/'
                     'vnd.openxmlformats-package.relationships+xml"/>'
                     '<Default Extension="xml" ContentType="application/xml"/>'
                     '<Override PartName="/xl/workbook.xml" ContentType='
                     '"application/vnd.openxmlformats-officedocument.'
                     'spreadsheetml.sheet.main+xml"/>'
                     '<Override PartName="/xl/worksheets/sheet1.xml" '
                     'ContentType="application/vnd.openxmlformats-'
                     'officedocument.spreadsheetml.worksheet+xml"/></Types>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", rels)
        z.writestr("xl/workbook.xml", workbook)
        z.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        z.writestr("xl/worksheets/sheet1.xml", sheet)


def export_data(conn, kind, path, date_from=None, date_to=None,
                username="admin"):
    """Export sales/products/debts to .xlsx or .csv for the accountant."""
    from . import license as _license
    status = _license.license_status(conn)
    if not _license.feature_allowed(status, "export"):
        raise ValueError("التصدير للإكسل من مميزات الباقة الاحترافية")
    headers, rows = _export_rows(conn, kind, date_from, date_to)
    ext = os.path.splitext(path)[1].lower()
    if ext == ".xlsx":
        _write_xlsx(path, headers, rows)
    elif ext == ".csv":
        import csv
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(headers)
            writer.writerows(rows)
    else:
        raise ValueError("التصدير لازم يكون xlsx أو csv")
    audit(conn, username, "export", f"{kind} -> {path} ({len(rows)} صف)")
    return len(rows)


# ---------- Barcode labels (Code 39) ----------
_CODE39 = {
    "0": "nnnwwnwnn", "1": "wnnwnnnnw", "2": "nnwwnnnnw", "3": "wnwwnnnnn",
    "4": "nnnwwnnnw", "5": "wnnwwnnnn", "6": "nnwwwnnnn", "7": "nnnwnnwnw",
    "8": "wnnwnnwnn", "9": "nnwwnnwnn", "A": "wnnnnwnnw", "B": "nnwnnwnnw",
    "C": "wnwnnwnnn", "D": "nnnnwwnnw", "E": "wnnnwwnnn", "F": "nnwnwwnnn",
    "G": "nnnnnwwnw", "H": "wnnnnwwnn", "I": "nnwnnwwnn", "J": "nnnnwwwnn",
    "K": "wnnnnnnww", "L": "nnwnnnnww", "M": "wnwnnnnwn", "N": "nnnnwnnww",
    "O": "wnnnwnnwn", "P": "nnwnwnnwn", "Q": "nnnnnnwww", "R": "wnnnnnwwn",
    "S": "nnwnnnwwn", "T": "nnnnwnwwn", "U": "wwnnnnnnw", "V": "nwwnnnnnw",
    "W": "wwwnnnnnn", "X": "nwnnwnnnw", "Y": "wwnnwnnnn", "Z": "nwwnwnnnn",
    "-": "nwnnnnwnw", ".": "wwnnnnwnn", " ": "nwwnnnwnn", "*": "nwnnwnwnn",
}


def barcode_bars(code):
    """Code 39 bar widths as [(is_bar, width_units)] incl. start/stop."""
    code = (code or "").strip().upper()
    if not code or any(ch not in _CODE39 for ch in code):
        raise ValueError(
            "الباركود للملصق لازم يكون أرقام أو حروف إنجليزية أو - أو .")
    bars = []
    for ch in "*" + code + "*":
        for i, w in enumerate(_CODE39[ch]):
            bars.append((i % 2 == 0, 3 if w == "w" else 1))
        bars.append((False, 1))
    return bars


def label_html(conn, product, copies=1, show_price=True):
    """Printable barcode labels: shop, name, price, bars, code."""
    import html as _html
    e = _html.escape
    code = (product.get("barcode") or "").strip()
    if not code:
        raise ValueError("المنتج ده ملوش باركود. ضيف باركود الأول "
                         "عشان تطبع ملصق.")
    bars = "".join(
        f"<span style='display:inline-block;height:38px;"
        f"width:{width * 2}px;background:{'#000' if is_bar else '#fff'}'>"
        "</span>" for is_bar, width in barcode_bars(code))
    currency = get_setting(conn, "currency", "ج.م") or "ج.م"
    shop = e(get_setting(conn, "shop_name", "محلي") or "محلي")
    price = (f"<div style='font-weight:bold;font-size:13pt'>"
             f"{_fmt(product['price'])} {e(currency)}</div>"
             if show_price else "")
    one = (f"<div style='display:inline-block;text-align:center;"
           f"border:1px solid #ccc;padding:6px 10px;margin:4px;"
           f"font-family:Cairo,Segoe UI,sans-serif'>"
           f"<div style='font-size:9pt'>{shop}</div>"
           f"<div style='font-weight:bold'>{e(product['name'])}</div>"
           f"{price}<div dir='ltr'>{bars}</div>"
           f"<div dir='ltr' style='letter-spacing:2px'>{e(code)}</div></div>")
    return ("<html dir='rtl'><head><meta charset='utf-8'></head><body>"
            + one * max(1, int(copies)) + "</body></html>")


# ---------- Update check (only when the user asks) ----------
UPDATE_REPO = "yossefsamy0/sistmawy"


def check_update(conn, opener=None):
    """Ask GitHub Releases if a newer build exists. User-triggered only,
    so an offline shop is never disturbed. Returns dict with
    available/tag/url or raises ValueError in Arabic."""
    import json as _json
    import urllib.request
    url = f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest"
    request = urllib.request.Request(
        url, headers={"Accept": "application/vnd.github+json",
                      "User-Agent": "SISTMAWY"})
    try:
        if opener is None:
            with urllib.request.urlopen(request, timeout=10) as resp:
                data = _json.loads(resp.read().decode("utf-8"))
        else:
            data = opener(url)
    except Exception:
        raise ValueError("مش قادر أوصل لGitHub دلوقتي. اتأكد من النت "
                         "وحاول تاني، البرنامج شغال عادي من غير تحديث.")
    tag = data.get("tag_name", "")
    current = get_setting(conn, "installed_release_tag", "")
    return {"available": bool(tag) and tag != current, "tag": tag,
            "name": data.get("name", tag),
            "url": data.get("html_url",
                            f"https://github.com/{UPDATE_REPO}/releases"),
            "current": current or paths.APP_VERSION}
