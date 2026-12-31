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

def test_receipt_data_change_and_remaining():
    conn = fresh()
    core.set_setting(conn, "shop_name", "محل النور")
    core.set_setting(conn, "shop_phone", "01001234567")
    p = core.list_products(conn)[0]
    sid, total = core.make_sale(conn, [(p["id"], 2)], "كاش", paid=p["price"] * 2 + 100)
    d = core.receipt_data(conn, sid)
    assert d["shop_name"] == "محل النور" and d["shop_phone"] == "01001234567"
    assert d["total"] == p["price"] * 2
    assert d["change"] == 100 and d["remaining"] == 0
    assert d["items_total"] == d["total"]
    text = core.receipt_text(d)
    assert "محل النور" in text and "الباقي" in text and "شكرًا" in text
    html = core.receipt_html(d)
    assert 'dir="rtl"' in html and p["name"] in html
    # Underpaid on a registered customer: remaining shown as آجل.
    ahmed = [c for c in core.list_parties(conn, "customers")
             if c["name"] == "أحمد محمود"][0]
    sid2, total2 = core.make_sale(conn, [(p["id"], 1)], "كاش",
                                  customer_id=ahmed["id"], paid=10)
    d2 = core.receipt_data(conn, sid2)
    assert d2["remaining"] == total2 - 10 and d2["change"] == 0
    assert "المتبقي آجل" in core.receipt_text(d2)
    assert d2["customer_balance"] == total2 - 10
    # Default paid = total exactly.
    sid3, total3 = core.make_sale(conn, [(p["id"], 1)], "كارت")
    d3 = core.receipt_data(conn, sid3)
    assert d3["paid"] == total3 and d3["change"] == 0 and d3["remaining"] == 0


def test_receipt_unknown_sale_and_reprint_data():
    conn = fresh()
    try:
        core.receipt_data(conn, 999999)
        raise AssertionError("unknown sale must raise")
    except ValueError:
        pass
    # Reprint: an old demo sale from seed data renders too.
    old_id = core.reports(conn)["sales"][-1]["id"]
    d = core.receipt_data(conn, old_id)
    assert d["items"] and d["paid"] == d["total"]

def test_migration_v2_to_v3_paid_backfilled():
    conn = fresh()
    assert conn.execute("PRAGMA user_version").fetchone()[0] == core.SCHEMA_VERSION
    rows = conn.execute("SELECT total, paid FROM sales").fetchall()
    assert rows and all(r["paid"] == r["total"] for r in rows)

def test_discount_percent_amount_and_limits():
    conn = fresh()
    p = core.list_products(conn)[0]
    sid, total = core.make_sale(conn, [(p["id"], 2)], "كاش",
                                discount_type="percent", discount_value=10)
    assert total == round(p["price"] * 2 * 0.9, 2)
    d = core.receipt_data(conn, sid)
    assert d["discount_amount"] == round(p["price"] * 2 * 0.1, 2)
    assert "الخصم" in core.receipt_text(d) and "الخصم" in core.receipt_html(d)
    sid2, total2 = core.make_sale(conn, [(p["id"], 1)], "كاش",
                                  discount_type="amount", discount_value=50)
    assert total2 == p["price"] - 50
    # Over the overall limit (default 20%) is refused even for a manager.
    try:
        core.make_sale(conn, [(p["id"], 1)], "كاش",
                       discount_type="percent", discount_value=30)
        raise AssertionError("over-limit discount must fail")
    except ValueError as e:
        assert "الحد الأقصى" in str(e)
    # Cashier limit is tighter (default 5%); raising it in settings works.
    try:
        core.make_sale(conn, [(p["id"], 1)], "كاش", role="كاشير",
                       discount_type="percent", discount_value=10)
        raise AssertionError("cashier over-limit discount must fail")
    except ValueError as e:
        assert "الكاشير" in str(e)
    core.set_setting(conn, "discount_cashier_max_percent", "15")
    core.make_sale(conn, [(p["id"], 1)], "كاش", role="كاشير",
                   discount_type="percent", discount_value=10)
    assert core.reports(conn)["discount_total"] > 0

def test_split_payment_change_and_remaining():
    conn = fresh()
    p = [x for x in core.list_products(conn) if x["barcode"] == "1001"][0]
    sid, total = core.make_sale(
        conn, [(p["id"], 2)], "كاش",
        payments=[("كاش", 400), ("كارت", 400)])
    assert total == 700
    d = core.receipt_data(conn, sid)
    assert d["paid"] == 800 and d["change"] == 100 and d["remaining"] == 0
    # Receipt shows tendered (what customer handed over), change separate;
    # applied (revenue) still caps at total.
    assert [(x["method"], x["amount"]) for x in d["payments"]] == \
        [("كاش", 400), ("كارت", 400)]
    assert [(x["method"], x["applied"]) for x in d["payments"]] == \
        [("كاش", 400), ("كارت", 300)]
    assert "دفع كارت" in core.receipt_text(d)
    by = {x["payment"]: x["t"] for x in core.reports(conn)["by_payment"]}
    assert by["كارت"] >= 300
    # Underpaid split on a registered customer leaves a debt balance.
    ahmed = [c for c in core.list_parties(conn, "customers")
             if c["name"] == "أحمد محمود"][0]
    sid2, total2 = core.make_sale(
        conn, [(p["id"], 1)], "كاش", customer_id=ahmed["id"],
        payments=[("كاش", 100), ("محفظة", 100)])
    d2 = core.receipt_data(conn, sid2)
    assert d2["remaining"] == total2 - 200 and d2["change"] == 0
    try:
        core.make_sale(conn, [(p["id"], 1)], "كاش",
                       payments=[("شيك", 100)])
        raise AssertionError("unknown method must fail")
    except ValueError:
        pass

