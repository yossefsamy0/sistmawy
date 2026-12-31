"""SISTMAWY desktop UI (PySide6, Arabic RTL, brand colors)."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QIcon, QPixmap
import os
import sys
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFormLayout,
                               QFrame, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QListWidget, QMainWindow, QMessageBox,
                               QFileDialog, QPushButton, QSpinBox, QStackedWidget,
                               QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from . import core
from . import printing

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICON = os.path.join(BASE, "SISTMAWY.ico")
LOGO = os.path.join(BASE, "assets", "logo.png")

def logo_label(size):
    lab = QLabel()
    lab.setAlignment(Qt.AlignCenter)
    if os.path.exists(LOGO):
        lab.setPixmap(QPixmap(LOGO).scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    return lab

INK, GRAY, BG, LIME, WHITE = "#17232B", "#38444B", "#DCE2E4", "#C8D463", "#FFFFFF"

def build_style(ink=INK, gray=GRAY, bg=BG, lime=LIME):
    return f"""
QWidget {{ background:{bg}; color:{ink}; font-family:'Cairo','Segoe UI'; font-size:14px; }}
QFrame#sidebar {{ background:{ink}; }}
QFrame#sidebar QLabel {{ color:{WHITE}; background:transparent; }}
QPushButton#nav {{ background:transparent; color:{WHITE}; text-align:right;
  padding:12px 16px; border:none; font-size:15px; }}
QPushButton#nav:hover {{ background:{gray}; }}
QPushButton#nav:checked {{ background:{gray}; border-right:4px solid {lime}; }}
QPushButton {{ background:{gray}; color:{WHITE}; border:none; border-radius:8px;
  padding:9px 18px; font-weight:bold; }}
QPushButton:hover {{ background:{ink}; }}
QPushButton#primary {{ background:{lime}; color:{ink}; font-size:16px; padding:13px; }}
QLineEdit, QComboBox, QSpinBox {{ background:{WHITE}; color:{ink}; border:1px solid #B9C4C9;
  border-radius:8px; padding:8px; }}
