import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import core

def fresh():
    return core.init_db(os.path.join(tempfile.mkdtemp(), "t.db"))

def test_login_and_lockout():
    conn = fresh()
    assert core.login(conn, "admin", "admin123")["role"] == "مدير"
    for _ in range(5):
        result = core.login(conn, "cashier", "wrong")
    assert result == "locked"
    assert core.login(conn, "cashier", "1234") == "locked"

def test_sale_deducts_stock():
    conn = fresh()
    before = core.list_products(conn)[0]["qty"]
    pid = core.list_products(conn)[0]["id"]
    _, total = core.make_sale(conn, [(pid, 2)], "كاش")
    assert total > 0
    assert [p for p in core.list_products(conn) if p["id"] == pid][0]["qty"] == before - 2

def test_permissions():
    assert core.can("مدير", "reports")
    assert not core.can("كاشير", "reports")
    assert core.can("كاشير", "pos")

def test_fresh_install_needs_setup_and_wizard_empty_start():
    path = os.path.join(tempfile.mkdtemp(), "t.db")
    conn = core.init_db(path, seed=False)
    assert core.needs_setup(conn)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == core.SCHEMA_VERSION
    core.complete_setup(conn, "محل النور", "ملابس", "ج.م", "youssef",
                        "secret123", demo_data=False)
    assert not core.needs_setup(conn)
    assert core.login(conn, "youssef", "secret123")["role"] == "مدير"
    assert core.list_products(conn) == []
    assert [c["name"] for c in core.list_parties(conn, "customers")] == ["عميل نقدي"]
    assert core.get_setting(conn, "shop_name") == "محل النور"

def test_wizard_demo_data_and_validation():
    conn = core.init_db(os.path.join(tempfile.mkdtemp(), "t.db"), seed=False)
    for bad in [("", "ملابس", "ج.م", "admin", "secret123"),
                ("محل", "ملابس", "ج.م", "admin", "short")]:
        try:
            core.complete_setup(conn, *bad)
            raise AssertionError("should reject")
        except ValueError:
            pass
    core.complete_setup(conn, "محل تجريبي", "عام", "ج.م", "admin",
                        "secret123", demo_data=True)
    assert len(core.list_products(conn)) > 0

def test_migration_from_v1_preserves_data_and_backs_up():
    import sqlite3
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "data", "sistmawy.db")
    os.makedirs(os.path.dirname(path))
    old = sqlite3.connect(path)
    old.executescript("""
    CREATE TABLE users(id INTEGER PRIMARY KEY, username TEXT UNIQUE,
     password_hash TEXT, role TEXT, failed_attempts INTEGER DEFAULT 0,
     locked_until TEXT);
    CREATE TABLE products(id INTEGER PRIMARY KEY, name TEXT, category TEXT,
     size TEXT, color TEXT, barcode TEXT UNIQUE, cost REAL, price REAL,
     qty INTEGER, min_qty INTEGER DEFAULT 5);
    CREATE TABLE customers(id INTEGER PRIMARY KEY, name TEXT, phone TEXT, notes TEXT);
    CREATE TABLE suppliers(id INTEGER PRIMARY KEY, name TEXT, phone TEXT, notes TEXT);
    CREATE TABLE sales(id INTEGER PRIMARY KEY, day TEXT, customer_id INTEGER,
     payment TEXT, total REAL, profit REAL, cashier TEXT);
    CREATE TABLE sale_items(id INTEGER PRIMARY KEY, sale_id INTEGER,
     product_id INTEGER, name TEXT, qty INTEGER, price REAL, cost REAL);
    CREATE TABLE purchases(id INTEGER PRIMARY KEY, day TEXT, supplier_id INTEGER, total REAL);
    CREATE TABLE purchase_items(id INTEGER PRIMARY KEY, purchase_id INTEGER,
     product_id INTEGER, name TEXT, qty INTEGER, cost REAL);
    CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT);
    CREATE TABLE audit_log(id INTEGER PRIMARY KEY,
     ts TEXT DEFAULT CURRENT_TIMESTAMP, username TEXT, action TEXT, details TEXT);
    """)
    old.execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",
                ("admin", core.hash_pw("admin123"), "مدير"))
    old.execute("INSERT INTO products(name,category,size,color,barcode,cost,price,qty)"
                " VALUES('قديم','عام','-','-','9001',10,20,7)")
    old.commit(); old.close()
    conn = core.init_db(path, seed=False)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == core.SCHEMA_VERSION
    assert not core.needs_setup(conn)  # existing install: no forced wizard
    products = core.list_products(conn)
    assert len(products) == 1 and products[0]["name"] == "قديم"
    assert core.login(conn, "admin", "admin123")["role"] == "مدير"
    backups = os.listdir(os.path.join(folder, "backups"))
    assert any(b.startswith("before-migration") for b in backups), backups

def test_archive_hides_but_keeps_history():
    conn = fresh()
    pid = core.list_products(conn)[0]["id"]
    core.make_sale(conn, [(pid, 1)], "كاش")
    core.archive_product(conn, pid)
    assert pid not in [p["id"] for p in core.list_products(conn)]
    assert core.reports(conn)["count"] > 0  # history intact
    try:
        core.make_sale(conn, [(pid, 1)], "كاش")
        raise AssertionError("archived product must not sell")
    except ValueError:
        pass
    cid = [c for c in core.list_parties(conn, "customers")
           if c["name"] != "عميل نقدي"][0]["id"]
    core.archive_party(conn, "customers", cid)
    assert cid not in [c["id"] for c in core.list_parties(conn, "customers")]

def test_friendly_errors():
    import sqlite3
    conn = fresh()
    pid = core.list_products(conn)[0]
    try:
        core.add_product(conn, "مكرر", "عام", "-", "-", pid["barcode"], 1, 2, 1)
        raise AssertionError("duplicate barcode")
    except sqlite3.IntegrityError as e:
        assert "باركود" in core.friendly_error(e)
    assert "غير متوقع" in core.friendly_error(RuntimeError("boom"))
    assert core.friendly_error(ValueError("رسالة واضحة")) == "رسالة واضحة"