def test_return_partial_full_restock_and_net_reports():
    conn = fresh()
    p = core.list_products(conn)[0]
    qty0 = p["qty"]
    sid, total = core.make_sale(conn, [(p["id"], 4)], "كاش",
                                discount_type="percent", discount_value=10)
    item = core.sale_items_of(conn, sid)[0]
    # Cashier cannot return.
    try:
        core.return_sale(conn, sid, [(item["id"], 1)], role="كاشير")
        raise AssertionError("cashier return must fail")
    except ValueError:
        pass
    gross_before = core.reports(conn)["gross_total"]
    rid, refund = core.return_sale(conn, sid, [(item["id"], 1)],
                                   username="admin", reason="مقاس غلط")
    assert refund == round(p["price"] * 0.9, 2)  # discount-proportional
    stock = [x for x in core.list_products(conn) if x["id"] == p["id"]][0]["qty"]
    assert stock == qty0 - 3
    r = core.reports(conn)
    assert r["gross_total"] == gross_before
    assert r["returns_total"] == refund and r["total"] == gross_before - refund
    # Returning more than left fails; full return of the rest works.
    try:
        core.return_sale(conn, sid, [(item["id"], 4)])
        raise AssertionError("over-return must fail")
    except ValueError:
        pass
    rid2, refund2 = core.return_sale(conn, sid)  # full remaining
    assert refund2 == round(p["price"] * 3 * 0.9, 2)
    stock = [x for x in core.list_products(conn) if x["id"] == p["id"]][0]["qty"]
    assert stock == qty0
    try:
        core.return_sale(conn, sid)
        raise AssertionError("nothing left to return")
    except ValueError:
        pass
    actions = [row["action"] for row in conn.execute(
        "SELECT action FROM audit_log WHERE action='return'")]
    assert len(actions) == 2

def test_cancel_sale_restock_audit_and_reports():
    conn = fresh()
    p = core.list_products(conn)[0]
    qty0 = p["qty"]
    sid, total = core.make_sale(conn, [(p["id"], 2)], "كاش")
    try:
        core.cancel_sale(conn, sid, role="كاشير")
        raise AssertionError("cashier cancel must fail")
    except ValueError:
        pass
    net_before = core.reports(conn)["total"]
    core.cancel_sale(conn, sid, username="admin", reason="غلطة كاشير")
    stock = [x for x in core.list_products(conn) if x["id"] == p["id"]][0]["qty"]
    assert stock == qty0
    r = core.reports(conn)
    assert r["total"] == net_before - total and r["cancelled_count"] == 1
    assert core.receipt_data(conn, sid)["status"] == core.SALE_CANCELLED
    assert "ملغاة" in core.receipt_text(core.receipt_data(conn, sid))
    for fn in (lambda: core.cancel_sale(conn, sid),
               lambda: core.return_sale(conn, sid)):
        try:
            fn(); raise AssertionError("cancelled sale is closed")
        except ValueError:
            pass
    assert conn.execute(
        "SELECT COUNT(*) c FROM audit_log WHERE action='cancel_sale'"
    ).fetchone()["c"] == 1

