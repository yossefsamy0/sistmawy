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