QTableWidget {{ background:{WHITE}; border:none; border-radius:10px;
  gridline-color:#E4EAEC; }}
QHeaderView::section {{ background:{ink}; color:{WHITE}; padding:9px; border:none;
  font-weight:bold; }}
QFrame#card {{ background:{WHITE}; border-radius:14px; }}
QLabel#cardTitle {{ color:{gray}; font-size:13px; background:transparent; }}
QLabel#cardValue {{ font-size:26px; font-weight:bold; background:transparent; }}
QLabel#title {{ font-size:24px; font-weight:bold; }}
QListWidget {{ background:{WHITE}; border:none; border-radius:10px; }}
"""

STYLE = build_style()


CURRENCY = "ج.م"


def money(v):
    return f"{v:,.0f} {CURRENCY}"


def make_table(headers):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.setSelectionBehavior(QTableWidget.SelectRows)
    t.verticalHeader().hide()
    return t


def fill_table(t, rows):
    t.setRowCount(len(rows))
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            item = QTableWidgetItem(str(val))
            item.setTextAlignment(Qt.AlignCenter)
            t.setItem(i, j, item)


def card(title, value):
    f = QFrame(objectName="card")
    lay = QVBoxLayout(f)
    lay.addWidget(QLabel(title, objectName="cardTitle"))
    v = QLabel(value, objectName="cardValue")
    lay.addWidget(v)
    return f, v



class SetupWizard(QDialog):
    """First run: shop identity + owner admin account + demo choice."""

    def __init__(self, conn):
        super().__init__()
        self.conn = conn
        self.setWindowTitle("SISTMAWY — إعداد أول تشغيل")
        self.setFixedSize(440, 640)
        if os.path.exists(ICON): self.setWindowIcon(QIcon(ICON))
        lay = QVBoxLayout(self)
        title = QLabel("أهلًا بيك في سيستماوي")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet(f"font-size:28px;font-weight:bold;color:{INK};")
        sub = QLabel("دقيقة واحدة نجهز بيها محلك")
        sub.setAlignment(Qt.AlignCenter)
        sub.setStyleSheet(f"color:{GRAY};")
        form = QFormLayout()
        self.shop_name = QLineEdit(placeholderText="مثال: محل النور للملابس")
        self.activity = QComboBox(); self.activity.addItems(core.ACTIVITIES)
        self.currency = QComboBox(); self.currency.addItems(core.CURRENCIES)
        self.admin_user = QLineEdit("admin")
        self.admin_pw = QLineEdit(placeholderText="8 حروف على الأقل")
        self.admin_pw.setEchoMode(QLineEdit.Password)
        self.admin_pw2 = QLineEdit(placeholderText="اكتبها تاني للتأكيد")
        self.admin_pw2.setEchoMode(QLineEdit.Password)
        self.demo = QCheckBox("ابدأ ببيانات تجريبية للتجربة (منتجات ومبيعات وهمية)")
        for label, field in [("اسم المحل", self.shop_name),
                             ("نوع النشاط", self.activity),
                             ("العملة", self.currency),
                             ("اسم مستخدم المدير", self.admin_user),
                             ("كلمة مرور المدير", self.admin_pw),
                             ("تأكيد كلمة المرور", self.admin_pw2)]:
            form.addRow(label, field)
        btn = QPushButton("ابدأ الشغل", objectName="primary")
        btn.clicked.connect(self.finish_setup)
        for w in (logo_label(96), title, sub):
            lay.addWidget(w)
        lay.addLayout(form)
        lay.addWidget(self.demo)
        lay.addWidget(btn)
        lay.addStretch()

    def finish_setup(self):
        if self.admin_pw.text() != self.admin_pw2.text():
            QMessageBox.warning(self, "كلمة المرور",
                                "كلمة المرور والتأكيد مش زي بعض")
            return
        try:
            core.complete_setup(
                self.conn, self.shop_name.text(), self.activity.currentText(),
                self.currency.currentText(), self.admin_user.text(),
                self.admin_pw.text(), demo_data=self.demo.isChecked())
        except Exception as e:
            core.log_error(e, "setup wizard")
            QMessageBox.warning(self, "راجع البيانات", core.friendly_error(e))
            return
        self.accept()


class LoginDialog(QDialog):
    def __init__(self, conn):
        super().__init__()
        self.conn, self.user = conn, None
        self.setWindowTitle("SISTMAWY — تسجيل الدخول")
        self.setFixedSize(380, 520)
        if os.path.exists(ICON): self.setWindowIcon(QIcon(ICON))
        lay = QVBoxLayout(self)
        logo = QLabel("سيستماوي")
        logo.setAlignment(Qt.AlignCenter)
        logo.setStyleSheet(f"font-size:40px;font-weight:bold;color:{INK};")
        slogan = QLabel("السيستم شغال، انسى الدفتر")
        slogan.setAlignment(Qt.AlignCenter)
        slogan.setStyleSheet(f"color:{GRAY};")
        self.username = QLineEdit(placeholderText="اسم المستخدم")
        self.password = QLineEdit(placeholderText="كلمة المرور")
        self.password.setEchoMode(QLineEdit.Password)
        self.password.returnPressed.connect(self.try_login)
        btn = QPushButton("دخول", objectName="primary")
        btn.clicked.connect(self.try_login)
        hint = QLabel("ادخل باسم المستخدم وكلمة المرور اللي عملتهم في الإعداد")
        hint.setAlignment(Qt.AlignCenter)
        hint.setStyleSheet(f"color:{GRAY};font-size:12px;")
        for w in (logo_label(110), logo, slogan, self.username, self.password, btn, hint):
            lay.addWidget(w)

    def try_login(self):
        user = core.login(self.conn, self.username.text().strip(), self.password.text())
        if user == "locked":
            QMessageBox.warning(self, "مقفول",
                                "الحساب اتقفل 10 دقائق بعد محاولات فاشلة كتير")
        elif user:
            self.user = user
            self.accept()
        else:
            QMessageBox.warning(self, "خطأ", "اسم المستخدم أو كلمة المرور غلط")


class MainWindow(QMainWindow):
    PAGES = ["لوحة التحكم", "نقطة البيع POS", "المنتجات", "المخزون",
             "العملاء والموردين", "المشتريات", "التقارير", "الإعدادات"]

    def __init__(self, conn, user):
        super().__init__()
        self.conn, self.user = conn, user
        self.cart = {}  # product_id -> qty
        self.setWindowTitle("SISTMAWY — سيستماوي")
        self.resize(1280, 800)
        if os.path.exists(ICON): self.setWindowIcon(QIcon(ICON))
        root = QWidget()
        self.setCentralWidget(root)
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        sidebar = QFrame(objectName="sidebar")
        sidebar.setFixedWidth(230)
        sl = QVBoxLayout(sidebar)
        logo = QLabel("سيستماوي")
        logo.setStyleSheet("font-size:30px;font-weight:bold;")
        slogan = QLabel("السيستم شغال، انسى الدفتر")
        slogan.setStyleSheet("font-size:12px;")
        sl.addWidget(logo_label(84))
        sl.addWidget(logo)
        sl.addWidget(slogan)
        sl.addSpacing(18)
        self.nav_buttons = []
        areas = ["dashboard", "pos", "products", "inventory", "parties",
                 "purchases", "reports", "settings"]
        for i, name in enumerate(self.PAGES):
            if not core.can(user["role"], areas[i]):
                b = QPushButton(name + " (للمدير)", objectName="nav")
                b.setEnabled(False)
                sl.addWidget(b)
                self.nav_buttons.append(b)
                continue
            b = QPushButton(name, objectName="nav")
            b.setCheckable(True)
            b.clicked.connect(lambda _, idx=i: self.show_page(idx))
            sl.addWidget(b)
            self.nav_buttons.append(b)
        sl.addStretch()
        sl.addWidget(QLabel(f"{user['username']} — {user['role']}"))

        self.stack = QStackedWidget()
        self.builders = [self.page_dashboard, self.page_pos, self.page_products,
                         self.page_inventory, self.page_parties, self.page_purchases,
                         self.page_reports, self.page_settings]
        self.page_widgets = [None] * len(self.PAGES)
        lay.addWidget(sidebar)
        lay.addWidget(self.stack, 1)
        self.show_page(0)

    def show_page(self, idx):
        for i, b in enumerate(self.nav_buttons):
            b.setChecked(i == idx)
        widget = self.builders[idx]()
        if self.page_widgets[idx] is not None:
            self.stack.removeWidget(self.page_widgets[idx])
        self.page_widgets[idx] = widget
        self.stack.insertWidget(idx, widget)
        self.stack.setCurrentIndex(idx)

    def page_wrap(self, title):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.addWidget(QLabel(title, objectName="title"))
        return w, lay

    # ---------- Dashboard ----------
    def page_dashboard(self):
        d = core.dashboard(self.conn)
        w, lay = self.page_wrap("لوحة التحكم")
        row = QHBoxLayout()
        for title, value in [("مبيعات النهاردة", money(d["today_total"])),
                             ("ربح النهاردة", money(d["today_profit"])),
                             ("فواتير النهاردة", str(d["today_count"])),
                             ("قيمة المخزون", money(d["stock_value"])),
                             ("عدد المنتجات", str(d["product_count"]))]:
            c, _ = card(title, value)
            row.addWidget(c)
        lay.addLayout(row)
        lay.addWidget(QLabel("مبيعات آخر 7 أيام", objectName="title"))
        max_v = max([v for _, v in d["week"]] + [1])
        for day, v in d["week"]:
            r = QHBoxLayout()
            r.addWidget(QLabel(day))
            bar = QFrame()
            bar.setFixedHeight(18)
            bar.setFixedWidth(max(8, int(520 * v / max_v)))
            bar.setStyleSheet(f"background:{LIME};border-radius:6px;")
            r.addWidget(bar)
            r.addWidget(QLabel(money(v)))
            r.addStretch()
            lay.addLayout(r)
        if d["low"]:
            lay.addWidget(QLabel("تنبيه نقص مخزون: " + "، ".join(
                f"{p['name']} ({p['qty']})" for p in d["low"])))
        lay.addWidget(QLabel("آخر الفواتير", objectName="title"))
        t = make_table(["رقم", "اليوم", "العميل", "الدفع", "الإجمالي", "الربح"])
        fill_table(t, [[s["id"], s["day"], s["customer"] or "-", s["payment"],
                        money(s["total"]), money(s["profit"])] for s in d["recent"]])
        lay.addWidget(t)
        return w

    # ---------- POS ----------
    def page_pos(self):
        w, lay = self.page_wrap("نقطة البيع POS")
        body = QHBoxLayout()
        left = QVBoxLayout()
        self.pos_search = QLineEdit(placeholderText="ابحث بالاسم أو الباركود…")
        self.pos_search.textChanged.connect(self.refresh_pos_products)
        self.pos_table = make_table(["المنتج", "مقاس/لون", "السعر", "المخزون"])
        self.pos_table.cellDoubleClicked.connect(self.pos_add_row)
        left.addWidget(self.pos_search)
        left.addWidget(self.pos_table)
        left.addWidget(QLabel("دوس مرتين على المنتج عشان تضيفه للفاتورة"))
        right = QVBoxLayout()
        right.addWidget(QLabel("الفاتورة", objectName="title"))
        self.cart_list = QListWidget()
        self.cart_total = QLabel("الإجمالي: 0 ج.م", objectName="cardValue")
        self.pos_customer = QComboBox()
        for c in core.list_parties(self.conn, "customers"):
            self.pos_customer.addItem(c["name"], c["id"])
        self.pos_payment = QComboBox()
        self.pos_payment.addItems(core.PAYMENT_METHODS)
        self.pos_paid = QLineEdit(placeholderText="المدفوع (سيبه فاضي = الإجمالي بالظبط)")
        self.pos_change = QLabel("الباقي: 0")
        self.pos_paid.textChanged.connect(self.refresh_cart)
        clear = QPushButton("إفراغ الفاتورة")
        clear.clicked.connect(lambda: (self.cart.clear(), self.refresh_cart()))
        pay = QPushButton("إتمام البيع", objectName="primary")
        pay.clicked.connect(self.pos_checkout)
        for x in (self.cart_list, self.cart_total, QLabel("العميل"), self.pos_customer,
                  QLabel("طريقة الدفع"), self.pos_payment, QLabel("المدفوع"),
                  self.pos_paid, self.pos_change, clear, pay):
            right.addWidget(x)
        body.addLayout(left, 3)
        body.addLayout(right, 2)
        lay.addLayout(body)
        self.refresh_pos_products()
        self.refresh_cart()
        return w

    def refresh_pos_products(self):
        self.pos_products = core.list_products(self.conn, self.pos_search.text())
        fill_table(self.pos_table, [
            [p["name"], f"{p['size']} / {p['color']}", money(p["price"]), p["qty"]]
            for p in self.pos_products])

    def pos_add_row(self, row, _col):
        p = self.pos_products[row]
        if self.cart.get(p["id"], 0) >= p["qty"]:
            QMessageBox.warning(self, "المخزون", "وصلت لآخر كمية متاحة")
            return
        self.cart[p["id"]] = self.cart.get(p["id"], 0) + 1
        self.refresh_cart()

    def refresh_cart(self):
        self.cart_list.clear()
        total = 0
        products = {p["id"]: p for p in core.list_products(self.conn)}
        for pid, qty in self.cart.items():
            p = products[pid]
            total += p["price"] * qty
            self.cart_list.addItem(f"{p['name']} × {qty} = {money(p['price'] * qty)}")
        self.cart_total.setText(f"الإجمالي: {money(total)}")
        self.cart_value = total
        try:
            paid = float(self.pos_paid.text()) if self.pos_paid.text().strip() else total
        except ValueError:
            paid = total
        change = paid - total
        self.pos_change.setText(
            f"الباقي: {money(change)}" if change >= 0
            else f"المتبقي على العميل: {money(-change)}")

    def pos_checkout(self):
        if not self.cart:
            QMessageBox.information(self, "الفاتورة", "الفاتورة فاضية")
            return
        try:
            paid = None
            if self.pos_paid.text().strip():
                paid = float(self.pos_paid.text())
            sale_id, total = core.make_sale(
                self.conn, list(self.cart.items()), self.pos_payment.currentText(),
                self.pos_customer.currentData(), self.user["username"], paid=paid)
        except ValueError as e:
            QMessageBox.warning(self, "خطأ", str(e))
            return
        self.cart.clear()
        self.pos_paid.clear()
        self.refresh_cart()
        self.refresh_pos_products()
        answer = QMessageBox.question(
            self, "تم البيع",
            f"فاتورة رقم {sale_id} بإجمالي {money(total)}\nتطبع الفاتورة دلوقتي؟")
        if answer == QMessageBox.Yes:
            self.print_sale(sale_id)

    def print_sale(self, sale_id):
        try:
            printing.print_receipt(self.conn, sale_id)
        except Exception as e:
            core.log_error(e, "print receipt")
            QMessageBox.warning(self, "الطباعة", core.friendly_error(e) +
                                "\nاتأكد إن الطابعة متوصلة ومختارة من الإعدادات.")

    def preview_sale(self, sale_id):
        try:
            printing.preview_receipt(self, self.conn, sale_id)
        except Exception as e:
            core.log_error(e, "preview receipt")
            QMessageBox.warning(self, "المعاينة", core.friendly_error(e))

    def pdf_sale(self, sale_id):
        path, _ = QFileDialog.getSaveFileName(
            self, "حفظ الفاتورة PDF", f"فاتورة-{sale_id}.pdf", "PDF (*.pdf)")
        if not path:
            return
        try:
            printing.save_receipt_pdf(self.conn, sale_id, path)
            QMessageBox.information(self, "تم", f"اتحفظت الفاتورة في:\n{path}")
        except Exception as e:
            core.log_error(e, "receipt pdf")
            QMessageBox.warning(self, "حفظ PDF", core.friendly_error(e))

    # ---------- Products ----------
    def page_products(self):
        w, lay = self.page_wrap("المنتجات")
        form = QFormLayout()
        self.p_name = QLineEdit()
        self.p_category = QLineEdit()
        self.p_size = QLineEdit()
        self.p_color = QLineEdit()
        self.p_barcode = QLineEdit()
        self.p_cost = QLineEdit()
        self.p_price = QLineEdit()
        self.p_qty = QSpinBox(maximum=100000)
        for label, field in [("الاسم", self.p_name), ("القسم", self.p_category),
                             ("المقاس", self.p_size), ("اللون", self.p_color),
                             ("الباركود", self.p_barcode), ("التكلفة", self.p_cost),
                             ("سعر البيع", self.p_price), ("الكمية", self.p_qty)]:
            form.addRow(label, field)
        add = QPushButton("إضافة منتج", objectName="primary")
        add.clicked.connect(self.add_product)
        self.prod_search = QLineEdit(placeholderText="بحث…")
        self.prod_search.textChanged.connect(self.refresh_products)
        self.prod_table = make_table(
            ["المنتج", "القسم", "مقاس", "لون", "باركود", "تكلفة", "سعر", "كمية"])
        delete = QPushButton("أرشفة المنتج المحدد")
        delete.clicked.connect(self.delete_product)
        lay.addLayout(form)
        lay.addWidget(add)
        lay.addWidget(self.prod_search)
        lay.addWidget(self.prod_table)
        lay.addWidget(delete)
        self.refresh_products()
        return w

    def refresh_products(self):
        self.products = core.list_products(self.conn, self.prod_search.text())
        fill_table(self.prod_table, [
            [p["name"], p["category"], p["size"], p["color"], p["barcode"] or "-",
             money(p["cost"]), money(p["price"]), p["qty"]] for p in self.products])

    def add_product(self):
        try:
            core.add_product(self.conn, self.p_name.text().strip(),
                             self.p_category.text().strip(), self.p_size.text().strip(),
                             self.p_color.text().strip(), self.p_barcode.text().strip(),
                             float(self.p_cost.text() or 0), float(self.p_price.text() or 0),
                             self.p_qty.value())
        except Exception as e:
            core.log_error(e, "add product")
            QMessageBox.warning(self, "خطأ", core.friendly_error(e))
            return
        self.refresh_products()

    def delete_product(self):
        row = self.prod_table.currentRow()
        if row < 0:
            return
        name = self.products[row]["name"]
        answer = QMessageBox.question(
            self, "أرشفة منتج",
            f"أرشف «{name}»؟ هيختفي من البيع والمخزون،"
            " وتاريخ مبيعاته هيفضل محفوظ في التقارير.")
        if answer == QMessageBox.Yes:
            core.archive_product(self.conn, self.products[row]["id"])
            self.refresh_products()

    # ---------- Inventory ----------
    def page_inventory(self):
        w, lay = self.page_wrap("المخزون")
        self.inv_table = make_table(["المنتج", "القسم", "الكمية", "حد التنبيه", "الحالة"])
        btns = QHBoxLayout()
        for label, delta in [("+1", 1), ("-1", -1), ("+10 بضاعة", 10)]:
            b = QPushButton(label)
            b.clicked.connect(lambda _, d=delta: self.inv_adjust(d))
            btns.addWidget(b)
        lay.addWidget(self.inv_table)
        lay.addLayout(btns)
        self.refresh_inventory()
        return w

    def refresh_inventory(self):
        self.inv_products = core.list_products(self.conn)
        fill_table(self.inv_table, [
            [p["name"], p["category"], p["qty"], p["min_qty"],
             "ناقص" if p["qty"] <= p["min_qty"] else "تمام"] for p in self.inv_products])

    def inv_adjust(self, delta):
        row = self.inv_table.currentRow()
        if row >= 0:
            core.update_qty(self.conn, self.inv_products[row]["id"], delta)
            self.refresh_inventory()

    # ---------- Parties ----------
    def page_parties(self):
        w, lay = self.page_wrap("العملاء والموردين")
        self.party_name = QLineEdit(placeholderText="الاسم")
        self.party_phone = QLineEdit(placeholderText="الموبايل")
        btns = QHBoxLayout()
        for label, table in [("إضافة عميل", "customers"), ("إضافة مورد", "suppliers")]:
            b = QPushButton(label)
            b.clicked.connect(lambda _, t=table: self.add_party(t))
            btns.addWidget(b)
        self.customers_table = make_table(["عميل", "موبايل"])
        self.suppliers_table = make_table(["مورد", "موبايل"])
        lay.addWidget(self.party_name)
        lay.addWidget(self.party_phone)
        lay.addLayout(btns)
        lay.addWidget(QLabel("العملاء", objectName="title"))
        lay.addWidget(self.customers_table)
        arch_c = QPushButton("أرشفة العميل المحدد")
        arch_c.clicked.connect(lambda: self.archive_party("customers"))
        lay.addWidget(arch_c)
        lay.addWidget(QLabel("الموردين", objectName="title"))
        lay.addWidget(self.suppliers_table)
        arch_s = QPushButton("أرشفة المورد المحدد")
        arch_s.clicked.connect(lambda: self.archive_party("suppliers"))
        lay.addWidget(arch_s)
        self.refresh_parties()
        return w

    def refresh_parties(self):
        fill_table(self.customers_table,
                   [[c["name"], c["phone"]] for c in core.list_parties(self.conn, "customers")])
        fill_table(self.suppliers_table,
                   [[s["name"], s["phone"]] for s in core.list_parties(self.conn, "suppliers")])

    def archive_party(self, table):
        widget = self.customers_table if table == "customers" else self.suppliers_table
        parties = core.list_parties(self.conn, table)
        row = widget.currentRow()
        if row < 0 or row >= len(parties):
            return
        answer = QMessageBox.question(
            self, "أرشفة", f"أرشف «{parties[row]['name']}»؟"
            " هيختفي من القوائم وتاريخه هيفضل محفوظ.")
        if answer == QMessageBox.Yes:
            core.archive_party(self.conn, table, parties[row]["id"])
            self.refresh_parties()

    def add_party(self, table):
        if self.party_name.text().strip():
            core.add_party(self.conn, table, self.party_name.text().strip(),
                           self.party_phone.text().strip())
            self.refresh_parties()

    # ---------- Purchases ----------
    def page_purchases(self):
        w, lay = self.page_wrap("المشتريات")
        form = QFormLayout()
        self.buy_product = QComboBox()
        for p in core.list_products(self.conn):
            self.buy_product.addItem(f"{p['name']} ({p['size']}/{p['color']})", p["id"])
        self.buy_supplier = QComboBox()
        for s in core.list_parties(self.conn, "suppliers"):
            self.buy_supplier.addItem(s["name"], s["id"])
        self.buy_qty = QSpinBox(minimum=1, maximum=100000)
        self.buy_cost = QLineEdit(placeholderText="تكلفة القطعة")
        form.addRow("المنتج", self.buy_product)
        form.addRow("المورد", self.buy_supplier)
        form.addRow("الكمية", self.buy_qty)
        form.addRow("التكلفة", self.buy_cost)
        btn = QPushButton("تسجيل شراء وإضافة للمخزون", objectName="primary")
        btn.clicked.connect(self.do_purchase)
        self.purchases_table = make_table(["رقم", "اليوم", "المورد", "الإجمالي"])
        lay.addLayout(form)
        lay.addWidget(btn)
        lay.addWidget(self.purchases_table)
        self.refresh_purchases()
        return w

    def refresh_purchases(self):
        fill_table(self.purchases_table, [
            [p["id"], p["day"], p["supplier"] or "-", money(p["total"])]
            for p in core.reports(self.conn)["purchases"]])

    def do_purchase(self):
        try:
            core.make_purchase(self.conn,
                               [(self.buy_product.currentData(), self.buy_qty.value(),
                                 float(self.buy_cost.text() or 0))],
                               self.buy_supplier.currentData())
        except Exception as e:
            core.log_error(e, "purchase")
            QMessageBox.warning(self, "خطأ", core.friendly_error(e))
            return
        self.refresh_purchases()
        QMessageBox.information(self, "تم", "اتسجل الشراء وزاد المخزون")

    # ---------- Reports ----------
    def page_reports(self):
        r = core.reports(self.conn)
        w, lay = self.page_wrap("التقارير")
        row = QHBoxLayout()
        for title, value in [("إجمالي المبيعات", money(r["total"])),
                             ("إجمالي الربح", money(r["profit"])),
                             ("عدد الفواتير", str(r["count"]))]:
            c, _ = card(title, value)
            row.addWidget(c)
        lay.addLayout(row)
        lay.addWidget(QLabel("حسب طريقة الدفع", objectName="title"))
        t1 = make_table(["طريقة الدفع", "فواتير", "الإجمالي"])
        fill_table(t1, [[p["payment"], p["c"], money(p["t"])] for p in r["by_payment"]])
        lay.addWidget(t1)
        lay.addWidget(QLabel("الأكثر مبيعًا", objectName="title"))
        t2 = make_table(["المنتج", "الكمية المباعة", "الإجمالي"])
        fill_table(t2, [[p["name"], p["q"], money(p["t"])] for p in r["top"]])
        lay.addWidget(t2)
        lay.addWidget(QLabel("سجل الفواتير", objectName="title"))
        t3 = make_table(["رقم", "اليوم", "العميل", "الدفع", "الإجمالي", "الربح"])
        fill_table(t3, [[s["id"], s["day"], s["customer"] or "-", s["payment"],
                         money(s["total"]), money(s["profit"])] for s in r["sales"]])
        self.sales_table = t3
        self.sales_rows = r["sales"]
        lay.addWidget(t3)
        btns = QHBoxLayout()
        for label, fn in [("إعادة طباعة الفاتورة المحددة", self.print_sale),
                          ("معاينة قبل الطباعة", self.preview_sale),
                          ("حفظ PDF", self.pdf_sale)]:
            b = QPushButton(label)
            b.clicked.connect(lambda _, f=fn: self._selected_sale(f))
            btns.addWidget(b)
        lay.addLayout(btns)
        return w

    def _selected_sale(self, fn):
        row = self.sales_table.currentRow()
        if row < 0 or row >= len(self.sales_rows):
            QMessageBox.information(self, "سجل الفواتير", "اختار فاتورة الأول")
            return
        fn(self.sales_rows[row]["id"])

    # ---------- Settings ----------
    def page_settings(self):
        w, lay = self.page_wrap("الإعدادات")
        form = QFormLayout()
        self.shop_name = QLineEdit(core.get_setting(self.conn, "shop_name", "محلي"))
        form.addRow("اسم المحل", self.shop_name)
        self.shop_phone = QLineEdit(core.get_setting(self.conn, "shop_phone", ""))
        form.addRow("تليفون المحل (بيظهر في الفاتورة)", self.shop_phone)
        self.shop_address = QLineEdit(core.get_setting(self.conn, "shop_address", ""))
        form.addRow("عنوان المحل (بيظهر في الفاتورة)", self.shop_address)
        self.receipt_thanks = QLineEdit(
            core.get_setting(self.conn, "receipt_thanks", core.DEFAULT_THANKS))
        form.addRow("رسالة الشكر في الفاتورة", self.receipt_thanks)
        self.printer_combo = QComboBox()
        self.printer_combo.addItem("الطابعة الافتراضية لويندوز", "")
        try:
            for name in printing.available_printers():
                self.printer_combo.addItem(name, name)
        except Exception:
            pass
        saved = core.get_setting(self.conn, "printer_name", "")
        idx = self.printer_combo.findData(saved)
        if idx >= 0:
            self.printer_combo.setCurrentIndex(idx)
        form.addRow("طابعة الفواتير (80مم)", self.printer_combo)
        self.theme_ink = QLineEdit(core.get_setting(self.conn, "theme_ink", INK))
        self.theme_accent = QLineEdit(core.get_setting(self.conn, "theme_accent", LIME))
        self.theme_bg = QLineEdit(core.get_setting(self.conn, "theme_bg", BG))
        form.addRow("لون الهوية الأساسي (hex)", self.theme_ink)
        form.addRow("لون الإجراء المهم (hex)", self.theme_accent)
        form.addRow("لون الخلفية (hex)", self.theme_bg)
        save = QPushButton("حفظ", objectName="primary")
        save.clicked.connect(self.save_settings)
        backup = QPushButton("نسخ احتياطي لقاعدة البيانات")
        backup.clicked.connect(lambda: QMessageBox.information(
            self, "نسخ احتياطي", f"اتحفظ في:\n{core.backup()}"))
        lay.addLayout(form)
        lay.addWidget(save)
        lay.addWidget(backup)
        lay.addWidget(QLabel("الأمان", objectName="title"))
        pw_form = QFormLayout()
        self.old_pw = QLineEdit()
        self.old_pw.setEchoMode(QLineEdit.Password)
        self.new_pw = QLineEdit()
        self.new_pw.setEchoMode(QLineEdit.Password)
        pw_form.addRow("كلمة المرور الحالية", self.old_pw)
        pw_form.addRow("كلمة المرور الجديدة (8+)", self.new_pw)
        change = QPushButton("تغيير كلمة المرور")
        change.clicked.connect(self.do_change_password)
        lay.addLayout(pw_form)
        lay.addWidget(change)
        lay.addWidget(QLabel("سجل التدقيق (آخر 30 حركة)", objectName="title"))
        audit_table = make_table(["الوقت", "المستخدم", "الحركة", "تفاصيل"])
        rows = self.conn.execute(
            "SELECT ts,username,action,details FROM audit_log ORDER BY id DESC LIMIT 30")
        fill_table(audit_table, [[r["ts"], r["username"], r["action"], r["details"]]
                                 for r in rows])
        lay.addWidget(audit_table)
        lay.addStretch()
        return w


    def save_settings(self):
        core.set_setting(self.conn, "shop_name", self.shop_name.text())
        core.set_setting(self.conn, "shop_phone", self.shop_phone.text().strip())
        core.set_setting(self.conn, "shop_address", self.shop_address.text().strip())
        core.set_setting(self.conn, "receipt_thanks", self.receipt_thanks.text().strip())
        core.set_setting(self.conn, "printer_name",
                         self.printer_combo.currentData() or "")
        core.set_setting(self.conn, "theme_ink", self.theme_ink.text().strip())
        core.set_setting(self.conn, "theme_accent", self.theme_accent.text().strip())
        core.set_setting(self.conn, "theme_bg", self.theme_bg.text().strip())
        app = QApplication.instance()
        if app:
            app.setStyleSheet(build_style(self.theme_ink.text().strip() or INK,
                                          GRAY, self.theme_bg.text().strip() or BG,
                                          self.theme_accent.text().strip() or LIME))
        QMessageBox.information(self, "تم", "اتحفظت الإعدادات واتطبق الثيم")

    def do_change_password(self):
        try:
            core.change_password(self.conn, self.user["username"],
                                 self.old_pw.text(), self.new_pw.text())
        except ValueError as e:
            QMessageBox.warning(self, "خطأ", str(e))
            return
        QMessageBox.information(self, "تم", "اتغيرت كلمة المرور")


def _install_error_handler(app):
    def hook(exc_type, exc, tb):
        core.log_error(exc, "unhandled")
        try:
            QMessageBox.critical(
                None, "حصل خطأ",
                core.friendly_error(exc) +
                "\n\nالبرنامج لسه شغال، وبياناتك محفوظة.")
        except Exception:
            pass
    sys.excepthook = hook


def run():
    global CURRENCY
    app = QApplication([])
    _install_error_handler(app)
    try:
        conn = core.init_db(seed=False)
    except Exception as e:
        core.log_error(e, "open database")
        QMessageBox.critical(None, "قاعدة البيانات", core.friendly_error(e))
        return
    if os.path.exists(ICON): app.setWindowIcon(QIcon(ICON))
    app.setLayoutDirection(Qt.RightToLeft)
    app.setFont(QFont("Cairo", 11))
    app.setStyleSheet(build_style(core.get_setting(conn, "theme_ink", INK), GRAY,
                                  core.get_setting(conn, "theme_bg", BG),
                                  core.get_setting(conn, "theme_accent", LIME)))
    if core.needs_setup(conn):
        wizard = SetupWizard(conn)
        if wizard.exec() != QDialog.Accepted:
            return
    CURRENCY = core.get_setting(conn, "currency", "ج.م") or "ج.م"
    login = LoginDialog(conn)
    if login.exec() != QDialog.Accepted:
        return
    window = MainWindow(conn, login.user)
    window.show()
    app.exec()