def test_migration_v3_to_v4_backfills_payments():
    import sqlite3
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "data", "sistmawy.db")
    os.makedirs(os.path.dirname(path))
    old = sqlite3.connect(path)
    old.executescript(core.SCHEMA.replace(
        "CREATE TABLE IF NOT EXISTS sale_payments(", "CREATE TABLE IF NOT EXISTS _x("))
    old.execute("PRAGMA user_version=3")
    old.commit(); old.close()
    # Build a genuine v3-shaped db by hand instead:
    os.remove(path)
    old = sqlite3.connect(path)
    old.executescript("""
    CREATE TABLE users(id INTEGER PRIMARY KEY, username TEXT UNIQUE,
     password_hash TEXT, role TEXT, failed_attempts INTEGER DEFAULT 0, locked_until TEXT);
    CREATE TABLE products(id INTEGER PRIMARY KEY, name TEXT, category TEXT,
     size TEXT, color TEXT, barcode TEXT UNIQUE, cost REAL, price REAL,
     qty INTEGER, min_qty INTEGER DEFAULT 5, archived INTEGER DEFAULT 0);
    CREATE TABLE customers(id INTEGER PRIMARY KEY, name TEXT, phone TEXT,
     notes TEXT, archived INTEGER DEFAULT 0);
    CREATE TABLE suppliers(id INTEGER PRIMARY KEY, name TEXT, phone TEXT,
     notes TEXT, archived INTEGER DEFAULT 0);
    CREATE TABLE sales(id INTEGER PRIMARY KEY, day TEXT, customer_id INTEGER,
     payment TEXT, total REAL, profit REAL, cashier TEXT, paid REAL);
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
    old.execute("INSERT INTO sales(day,customer_id,payment,total,profit,cashier,paid)"
                " VALUES('2026-12-30',1,'كاش',40,20,'admin',50)")
    old.execute("INSERT INTO sale_items(sale_id,product_id,name,qty,price,cost)"
                " VALUES(1,1,'قديم',2,20,10)")
    old.execute("PRAGMA user_version=3")
    old.commit(); old.close()
    conn = core.init_db(path, seed=False)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == core.SCHEMA_VERSION
    d = core.receipt_data(conn, 1)
    assert d["subtotal"] == 40 and d["discount_amount"] == 0
    # Tendered 50 shown on receipt; applied revenue capped at total 40.
    assert d["payments"] == [{"method": "كاش", "amount": 50, "applied": 40}]
    assert d["change"] == 10 and d["status"] == core.SALE_ACTIVE
    assert core.reports(conn)["total"] == 40
    assert any(b.startswith("before-migration")
               for b in os.listdir(os.path.join(folder, "backups")))

def _customer(conn, name="أحمد محمود"):
    return [c for c in core.list_parties(conn, "customers")
            if c["name"] == name][0]

def test_credit_sale_requires_registered_customer_and_limit():
    conn = fresh()
    p = [x for x in core.list_products(conn) if x["barcode"] == "1001"][0]
    # Walk-in cash customer cannot leave a remaining balance.
    try:
        core.make_sale(conn, [(p["id"], 1)], "كاش", paid=100)
        raise AssertionError("walk-in credit must fail")
    except ValueError as e:
        assert "عميل مسجل" in str(e)
    ahmed = _customer(conn)
    assert ahmed["credit_limit"] == 5000
    sid, total = core.make_sale(conn, [(p["id"], 2)], "كاش",
                                customer_id=ahmed["id"], paid=200)
    assert total == 700
    assert core.customer_balance(conn, ahmed["id"]) == 500
    # Over the credit limit: refused unless explicitly confirmed.
    core.set_credit_limit(conn, ahmed["id"], 600)
    try:
        core.make_sale(conn, [(p["id"], 1)], "كاش",
                       customer_id=ahmed["id"], paid=0)
        raise AssertionError("over-limit credit must warn")
    except ValueError as e:
        assert "حد ائتمان" in str(e)
    core.make_sale(conn, [(p["id"], 1)], "كاش", customer_id=ahmed["id"],
                   paid=0, allow_over_credit_limit=True)
    assert core.customer_balance(conn, ahmed["id"]) == 850
    debts = core.list_debts(conn)
    assert debts[0]["id"] == ahmed["id"] and debts[0]["balance"] == 850
    assert debts[0]["over_limit"] and debts[0]["last_movement"]

def test_debt_repayment_statement_and_receipt():
    conn = fresh()
    p = [x for x in core.list_products(conn) if x["barcode"] == "1001"][0]
    ahmed = _customer(conn)
    sid, _ = core.make_sale(conn, [(p["id"], 2)], "كاش",
                            customer_id=ahmed["id"], paid=200)
    assert core.customer_balance(conn, ahmed["id"]) == 500
    for bad in (0, -5, 501):
        try:
            core.record_debt_payment(conn, ahmed["id"], bad)
            raise AssertionError("bad repayment must fail")
        except ValueError:
            pass
    pid, remaining = core.record_debt_payment(
        conn, ahmed["id"], 300, "محفظة", "دفعة أولى", username="admin")
    assert remaining == 200
    assert core.customer_balance(conn, ahmed["id"]) == 200
    # Treasury + audit recorded; reports count the collection by method.
    assert conn.execute(
        "SELECT COUNT(*) c FROM treasury_movements"
        " WHERE kind='debt_payment' AND amount=300").fetchone()["c"] == 1
    assert conn.execute(
        "SELECT COUNT(*) c FROM audit_log WHERE action='debt_payment'"
    ).fetchone()["c"] == 1
    by = {x["payment"]: x["t"] for x in core.reports(conn)["by_payment"]}
    assert by["محفظة"] >= 300
    assert core.dashboard(conn)["today_debt_collected"] == 300
    assert core.dashboard(conn)["total_debt"] == 200
    # Statement ledger with running balance.
    stmt = core.customer_statement(conn, ahmed["id"])
    assert stmt["balance"] == 200
    kinds = [e["kind"] for e in stmt["entries"]]
    assert kinds == ["فاتورة", "دفع", "سداد"], kinds
    assert [e["balance"] for e in stmt["entries"]] == [700, 500, 200]
    assert "كشف حساب" in core.statement_text(stmt)
    assert 'dir="rtl"' in core.statement_html(stmt)
    # Repayment receipt.
    data = core.repayment_data(conn, pid)
    assert data["amount"] == 300 and data["balance_after"] == 200
    assert "إيصال سداد" in core.repayment_text(data)
    assert "إيصال سداد" in core.repayment_html(data)
    # Full repayment clears the debt; paying again is refused.
    core.record_debt_payment(conn, ahmed["id"], 200, "كاش")
    assert core.customer_balance(conn, ahmed["id"]) == 0
    try:
        core.record_debt_payment(conn, ahmed["id"], 10)
        raise AssertionError("no debt, no repayment")
    except ValueError:
        pass

def test_return_and_cancel_reduce_customer_debt():
    conn = fresh()
    p = [x for x in core.list_products(conn) if x["barcode"] == "1001"][0]
    ahmed = _customer(conn)
    sid, _ = core.make_sale(conn, [(p["id"], 2)], "كاش",
                            customer_id=ahmed["id"], paid=0)
    assert core.customer_balance(conn, ahmed["id"]) == 700
    item = core.sale_items_of(conn, sid)[0]
    core.return_sale(conn, sid, [(item["id"], 1)])
    assert core.customer_balance(conn, ahmed["id"]) == 350
    sid2, _ = core.make_sale(conn, [(p["id"], 1)], "كاش",
                             customer_id=ahmed["id"], paid=0)
    assert core.customer_balance(conn, ahmed["id"]) == 700
    core.cancel_sale(conn, sid2)
    assert core.customer_balance(conn, ahmed["id"]) == 350

def test_old_debt_alert_and_search_sort():
    from datetime import date, timedelta
    conn = fresh()
    p = [x for x in core.list_products(conn) if x["barcode"] == "1001"][0]
    ahmed = _customer(conn)
    sara = _customer(conn, "سارة علي")
    sid, _ = core.make_sale(conn, [(p["id"], 1)], "كاش",
                            customer_id=ahmed["id"], paid=0)
    core.make_sale(conn, [(p["id"], 2)], "كاش",
                   customer_id=sara["id"], paid=0)
    old_day = (date.today() - timedelta(days=45)).isoformat()
    conn.execute("UPDATE sales SET day=? WHERE id=?", (old_day, sid))
    conn.commit()
    debts = core.list_debts(conn)
    assert debts[0]["name"] == "سارة علي"  # biggest first
    assert [d["name"] for d in core.list_debts(conn, "أحمد")] == ["أحمد محمود"]
    old = core.old_debts(conn)
    assert [d["name"] for d in old] == ["أحمد محمود"]
    assert old[0]["oldest_age_days"] == 45
    assert core.dashboard(conn)["old_debts"][0]["name"] == "أحمد محمود"
    core.set_setting(conn, "debt_alert_days", "60")
    assert core.old_debts(conn) == []

def test_migration_v4_to_v5_credit_columns():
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
     qty INTEGER, min_qty INTEGER DEFAULT 5, archived INTEGER DEFAULT 0);
    CREATE TABLE customers(id INTEGER PRIMARY KEY, name TEXT, phone TEXT,
     notes TEXT, archived INTEGER DEFAULT 0);
    CREATE TABLE suppliers(id INTEGER PRIMARY KEY, name TEXT, phone TEXT,
     notes TEXT, archived INTEGER DEFAULT 0);
    CREATE TABLE sales(id INTEGER PRIMARY KEY, day TEXT, customer_id INTEGER,
     payment TEXT, total REAL, profit REAL, cashier TEXT, paid REAL,
     subtotal REAL, discount_type TEXT DEFAULT '',
     discount_value REAL DEFAULT 0, discount_amount REAL DEFAULT 0,
     status TEXT DEFAULT 'مكتملة', cancelled_by TEXT, cancelled_at TEXT,
     cancel_reason TEXT);
    CREATE TABLE sale_items(id INTEGER PRIMARY KEY, sale_id INTEGER,
     product_id INTEGER, name TEXT, qty INTEGER, price REAL, cost REAL,
     returned_qty INTEGER DEFAULT 0);
    CREATE TABLE sale_payments(id INTEGER PRIMARY KEY, sale_id INTEGER,
     method TEXT, amount REAL);
    CREATE TABLE returns(id INTEGER PRIMARY KEY, sale_id INTEGER, day TEXT,
     total REAL, profit REAL, username TEXT, reason TEXT);
    CREATE TABLE return_items(id INTEGER PRIMARY KEY, return_id INTEGER,
     sale_item_id INTEGER, product_id INTEGER, name TEXT, qty INTEGER,
     price REAL, cost REAL);
    CREATE TABLE purchases(id INTEGER PRIMARY KEY, day TEXT,
     supplier_id INTEGER, total REAL);
    CREATE TABLE purchase_items(id INTEGER PRIMARY KEY, purchase_id INTEGER,
     product_id INTEGER, name TEXT, qty INTEGER, cost REAL);
    CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT);
    CREATE TABLE audit_log(id INTEGER PRIMARY KEY,
     ts TEXT DEFAULT CURRENT_TIMESTAMP, username TEXT, action TEXT,
     details TEXT);
    """)
    old.execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",
                ("admin", core.hash_pw("admin123"), "مدير"))
    old.execute("INSERT INTO customers(name,phone,notes) VALUES('عميل نقدي','','')")
    old.execute("INSERT INTO customers(name,phone,notes)"
                " VALUES('عميل آجل','0100','')")
    old.execute("INSERT INTO products(name,category,size,color,barcode,cost,"
                "price,qty) VALUES('قديم','عام','-','-','9001',10,20,7)")
    # Old underpaid invoice on the registered customer = existing debt.
    old.execute("INSERT INTO sales(day,customer_id,payment,total,profit,"
                "cashier,paid,subtotal,status) VALUES"
                "('2026-12-01',2,'كاش',100,50,'admin',40,100,'مكتملة')")
    old.execute("INSERT INTO sale_payments(sale_id,method,amount)"
                " VALUES(1,'كاش',40)")
    old.execute("PRAGMA user_version=4")
    old.commit(); old.close()
    conn = core.init_db(path, seed=False)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == core.SCHEMA_VERSION
    assert core.customer_balance(conn, 2) == 60  # old debt carried over
    assert core.customer_balance(conn, 1) == 0   # walk-in never owes
    assert any(b.startswith("before-migration")
               for b in os.listdir(os.path.join(folder, "backups")))


def test_expiry_alerts_and_dashboard():
    from datetime import date, timedelta
    conn = fresh()
    soon = (date.today() + timedelta(days=5)).isoformat()
    past = (date.today() - timedelta(days=2)).isoformat()
    far = (date.today() + timedelta(days=200)).isoformat()
    core.add_product(conn, "لبن", "ألبان", "1L", "-", "7001", 28, 40, 10,
                     expiry_date=soon)
    core.add_product(conn, "زبادي", "ألبان", "-", "-", "7002", 10, 15, 10,
                     expiry_date=past)
    core.add_product(conn, "سكر", "مواد", "1kg", "-", "7003", 30, 45, 10,
                     expiry_date=far)
    names = [p["name"] for p in core.expiring_products(conn)]
    assert names == ["زبادي", "لبن"]  # expired first, far one excluded
    assert core.expiring_products(conn)[0]["expired"]
    assert [p["name"] for p in core.dashboard(conn)["expiring"]] == names
    core.set_setting(conn, "expiry_alert_days", "3")
    assert [p["name"] for p in core.expiring_products(conn)] == ["زبادي"]
    try:
        core.add_product(conn, "غلط", "", "", "", "7004", 1, 2, 1,
                         expiry_date="15/01/2027")
        raise AssertionError("bad date should reject")
    except ValueError:
        pass


def test_barcode_exact_lookup():
    conn = fresh()
    p = core.find_by_barcode(conn, "1001")
    assert p and p["name"] == "تيشيرت قطن"
    assert core.find_by_barcode(conn, "100") is None  # exact, not prefix
    assert core.find_by_barcode(conn, "") is None
    core.archive_product(conn, p["id"])
    assert core.find_by_barcode(conn, "1001") is None


def test_credit_payment_method_is_debt_not_cash():
    conn = fresh()
    pid = core.list_products(conn)[0]["id"]
    ahmed = [c for c in core.list_parties(conn, "customers")
             if c["name"] == "أحمد محمود"][0]
    sale_id, total = core.make_sale(conn, [(pid, 1)], core.CREDIT_METHOD,
                                    customer_id=ahmed["id"])
    assert core.customer_balance(conn, ahmed["id"]) == total
    data = core.receipt_data(conn, sale_id)
    assert data["paid"] == 0 and data["remaining"] == total
    assert data["payments"] == [{"method": "آجل", "amount": total}]
    assert "آجل" in core.receipt_text(data)
    # آجل never appears as money received in payment reports
    assert all(p["payment"] != "آجل"
               for p in core.reports(conn)["by_payment"])
    # split: part cash, rest آجل
    sale2, total2 = core.make_sale(
        conn, [(pid, 1)], "كاش", customer_id=ahmed["id"],
        payments=[("كاش", 100), (core.CREDIT_METHOD, total2 - 100)]
        if False else [("كاش", 100), (core.CREDIT_METHOD, 250)])
    assert core.customer_balance(conn, ahmed["id"]) == total + total2 - 100
    # walk-in cannot take آجل
    try:
        core.make_sale(conn, [(pid, 1)], core.CREDIT_METHOD, customer_id=1)
        raise AssertionError("walk-in credit should reject")
    except ValueError:
        pass


def test_import_csv_preview_and_update_by_barcode():
    conn = fresh()
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "products.csv")
    with open(path, "w", encoding="utf-8-sig") as f:
        f.write("الاسم,القسم,المقاس,اللون,الباركود,التكلفة,سعر البيع,الكمية,"
                "تاريخ انتهاء الصلاحية\n")
        f.write("عصير,مشروبات,1L,-,8001,20,35,40,2027-06-01\n")
        f.write("تيشيرت قطن,ملابس,L,أسود,1001,190,375,30,\n")  # existing
        f.write(",مشروبات,-,-,8002,5,10,5,\n")  # no name -> error
        f.write("غلط,مشروبات,-,-,8003,abc,10,5,\n")  # bad number -> error
    rows, errors = core.parse_product_import(path)
    assert len(rows) == 2 and len(errors) == 2
    added, updated, errs = core.import_products(conn, rows)
    assert (added, updated, errs) == (1, 1, [])
    juice = core.find_by_barcode(conn, "8001")
    assert juice["qty"] == 40 and juice["expiry_date"] == "2027-06-01"
    shirt = core.find_by_barcode(conn, "1001")
    assert shirt["price"] == 375 and shirt["qty"] == 30  # updated, not dup
    assert len([p for p in core.list_products(conn)
                if p["barcode"] == "1001"]) == 1


def test_import_xlsx_stdlib():
    import zipfile
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "products.xlsx")
    shared = ["الاسم", "الباركود", "التكلفة", "سعر البيع", "الكمية",
              "تاريخ انتهاء الصلاحية", "حليب"]
    ss = ('<?xml version="1.0"?><sst xmlns="http://schemas.openxmlformats.org/'
          'spreadsheetml/2006/main">'
          + "".join(f"<si><t>{x}</t></si>" for x in shared) + "</sst>")
    sheet = ('<?xml version="1.0"?><worksheet xmlns="http://schemas.'
             'openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
             '<row r="1">' + "".join(
                 f'<c r="{chr(65+i)}1" t="s"><v>{i}</v></c>' for i in range(6))
             + '</row><row r="2"><c r="A2" t="s"><v>6</v></c>'
             '<c r="B2"><v>9001</v></c><c r="C2"><v>25</v></c>'
             '<c r="D2"><v>38</v></c><c r="E2"><v>60</v></c>'
             '<c r="F2"><v>46000</v></c></row></sheetData></worksheet>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/sharedStrings.xml", ss)
        z.writestr("xl/worksheets/sheet1.xml", sheet)
    rows, errors = core.parse_product_import(path)
    assert errors == [] and len(rows) == 1
    assert rows[0]["name"] == "حليب" and rows[0]["barcode"] == "9001"
    assert rows[0]["price"] == 38 and rows[0]["qty"] == 60
    assert rows[0]["expiry_date"] == "2025-12-09"  # Excel serial 46000


def test_a4_receipt_html_differs_from_80mm():
    conn = fresh()
    pid = core.list_products(conn)[0]["id"]
    sale_id, _ = core.make_sale(conn, [(pid, 1)], "كاش")
    data = core.receipt_data(conn, sale_id)
    assert "24pt" in core.receipt_html(data, "A4")
    assert "15pt" in core.receipt_html(data, "80")
    assert "فاتورة رقم" in core.receipt_html(data, "A4")


def test_migration_v5_to_v6_adds_expiry_keeps_data():
    import sqlite3
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "data", "sistmawy.db")
    os.makedirs(os.path.dirname(path))
    conn = core.init_db(path, seed=True)
    conn.execute("DROP INDEX IF EXISTS idx_products_expiry")
    conn.execute("ALTER TABLE products DROP COLUMN expiry_date")
    conn.execute("PRAGMA user_version=5")
    conn.commit(); conn.close()
    conn = core.init_db(path, seed=False)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == core.SCHEMA_VERSION
    assert len(core.list_products(conn)) > 0
    assert core.list_products(conn)[0]["expiry_date"] is None


def test_receipt_80mm_long_names_and_big_numbers():
    conn = fresh()
    pid = core.add_product(conn, "تيشيرت قطن مصري فاخر مقاس كبير لون كحلي غامق",
                           "ملابس", "XL", "كحلي", "777001", 9000, 12345.5, 50)
    sale_id, total = core.make_sale(conn, [(pid, 12)], "كاش",
                                    paid=200000)
    data = core.receipt_data(conn, sale_id)
    html = core.receipt_html(data, "80")
    # Long name present in full (wraps, never cut) and numbers isolated LTR.
    assert "تيشيرت قطن مصري فاخر مقاس كبير لون كحلي غامق" in html
    assert "table-layout:fixed" in html and "overflow-wrap:break-word" in html
    assert "dir='ltr'" in html
    assert "148,146" in html          # 12 x 12,345.5 line total
    assert "51,854" in html           # change 200,000 - 148,146
    assert "9.5pt" in html            # 80mm body font, not the old 11pt
    # Qt ignores % widths: fixed pt columns summing to printable 200pt,
    # name on its own full-width row so it does not break over 3 lines.
    assert "%" not in html.split("</style>")[0]
    for width in ("width:200pt", "width:44pt", "width:68pt", "width:88pt",
                  "width:118pt", "width:82pt"):
        assert width in html
    assert "colspan='3'" in html
    assert "عدد" in html and "إجمالي" in html  # detail-row labels, no header clip
    text = core.receipt_text(data)
    assert "148,146" in text and "51,854" in text


def test_make_assets_generates_missing_binaries():
    import importlib.util, struct
    spec = importlib.util.spec_from_file_location(
        "make_assets", os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "tools", "make_assets.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    root = tempfile.mkdtemp()  # like a fresh clone: no binaries at all
    written = mod.ensure_assets(root)
    assert len(written) == 3
    for rel in ("logo.png", os.path.join("assets", "logo.png"),
                "SISTMAWY.ico"):
        assert os.path.getsize(os.path.join(root, rel)) > 0
    with open(os.path.join(root, "logo.png"), "rb") as fh:
        assert fh.read(8) == b"\x89PNG\r\n\x1a\n"
    with open(os.path.join(root, "SISTMAWY.ico"), "rb") as fh:
        reserved, kind, count = struct.unpack("<HHH", fh.read(6))
    assert (reserved, kind) == (0, 1) and count == 7
    assert mod.ensure_assets(root) == []  # existing files kept


def test_receipt_shows_tendered_not_applied_wallet():
    # Youssef's case: invoice 810, customer pays 1000 by wallet.
    # Receipt must say دفع محفظة 1,000 (in his hand), الباقي 190 separate,
    # not دفع محفظة 810 (amount deducted from invoice).
    conn = fresh()
    pid = core.add_product(conn, "منتج تجربة دفع", "عام", "-", "-",
                           "810001", 500, 810, 10)
    sid, total = core.make_sale(conn, [(pid, 1)], "محفظة", paid=1000)
    assert total == 810
    d = core.receipt_data(conn, sid)
    assert d["payments"][0]["amount"] == 1000
    assert d["payments"][0]["applied"] == 810
    assert d["paid"] == 1000 and d["change"] == 190
    for out in (core.receipt_text(d), core.receipt_html(d, "80"),
                core.receipt_html(d, "A4")):
        assert "دفع محفظة" in out and "1,000" in out and "190" in out
    # Split tender where second method is entirely change still shows.
    sid2, _ = core.make_sale(conn, [(pid, 1)], "كاش",
                             payments=[("كاش", 810), ("محفظة", 200)])
    d2 = core.receipt_data(conn, sid2)
    assert [(x["method"], x["amount"]) for x in d2["payments"]] == \
        [("كاش", 810), ("محفظة", 200)]
    assert d2["change"] == 200
    applied = conn.execute(
        "SELECT SUM(amount) FROM sale_payments WHERE method='محفظة'"
        " AND sale_id IN (?,?)", (sid, sid2)).fetchone()[0]
    assert applied == 810  # revenue applied only, change excluded


def test_a4_meta_fixed_columns_no_overlap():
    conn = fresh()
    pid = core.list_products(conn)[0]["id"]
    sid, _ = core.make_sale(conn, [(pid, 1)], "كاش")
    html = core.receipt_html(core.receipt_data(conn, sid), "A4")
    assert "width:500pt" in html
    assert html.count("width:250pt") >= 2  # meta two fixed columns
    for width in ("width:232pt", "width:58pt", "width:98pt",
                  "width:112pt", "width:332pt", "width:168pt"):
        assert width in html
    assert "%" not in html.split("</style>")[0]
    assert "فاتورة رقم" in html and "التاريخ" in html
    assert "العميل" in html and "الكاشير" in html


def test_migration_v6_to_v7_tendered_backfill_old_receipt():
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "data", "sistmawy.db")
    os.makedirs(os.path.dirname(path))
    conn = core.init_db(path, seed=True)
    pid = core.find_by_barcode(conn, "1001")["id"]  # price 350
    sid, total = core.make_sale(conn, [(pid, 1)], "محفظة", paid=500)
    # Simulate pre-v7 database: no tendered column, applied-only row.
    conn.execute("ALTER TABLE sale_payments DROP COLUMN tendered")
    conn.execute("PRAGMA user_version=6")
    conn.commit(); conn.close()
    conn = core.init_db(path, seed=False)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == core.SCHEMA_VERSION
    d = core.receipt_data(conn, sid)
    # Old receipt still shows 500 tendered / 150 change, not 350.
    assert d["payments"][0]["amount"] == 500 and d["change"] == 150


def test_printing_single_page_no_page_number():
    # PySide6 is not available here; guard the source so pagination
    # (and its stray page number / blank page) cannot come back.
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = open(os.path.join(root, "app", "printing.py"),
               encoding="utf-8").read()
    assert ".print_(" not in src
    assert "drawContents" in src and "_render" in src
    assert "_shrink_roll_to_content" in src


def test_price_validation_and_product_edit():
    conn = fresh()
    for cost, price in [(10, 0), (10, -5), (-1, 100)]:
        try:
            core.add_product(conn, "صنف", "", "", "", "9990", cost, price, 1)
            assert False, (cost, price)
        except ValueError:
            pass
    pid = core.add_product(conn, "قميص", "ملابس", "M", "أبيض", "9991",
                           100, 200, 5)
    core.update_product(conn, pid, "قميص قطن", "ملابس", "L", "أسود",
                        "9991", 120, 260, 7, min_qty=2)
    p = [x for x in core.list_products(conn) if x["id"] == pid][0]
    assert (p["name"], p["size"], p["price"], p["qty"]) == \
        ("قميص قطن", "L", 260, 7)
    # Legacy zero-price product can never sell for free.
    conn.execute("UPDATE products SET price=0 WHERE id=?", (pid,))
    conn.commit()
    try:
        core.make_sale(conn, [(pid, 1)], "كاش")
        assert False
    except ValueError as e:
        assert "سعر" in str(e)


def test_invoice_search_and_pagination():
    conn = fresh()
    pid = core.find_by_barcode(conn, "1001")["id"]
    core.update_qty(conn, pid, 100)
    for _ in range(30):
        core.make_sale(conn, [(pid, 1)], "كاش")
    rows, total = core.search_sales(conn, "", 1, 25)
    assert total >= 38 and len(rows) == 25
    rows2, _ = core.search_sales(conn, "", 2, 25)
    assert rows2 and rows2[0]["id"] < rows[-1]["id"]
    found, n = core.search_sales(conn, "أحمد")
    assert n == 0 or all("أحمد" in (r["customer"] or "") for r in found)
    by_id, n = core.search_sales(conn, str(rows[0]["id"]))
    assert any(r["id"] == rows[0]["id"] for r in by_id)


def test_reports_period_filter():
    conn = fresh()
    all_r = core.reports(conn)
    today = core.reports(conn, *core.period_range("today"))
    month = core.reports(conn, *core.period_range("month"))
    assert today["count"] <= month["count"] <= all_r["count"]
    assert today["total"] <= all_r["total"]
    past = core.reports(conn, "2000-01-01", "2000-01-31")
    assert past["count"] == 0 and past["total"] == 0 and past["profit"] == 0


def test_backup_multiple_and_restore():
    folder = tempfile.mkdtemp()
    db = os.path.join(folder, "live.db")
    conn = core.init_db(db)
    b1 = core.backup(db, conn, folder=os.path.join(folder, "backups"))
    pid = core.list_products(conn)[0]["id"]
    core.make_sale(conn, [(pid, 1)], "كاش")
    b2 = core.backup(db, conn, folder=os.path.join(folder, "backups"))
    assert b1 != b2 and os.path.exists(b1) and os.path.exists(b2)
    assert len(core.list_backups(folder=os.path.join(folder, "backups"))) == 2
    sales_before = conn.execute("SELECT COUNT(*) c FROM sales").fetchone()["c"]
    conn.close()
    safety = core.restore_backup(b1, db)
    assert safety and os.path.exists(safety)
    conn2 = core.init_db(db)
    assert conn2.execute("SELECT COUNT(*) c FROM sales").fetchone()["c"] \
        == sales_before - 1
    bad = os.path.join(folder, "bad.db")
    open(bad, "w").write("not a database")
    try:
        core.restore_backup(bad, db)
        assert False
    except ValueError:
        pass


def test_users_management_and_inactive_login():
    conn = fresh()
    uid = core.create_user(conn, "ahmed", "password1", "كاشير", "admin")
    assert core.login(conn, "ahmed", "password1")["role"] == "كاشير"
    core.set_user_active(conn, uid, False, "admin")
    assert core.login(conn, "ahmed", "password1") == "inactive"
    core.set_user_active(conn, uid, True, "admin")
    core.admin_reset_password(conn, uid, "newpass123", "admin")
    assert core.login(conn, "ahmed", "newpass123")
    core.set_user_role(conn, uid, "مخزن", "admin")
    assert core.can("مخزن", "inventory") and not core.can("مخزن", "pos")
    admin_id = [u for u in core.list_users(conn)
                if u["username"] == "admin"][0]["id"]
    try:
        core.set_user_active(conn, admin_id, False, "admin")
        assert False
    except ValueError:
        pass


def test_day_closing_expected_vs_counted():
    conn = fresh()
    pid = core.find_by_barcode(conn, "1001")["id"]  # 350
    core.make_sale(conn, [(pid, 2)], "كاش", paid=1000)  # applied 700
    core.make_sale(conn, [(pid, 1)], "كارت")
    summary = core.day_summary(conn, opening_cash=200)
    demo_cash = summary["cash_sales"]
    assert demo_cash >= 700
    result = core.close_day(conn, 200, summary["expected_cash"] - 50,
                            "admin")
    assert result["difference"] == -50
    closings = core.list_closings(conn)
    assert closings and closings[0]["difference"] == -50
    assert "الفرق" in core.closing_text(result)


def test_migration_v7_to_v8_users_and_closing():
    folder = tempfile.mkdtemp()
    os.makedirs(os.path.join(folder, "data"))
    db = os.path.join(folder, "data", "old.db")
    conn = core.init_db(db)
    conn.execute("PRAGMA user_version=7")
    conn.commit()
    conn.close()
    conn = core.init_db(db)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == core.SCHEMA_VERSION
    assert core.list_users(conn) and core.list_closings(conn) == []
    assert any("before-migration" in f
               for f in os.listdir(os.path.join(folder, "backups")))


def test_supplier_credit_payment_return_statement():
    conn = fresh()
    pid = core.find_by_barcode(conn, "1001")["id"]
    stock0 = core.find_by_barcode(conn, "1001")["qty"]
    purchase_id, total = core.make_purchase(
        conn, [(pid, 10, 150)], 1, paid=500, username="admin")
    assert total == 1500
    assert core.supplier_balance(conn, 1) == 1000  # آجل على المورد
    assert core.find_by_barcode(conn, "1001")["qty"] == stock0 + 10
    debts = core.list_supplier_debts(conn)
    assert debts[0]["id"] == 1 and debts[0]["balance"] == 1000
    _pay, remaining = core.record_supplier_payment(conn, 1, 400, "كاش")
    assert remaining == 600
    try:
        core.record_supplier_payment(conn, 1, 99999)
        assert False, "overpayment must fail"
    except ValueError:
        pass
    item = core.purchase_items_of(conn, purchase_id)[0]
    _rid, ret_total = core.return_to_supplier(
        conn, purchase_id, [(item["id"], 2)], "admin", "مدير", "عيب")
    assert ret_total == 300
    assert core.supplier_balance(conn, 1) == 300
    assert core.find_by_barcode(conn, "1001")["qty"] == stock0 + 8
    stmt = core.supplier_statement(conn, 1)
    assert stmt["balance"] == 300
    assert [e["kind"] for e in stmt["entries"]] == [
        "شراء", "سداد", "سداد", "مرتجع"]
    # cash paid to supplier leaves the drawer in day closing
    summary = core.day_summary(conn, opening_cash=0)
    assert summary["cash_supplier_paid"] == 900
    # cashier cannot return to supplier
    try:
        core.return_to_supplier(conn, purchase_id, None, "cashier", "كاشير")
        assert False
    except ValueError:
        pass


def _test_license_key(conn, plan="pro", days=365, machine="test-machine"):
    """Mint a key with a throwaway keypair and point the app at it."""
    import base64, hashlib, json
    from app import license as lic
    seed = b"\x01" * 32
    h = hashlib.sha512(seed).digest()
    a = int.from_bytes(h[:32], "little") & ((1 << 254) - 8) | (1 << 254)
    pub = lic._encode_point(lic._scalarmult(lic._B, a))
    lic.PUBLIC_KEY_HEX = pub.hex()
    from datetime import date, timedelta
    payload = {"v": 1, "plan": plan, "device": lic.device_code(machine),
               "shop": "محل اختبار", "issued": date.today().isoformat(),
               "expires": (date.today() + timedelta(days=days)).isoformat()
               if days else None}
    raw = json.dumps(payload, ensure_ascii=False,
                     separators=(",", ":")).encode()
    r = int.from_bytes(hashlib.sha512(h[32:] + raw).digest(),
                       "little") % lic._L
    R = lic._encode_point(lic._scalarmult(lic._B, r))
    k = int.from_bytes(hashlib.sha512(R + pub + raw).digest(), "little")
    sig = R + ((r + k * a) % lic._L).to_bytes(32, "little")
    b32 = lambda b: base64.b32encode(b).decode().rstrip("=")
    return f"SIST1.{b32(raw)}.{b32(sig)}", lic


def test_license_trial_activation_and_plan_gating():
    conn = fresh()
    from app import license as lic
    status = lic.license_status(conn, machine_id="test-machine")
    assert status["state"] == "trial" and status["days_left"] == 14
    key, lic = _test_license_key(conn, plan="basic")
    status = lic.activate(conn, key, machine_id="test-machine")
    assert status["state"] == "active" and status["plan"] == "basic"
    assert not lic.feature_allowed(status, "supplier_debts")
    assert lic.feature_allowed(status, "pos")
    # key for another device is refused
    other, _ = _test_license_key(conn, machine="other-machine")
    try:
        lic.activate(conn, other, machine_id="test-machine")
        assert False
    except ValueError:
        pass
    # tampered key is refused
    try:
        lic.parse_key(key[:-2] + "AA")
        assert False
    except ValueError:
        pass
    # expired trial blocks selling, data untouched
    conn2 = fresh()
    core.set_setting(conn2, "trial_start", "2020-01-01")
    assert lic.license_status(conn2)["state"] == "expired"
    pid = core.list_products(conn2)[0]["id"]
    try:
        core.make_sale(conn2, [(pid, 1)], "كاش")
        assert False
    except ValueError as e:
        assert "تجريبية" in str(e) or "فعّل" in str(e)


def test_units_fractional_wholesale_item_discount_tax():
    conn = fresh()
    pid = core.add_product(conn, "جبنة قريش", "ألبان", "", "", "9001",
                           90, 140, 12.5, unit="كيلو",
                           wholesale_price=120)
    core.set_setting(conn, "tax_rate", "14")
    core.set_setting(conn, "tax_registration", "123-456-789")
    _sid, total = core.make_sale(conn, [(pid, 1.5, 10)], "كاش")
    # 1.5*140=210, item discount 21, net 189, tax 26.46
    assert total == 215.46
    product = [p for p in core.list_products(conn) if p["id"] == pid][0]
    assert product["qty"] == 11.0 and product["unit"] == "كيلو"
    data = core.receipt_data(conn, _sid)
    text = core.receipt_text(data)
    assert "1.5 كيلو" in text and "ضريبة القيمة المضافة 14%" in text
    assert "123-456-789" in text and "خصم صنف" in text
    _sid2, total2 = core.make_sale(conn, [(pid, 2)], "كاش",
                                   price_mode="wholesale",
                                   tax_rate_value=0)
    assert total2 == 240
    # return of a fractional taxed line refunds proportionally
    item = core.sale_items_of(conn, _sid)[0]
    _rid, refund = core.return_sale(conn, _sid, [(item["id"], 0.5)])
    assert refund == round(215.46 / 3, 2)
    assert core.reports(conn)["tax_total"] == 26.46


def test_export_xlsx_csv_and_labels_and_update():
    conn = fresh()
    folder = tempfile.mkdtemp()
    for kind in ("sales", "products", "customer_debts", "supplier_debts"):
        path = os.path.join(folder, kind + ".xlsx")
        count = core.export_data(conn, kind, path)
        assert os.path.getsize(path) > 0 and count >= 0
    rows, errors = core.parse_product_import(
        os.path.join(folder, "products.xlsx"))
    assert rows and not errors  # exported products re-import cleanly
    csv_path = os.path.join(folder, "sales.csv")
    assert core.export_data(conn, "sales", csv_path) > 0
    product = core.find_by_barcode(conn, "1001")
    html = core.label_html(conn, product, copies=3)
    assert html.count("1001") >= 3 and "تيشيرت" in html
    try:
        core.barcode_bars("باركود عربي")
        assert False
    except ValueError:
        pass
    result = core.check_update(
        conn, opener=lambda url: {"tag_name": "exe-build-99",
                                   "html_url": "https://example.test"})
    assert result["available"] and result["tag"] == "exe-build-99"


def test_migration_v8_to_v9_supplier_backfill():
    folder = tempfile.mkdtemp()
    os.makedirs(os.path.join(folder, "data"))
    db = os.path.join(folder, "data", "old.db")
    conn = core.init_db(db)
    pid = core.find_by_barcode(conn, "1001")["id"]
    core.make_purchase(conn, [(pid, 5, 100)], 1)  # paid in full
    conn.execute("PRAGMA user_version=8")
    conn.commit()
    conn.close()
    conn = core.init_db(db)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 9
    # old purchase backfilled as paid: no phantom supplier debt
    assert core.supplier_balance(conn, 1) == 0
    assert any("before-migration" in f
               for f in os.listdir(os.path.join(folder, "backups")))
