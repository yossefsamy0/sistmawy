"""SISTMAWY desktop UI (PySide6, Arabic RTL, brand colors)."""
from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QFont, QIcon, QPixmap
import os
import sys
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
                               QDoubleSpinBox, QFormLayout,
                               QFrame, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QListWidget, QMainWindow, QMessageBox,
                               QDateEdit, QFileDialog, QPushButton, QScrollArea, QSpinBox,
                               QStackedWidget,
                               QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl

from . import core
from . import license as licensing
from . import paths
from . import printing

BASE = paths.resource_dir()
ICON = paths.resource_path("SISTMAWY.ico")
LOGO = paths.resource_path("assets", "logo.png")
if not os.path.exists(LOGO):  # older copies shipped it next to main.py
    LOGO = paths.resource_path("logo.png")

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
        if user == "inactive":
            QMessageBox.warning(self, "حساب معطل",
                                "الحساب ده معطل من المدير. كلم المدير يفعّله.")
        elif user == "locked":
            QMessageBox.warning(self, "مقفول",
                                "الحساب اتقفل 10 دقائق بعد محاولات فاشلة كتير")
        elif user:
            self.user = user
            self.accept()
        else:
            QMessageBox.warning(self, "خطأ", "اسم المستخدم أو كلمة المرور غلط")


class MainWindow(QMainWindow):
    PAGES = ["لوحة التحكم", "نقطة البيع POS", "المنتجات", "المخزون",
             "العملاء والموردين", "الديون والآجل", "ديون الموردين",
             "المشتريات", "تقفيل اليوم والخزنة", "التقارير", "الإعدادات"]

    def __init__(self, conn, user):
        super().__init__()
        self.conn, self.user = conn, user
        self.cart = {}  # product_id -> [qty, item_discount_percent]
        self.setWindowTitle("SISTMAWY — سيستماوي")
        # Shop screens are usually 1366x768: fit inside, never clip.
        screen = QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else None
        if avail:
            self.resize(min(1280, avail.width()), min(800, avail.height()))
        else:
            self.resize(1180, 700)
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
                 "debts", "supplier_debts", "purchases", "closing",
                 "reports", "settings"]
        self.license_status = licensing.license_status(conn)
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
        st = self.license_status
        plan = licensing.PLANS.get(st["plan"], st["plan"] or "")
        if st["state"] == "trial":
            lic_text = f"تجريبي: باقي {st['days_left']} يوم"
        elif st["state"] == "active":
            lic_text = f"باقة {plan}" + (
                f" — باقي {st['days_left']} يوم"
                if st["days_left"] is not None else " — مدى الحياة")
        else:
            lic_text = "الترخيص منتهي — فعّل من الإعدادات"
        lic_label = QLabel(lic_text)
        lic_label.setWordWrap(True)
        sl.addWidget(lic_label)
        sl.addWidget(QLabel(f"{user['username']} — {user['role']}"))

        self.stack = QStackedWidget()
        self.builders = [self.page_dashboard, self.page_pos, self.page_products,
                         self.page_inventory, self.page_parties, self.page_debts,
                         self.page_supplier_debts, self.page_purchases,
                         self.page_closing, self.page_reports,
                         self.page_settings]
        self.report_period = "all"
        self.report_from = self.report_to = None
        self.sales_search_text = ""
        self.sales_page = 1
        self.page_widgets = [None] * len(self.PAGES)
        # One placeholder per page: without them insertWidget(5) on a
        # 1-page stack appends at index 1 and setCurrentIndex(5) is a
        # no-op, so jumping to a non-adjacent page kept the old page.
        for _ in self.PAGES:
            self.stack.addWidget(QWidget())
        lay.addWidget(sidebar)
        lay.addWidget(self.stack, 1)
        self.show_page(0)

    def show_page(self, idx):
        for i, b in enumerate(self.nav_buttons):
            b.setChecked(i == idx)
        page = self.builders[idx]()
        # Every page scrolls: on 1366x768 settings/POS/reports used to
        # be cut off at the bottom with no way to reach the rest.
        widget = QScrollArea()
        widget.setWidgetResizable(True)
        widget.setFrameShape(QFrame.NoFrame)
        widget.setWidget(page)
        old = self.stack.widget(idx)
        self.stack.insertWidget(idx, widget)
        self.stack.removeWidget(old)
        old.deleteLater()
        self.page_widgets[idx] = widget
        self.stack.setCurrentIndex(idx)
        if idx == 1 and hasattr(self, "pos_search"):
            self.pos_search.setFocus()  # scanner-ready on POS open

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
        st = licensing.license_status(self.conn)
        if st["state"] != "active":
            banner = QLabel(
                f"النسخة التجريبية: باقي {st['days_left']} يوم. "
                "فعّل من الإعدادات عشان الشغل ما يقفش."
                if st["state"] == "trial" else
                "الترخيص منتهي: البيع والشراء واقفين لحد التفعيل من "
                "الإعدادات، وبياناتك وتقاريرك زي ما هي.")
            banner.setWordWrap(True)
            lay.addWidget(banner)
        row = QHBoxLayout()
        for title, value in [("مبيعات النهاردة", money(d["today_total"])),
                             ("ربح النهاردة", money(d["today_profit"])),
                             ("فواتير النهاردة", str(d["today_count"])),
                             ("قيمة المخزون", money(d["stock_value"])),
                             ("ديون العملاء", money(d["total_debt"])),
                             ("اللي علينا للموردين",
                              money(d["total_supplier_debt"])),
                             ("سداد آجل النهاردة",
                              money(d["today_debt_collected"]))]:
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
            bar.setFixedWidth(max(8, int(360 * v / max_v)))
            bar.setStyleSheet(f"background:{LIME};border-radius:6px;")
            r.addWidget(bar)
            r.addWidget(QLabel(money(v)))
            r.addStretch()
            lay.addLayout(r)
        if d["old_debts"]:
            lay.addWidget(QLabel("تنبيه ديون قديمة: " + "، ".join(
                f"{x['name']} عليه {money(x['balance'])}"
                f" من {x['oldest_age_days']} يوم"
                for x in d["old_debts"])))
        if d.get("expiring"):
            lay.addWidget(QLabel("تنبيه صلاحية: " + "، ".join(
                f"{p['name']} "
                + (f"انتهت من {-p['days_left']} يوم" if p["expired"]
                   else f"تنتهي بعد {p['days_left']} يوم")
                + f" ({p['expiry_date']})" for p in d["expiring"])))
        if d["low"]:
            lay.addWidget(QLabel("تنبيه نقص مخزون: " + "، ".join(
                f"{p['name']} ({p['qty']})" for p in d["low"])))
        lay.addWidget(QLabel("آخر الفواتير", objectName="title"))
        t = make_table(["رقم", "اليوم", "العميل", "الدفع", "الإجمالي", "الربح"])
        fill_table(t, [[s["id"], s["day"], s["customer"] or "-", s["payment"],
                        money(s["total"]),
                        money(s["profit"]) if (s["status"] or core.SALE_ACTIVE)
                        != core.SALE_CANCELLED else "ملغاة"]
                       for s in d["recent"]])
        lay.addWidget(t)
        return w

    # ---------- POS ----------
    def page_pos(self):
        w, lay = self.page_wrap("نقطة البيع POS")
        body = QHBoxLayout()
        left = QVBoxLayout()
        self.pos_search = QLineEdit(
            placeholderText="ابحث بالاسم أو امسح الباركود بالاسكانر…")
        self.pos_search.textChanged.connect(self.refresh_pos_products)
        self.pos_search.returnPressed.connect(self.pos_scan_barcode)
        self.pos_table = make_table(
            ["المنتج", "مقاس/لون", "السعر", "جملة", "المخزون"])
        self.pos_table.cellDoubleClicked.connect(self.pos_add_row)
        left.addWidget(self.pos_search)
        left.addWidget(self.pos_table)
        left.addWidget(QLabel("امسح الباركود بالاسكانر فيتضاف لوحده، "
                              "أو دوس مرتين على المنتج"))
        right = QVBoxLayout()
        right.addWidget(QLabel("الفاتورة", objectName="title"))
        self.cart_list = QListWidget()
        self.cart_list.itemDoubleClicked.connect(self.pos_edit_cart_line)
        self.pos_wholesale = QCheckBox("بيع بسعر الجملة")
        self.pos_wholesale.toggled.connect(lambda _on: self.refresh_cart())
        self.cart_total = QLabel("الإجمالي: 0 ج.م", objectName="cardValue")
        self.pos_customer = QComboBox()
        for c in core.list_parties(self.conn, "customers"):
            self.pos_customer.addItem(c["name"], c["id"])
        self.pos_discount_type = QComboBox()
        self.pos_discount_type.addItem("من غير خصم", "")
        self.pos_discount_type.addItem("خصم نسبة %", "percent")
        self.pos_discount_type.addItem("خصم مبلغ", "amount")
        self.pos_discount_value = QLineEdit(placeholderText="قيمة الخصم")
        self.pos_payment = QComboBox()
        self.pos_payment.addItems(core.ALL_PAYMENT_METHODS)
        self.pos_payment.currentTextChanged.connect(self.refresh_cart)
        self.pos_paid = QLineEdit(placeholderText="مدفوع الطريقة الأولى (فاضي = الباقي كله)")
        self.pos_split = QCheckBox("دفع مقسوم (طريقة تانية)")
        self.pos_payment2 = QComboBox()
        self.pos_payment2.addItems(core.ALL_PAYMENT_METHODS)
        self.pos_payment2.setCurrentIndex(1)
        self.pos_paid2 = QLineEdit(placeholderText="مدفوع الطريقة التانية")
        self.pos_payment2.setEnabled(False)
        self.pos_paid2.setEnabled(False)
        self.pos_split.toggled.connect(
            lambda on: (self.pos_payment2.setEnabled(on),
                        self.pos_paid2.setEnabled(on), self.refresh_cart()))
        self.pos_change = QLabel("الباقي: 0")
        for field in (self.pos_paid, self.pos_paid2, self.pos_discount_value):
            field.textChanged.connect(self.refresh_cart)
        self.pos_discount_type.currentIndexChanged.connect(self.refresh_cart)
        clear = QPushButton("إفراغ الفاتورة")
        clear.clicked.connect(lambda: (self.cart.clear(), self.refresh_cart()))
        pay = QPushButton("إتمام البيع", objectName="primary")
        pay.clicked.connect(self.pos_checkout)
        for x in (self.cart_list,
                  QLabel("دوس مرتين على صنف في الفاتورة لتعديل كميته "
                         "(كيلو/متر) أو خصمه"),
                  self.pos_wholesale, self.cart_total,
                  QLabel("العميل"), self.pos_customer,
                  QLabel("الخصم"), self.pos_discount_type, self.pos_discount_value,
                  QLabel("طريقة الدفع"), self.pos_payment, self.pos_paid,
                  self.pos_split, self.pos_payment2, self.pos_paid2,
                  self.pos_change, clear, pay):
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
            [p["name"], f"{p['size']} / {p['color']}", money(p["price"]),
             money(p["wholesale_price"]) if p.get("wholesale_price") else "-",
             f"{p['qty']:g} {p.get('unit') or 'قطعة'}"]
            for p in self.pos_products])

    def _cart_add(self, product, amount=1):
        line = self.cart.setdefault(product["id"], [0, 0])
        if line[0] + amount > product["qty"] + 1e-9:
            QMessageBox.warning(self, "المخزون",
                                f"وصلت لآخر كمية من {product['name']}")
            return False
        line[0] = round(line[0] + amount, 3)
        self.refresh_cart()
        return True

    def pos_edit_cart_line(self, _item):
        row = self.cart_list.currentRow()
        ids = list(self.cart)
        if row < 0 or row >= len(ids):
            return
        pid = ids[row]
        product = next((x for x in core.list_products(self.conn)
                        if x["id"] == pid), None)
        if product is None:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(product["name"])
        lay = QVBoxLayout(dlg)
        qty = QDoubleSpinBox(minimum=0.001, maximum=100000, decimals=3)
        qty.setValue(self.cart[pid][0])
        disc = QDoubleSpinBox(minimum=0, maximum=100, decimals=1)
        disc.setValue(self.cart[pid][1])
        form = QFormLayout()
        form.addRow(f"الكمية ({product.get('unit') or 'قطعة'})", qty)
        form.addRow("خصم الصنف %", disc)
        lay.addLayout(form)
        ok = QPushButton("حفظ", objectName="primary")
        remove = QPushButton("شيل الصنف من الفاتورة")
        lay.addWidget(ok)
        lay.addWidget(remove)
        def save():
            if qty.value() > product["qty"] + 1e-9:
                QMessageBox.warning(
                    dlg, "المخزون",
                    f"المتاح {product['qty']:g} {product.get('unit') or 'قطعة'} بس")
                return
            self.cart[pid] = [qty.value(), disc.value()]
            dlg.accept()
            self.refresh_cart()
        ok.clicked.connect(save)
        remove.clicked.connect(
            lambda: (self.cart.pop(pid, None), dlg.accept(),
                     self.refresh_cart()))
        dlg.exec()

    def pos_scan_barcode(self):
        """Scanner types the code then Enter: add it and stay focused."""
        code = self.pos_search.text().strip()
        if not code:
            return
        product = core.find_by_barcode(self.conn, code)
        if product is None:
            QMessageBox.warning(self, "الباركود",
                                f"مفيش منتج بالباركود {code}")
            self.pos_search.selectAll()
            self.pos_search.setFocus()
            return
        self._cart_add(product)
        self.pos_search.clear()
        self.pos_search.setFocus()

    def pos_add_row(self, row, _col):
        self._cart_add(self.pos_products[row])
        self.pos_search.setFocus()

    def _cart_numbers(self):
        """(subtotal, discount, total, payments, paid) from the POS fields."""
        products = {p["id"]: p for p in core.list_products(self.conn)}
        def _price(p):
            if self.pos_wholesale.isChecked() and p.get("wholesale_price"):
                return p["wholesale_price"]
            return p["price"]
        subtotal = sum(_price(products[pid]) * qty * (1 - disc / 100)
                       for pid, (qty, disc) in self.cart.items()
                       if pid in products)
        try:
            dval = float(self.pos_discount_value.text() or 0)
        except ValueError:
            dval = 0
        try:
            discount = core.calc_discount(
                self.conn, subtotal, self.pos_discount_type.currentData(),
                dval, self.user["role"])
        except ValueError:
            discount = 0
        taxable = subtotal - discount
        total = round(taxable + taxable * core.tax_rate(self.conn) / 100, 2)
        def _num(field):
            try:
                return float(field.text()) if field.text().strip() else None
            except ValueError:
                return None
        paid2 = _num(self.pos_paid2) if self.pos_split.isChecked() else None
        if self.pos_payment.currentText() == core.CREDIT_METHOD:
            paid1 = 0.0
        else:
            paid1 = _num(self.pos_paid)
        if paid1 is None:
            paid1 = max(0.0, total - (paid2 or 0))
        payments = [(self.pos_payment.currentText(),
                     total if self.pos_payment.currentText()
                     == core.CREDIT_METHOD else paid1)]
        if self.pos_split.isChecked() and paid2:
            payments.append((self.pos_payment2.currentText(), paid2))
        return (subtotal, discount, total, payments,
                sum(a for m, a in payments if m != core.CREDIT_METHOD))

    def refresh_cart(self):
        self.cart_list.clear()
        products = {p["id"]: p for p in core.list_products(self.conn)}
        for pid, (qty, disc) in self.cart.items():
            p = products[pid]
            price = (p["wholesale_price"]
                     if self.pos_wholesale.isChecked()
                     and p.get("wholesale_price") else p["price"])
            line = price * qty * (1 - disc / 100)
            self.cart_list.addItem(
                f"{p['name']} × {qty:g} {p.get('unit') or 'قطعة'}"
                + (f" خصم {disc:g}%" if disc else "")
                + f" = {money(line)}")
        subtotal, discount, total, _payments, paid = self._cart_numbers()
        label = f"الإجمالي: {money(total)}"
        if discount:
            label += f"  (قبل الخصم {money(subtotal)}، خصم {money(discount)})"
        self.cart_total.setText(label)
        self.cart_value = total
        change = paid - total
        self.pos_change.setText(
            f"المدفوع: {money(paid)} — الباقي: {money(change)}" if change >= 0
            else f"المدفوع: {money(paid)} — المتبقي على العميل: {money(-change)}")

    def pos_checkout(self):
        if not self.cart:
            QMessageBox.information(self, "الفاتورة", "الفاتورة فاضية")
            return
        try:
            dval = float(self.pos_discount_value.text() or 0)
        except ValueError:
            QMessageBox.warning(self, "الخصم", "قيمة الخصم لازم تكون رقم")
            return
        _sub, _disc, _total, payments, _paid = self._cart_numbers()
        customer_id = self.pos_customer.currentData()
        remaining = round(_total - min(_paid, _total), 2)
        allow_over = False
        if remaining > 0:
            cust = next((c for c in core.list_parties(self.conn, "customers")
                         if c["id"] == customer_id), None)
            if cust is None or cust.get("is_walkin"):
                QMessageBox.warning(
                    self, "بيع آجل",
                    "المتبقي آجل لازم يكون على عميل مسجل.\n"
                    "اختار العميل من قائمة العملاء أو ادفع الفاتورة كاملة.")
                return
            limit = cust.get("credit_limit")
            if limit is not None:
                new_balance = core.customer_balance(self.conn, customer_id) \
                    + remaining
                if new_balance > limit:
                    answer = QMessageBox.question(
                        self, "تحذير حد الائتمان",
                        f"مديونية {cust['name']} هتبقى {money(new_balance)}"
                        f" وحد الائتمان بتاعه {money(limit)}.\n"
                        "تكمل البيع الآجل رغم التجاوز؟")
                    if answer != QMessageBox.Yes:
                        return
                    allow_over = True
        try:
            sale_id, total = core.make_sale(
                self.conn,
                [(pid, qty, disc) for pid, (qty, disc) in self.cart.items()],
                payments[0][0],
                customer_id, self.user["username"],
                payments=payments,
                discount_type=self.pos_discount_type.currentData(),
                discount_value=dval, role=self.user["role"],
                allow_over_credit_limit=allow_over,
                price_mode="wholesale" if self.pos_wholesale.isChecked()
                else "retail")
        except ValueError as e:
            QMessageBox.warning(self, "خطأ", str(e))
            return
        self.cart.clear()
        self.pos_paid.clear()
        self.pos_paid2.clear()
        self.pos_discount_value.clear()
        self.pos_discount_type.setCurrentIndex(0)
        self.pos_split.setChecked(False)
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
        except printing.PrinterMissingError as e:
            answer = QMessageBox.question(
                self, "الطابعة مش موجودة",
                f"{e}\n\nالبيعة اتسجلت والفاتورة محفوظة في السجل."
                "\nتحفظها PDF دلوقتي؟")
            if answer == QMessageBox.Yes:
                self.pdf_sale(sale_id)
        except Exception as e:
            core.log_error(e, "print receipt")
            answer = QMessageBox.question(
                self, "الطباعة ما تمتش",
                core.friendly_error(e) +
                "\nالفاتورة محفوظة في السجل. تحفظها PDF دلوقتي؟")
            if answer == QMessageBox.Yes:
                self.pdf_sale(sale_id)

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
        self.p_wholesale = QLineEdit(
            placeholderText="اختياري، للبيع بالجملة")
        self.p_unit = QComboBox()
        self.p_unit.addItems(core.UNITS)
        self.p_qty = QDoubleSpinBox(maximum=1000000, decimals=3)
        self.p_expiry = QLineEdit(
            placeholderText="YYYY-MM-DD (اختياري، للأصناف اللي ليها صلاحية)")
        for label, field in [("الاسم", self.p_name), ("القسم", self.p_category),
                             ("المقاس", self.p_size), ("اللون", self.p_color),
                             ("الباركود", self.p_barcode), ("التكلفة", self.p_cost),
                             ("سعر البيع قطاعي", self.p_price),
                             ("سعر الجملة", self.p_wholesale),
                             ("وحدة القياس", self.p_unit),
                             ("الكمية", self.p_qty),
                             ("تاريخ انتهاء الصلاحية", self.p_expiry)]:
            form.addRow(label, field)
        add = QPushButton("إضافة منتج", objectName="primary")
        add.clicked.connect(self.add_product)
        self.editing_product_id = None
        self.edit_btn = QPushButton("تعديل المنتج المحدد")
        self.edit_btn.clicked.connect(self.load_product_for_edit)
        self.save_edit_btn = QPushButton("حفظ التعديل", objectName="primary")
        self.save_edit_btn.setEnabled(False)
        self.save_edit_btn.clicked.connect(self.save_product_edit)
        self.prod_search = QLineEdit(placeholderText="بحث…")
        self.prod_search.textChanged.connect(self.refresh_products)
        self.prod_table = make_table(
            ["المنتج", "القسم", "مقاس", "لون", "باركود", "تكلفة", "سعر",
             "جملة", "كمية", "الصلاحية"])
        import_btns = QHBoxLayout()
        imp = QPushButton("استيراد أصناف من إكسل / CSV")
        imp.clicked.connect(self.import_products_dialog)
        tpl = QPushButton("حفظ قالب الاستيراد")
        tpl.clicked.connect(self.save_import_template)
        import_btns.addWidget(imp)
        import_btns.addWidget(tpl)
        delete = QPushButton("أرشفة المنتج المحدد")
        delete.clicked.connect(self.delete_product)
        label_btn = QPushButton("طباعة ملصق باركود للمنتج المحدد")
        label_btn.clicked.connect(self.print_label)
        lay.addLayout(form)
        lay.addWidget(add)
        edit_row = QHBoxLayout()
        edit_row.addWidget(self.edit_btn)
        edit_row.addWidget(self.save_edit_btn)
        lay.addLayout(edit_row)
        lay.addWidget(QLabel("اختار منتج من الجدول ودوس «تعديل المنتج المحدد»"
                             " عشان تصلح سعره أو مقاسه أو أي حقل"))
        lay.addLayout(import_btns)
        lay.addWidget(self.prod_search)
        lay.addWidget(self.prod_table)
        lay.addWidget(label_btn)
        lay.addWidget(delete)
        self.refresh_products()
        return w

    def refresh_products(self):
        self.products = core.list_products(self.conn, self.prod_search.text())
        fill_table(self.prod_table, [
            [p["name"], p["category"], p["size"], p["color"], p["barcode"] or "-",
             money(p["cost"]), money(p["price"]),
             money(p["wholesale_price"]) if p.get("wholesale_price") else "-",
             f"{p['qty']:g} {p.get('unit') or 'قطعة'}",
             p.get("expiry_date") or "-"] for p in self.products])

    def print_label(self):
        row = self.prod_table.currentRow()
        if row < 0 or row >= len(self.products):
            QMessageBox.information(self, "الملصق", "اختار منتج الأول")
            return
        product = self.products[row]
        dlg = QDialog(self)
        dlg.setWindowTitle(f"ملصق باركود — {product['name']}")
        lay = QVBoxLayout(dlg)
        copies = QSpinBox(minimum=1, maximum=500, value=10)
        form = QFormLayout()
        form.addRow("عدد الملصقات", copies)
        lay.addLayout(form)
        for label, fn in [("معاينة", "preview"), ("طباعة", "print"),
                          ("حفظ PDF", "pdf")]:
            b = QPushButton(label)
            b.clicked.connect(lambda _, f=fn: self._do_label(
                dlg, product, copies.value(), f))
            lay.addWidget(b)
        dlg.exec()

    def _do_label(self, dlg, product, copies, action):
        try:
            html = core.label_html(self.conn, product, copies)
            if action == "preview":
                printing.preview_html(dlg, self.conn, html, "ملصقات باركود")
            elif action == "print":
                printing.print_html(self.conn, html, "labels_printed",
                                    product["name"])
                QMessageBox.information(dlg, "تم", "اتبعتت الملصقات للطابعة")
            else:
                path, _ = QFileDialog.getSaveFileName(
                    dlg, "حفظ الملصقات PDF", "ملصقات-باركود.pdf",
                    "PDF (*.pdf)")
                if path:
                    printing.save_html_pdf(self.conn, html, path,
                                           "labels_pdf")
                    QMessageBox.information(dlg, "تم", f"اتحفظت في:\n{path}")
        except Exception as e:
            core.log_error(e, "barcode label")
            QMessageBox.warning(dlg, "الملصق", core.friendly_error(e))

    def add_product(self):
        try:
            core.add_product(self.conn, self.p_name.text().strip(),
                             self.p_category.text().strip(), self.p_size.text().strip(),
                             self.p_color.text().strip(), self.p_barcode.text().strip(),
                             float(self.p_cost.text() or 0), float(self.p_price.text() or 0),
                             self.p_qty.value(),
                             expiry_date=self.p_expiry.text().strip() or None,
                             unit=self.p_unit.currentText(),
                             wholesale_price=(float(self.p_wholesale.text())
                                              if self.p_wholesale.text().strip()
                                              else None))
        except Exception as e:
            core.log_error(e, "add product")
            QMessageBox.warning(self, "خطأ", core.friendly_error(e))
            return
        self.refresh_products()

    def load_product_for_edit(self):
        row = self.prod_table.currentRow()
        if row < 0 or row >= len(self.products):
            QMessageBox.information(self, "تعديل منتج", "اختار منتج الأول")
            return
        p = self.products[row]
        self.editing_product_id = p["id"]
        self.p_name.setText(p["name"] or "")
        self.p_category.setText(p["category"] or "")
        self.p_size.setText(p["size"] or "")
        self.p_color.setText(p["color"] or "")
        self.p_barcode.setText(p["barcode"] or "")
        self.p_cost.setText(f"{p['cost']:g}")
        self.p_price.setText(f"{p['price']:g}")
        self.p_wholesale.setText(
            f"{p['wholesale_price']:g}" if p.get("wholesale_price") else "")
        self.p_unit.setCurrentText(p.get("unit") or "قطعة")
        self.p_qty.setValue(float(p["qty"]))
        self.p_expiry.setText(p.get("expiry_date") or "")
        self.save_edit_btn.setEnabled(True)
        QMessageBox.information(
            self, "تعديل منتج",
            f"بتعدل «{p['name']}». غيّر اللي عايزه ودوس «حفظ التعديل».")

    def save_product_edit(self):
        if not self.editing_product_id:
            return
        try:
            core.update_product(
                self.conn, self.editing_product_id,
                self.p_name.text().strip(), self.p_category.text().strip(),
                self.p_size.text().strip(), self.p_color.text().strip(),
                self.p_barcode.text().strip(),
                float(self.p_cost.text() or 0),
                float(self.p_price.text() or 0), self.p_qty.value(),
                min_qty=next((x['min_qty'] for x in self.products
                              if x['id'] == self.editing_product_id), 5),
                expiry_date=self.p_expiry.text().strip() or None,
                unit=self.p_unit.currentText(),
                wholesale_price=(float(self.p_wholesale.text())
                                 if self.p_wholesale.text().strip() else None))
        except Exception as e:
            core.log_error(e, "edit product")
            QMessageBox.warning(self, "خطأ", core.friendly_error(e))
            return
        self.editing_product_id = None
        self.save_edit_btn.setEnabled(False)
        self.refresh_products()
        QMessageBox.information(self, "تم", "اتحفظ تعديل المنتج")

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

    def save_import_template(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "حفظ قالب الاستيراد", "قالب-استيراد-المنتجات.csv",
            "CSV (*.csv)")
        if not path:
            return
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            f.write(core.IMPORT_TEMPLATE_CSV)
        QMessageBox.information(
            self, "القالب",
            "اتحفظ القالب. املاه في إكسل واحفظه xlsx أو CSV، "
            "وبعدين استورده من نفس الصفحة.")

    def import_products_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "اختار ملف الأصناف", "",
            "Excel / CSV (*.xlsx *.csv)")
        if not path:
            return
        try:
            rows, errors = core.parse_product_import(path)
        except Exception as e:
            core.log_error(e, "parse import")
            QMessageBox.warning(self, "الاستيراد", core.friendly_error(e))
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("معاينة الاستيراد قبل الحفظ")
        dlg.resize(820, 520)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel(
            f"{len(rows)} صنف جاهز للاستيراد"
            + (f"، و{len(errors)} صف هيتخطى" if errors else "")
            + ". الباركود الموجود أصلًا هيتحدث مش هيتكرر."))
        t = make_table(["المنتج", "القسم", "باركود", "تكلفة", "سعر",
                        "كمية", "الصلاحية"])
        fill_table(t, [[r["name"], r["category"], r["barcode"] or "-",
                        money(r["cost"]), money(r["price"]), r["qty"],
                        r["expiry_date"] or "-"] for r in rows])
        lay.addWidget(t)
        if errors:
            lay.addWidget(QLabel("\n".join(errors[:10])))
        btns = QHBoxLayout()
        ok = QPushButton("استيراد وحفظ", objectName="primary")
        ok.setEnabled(bool(rows))
        cancel = QPushButton("رجوع")
        cancel.clicked.connect(dlg.reject)
        btns.addWidget(ok)
        btns.addWidget(cancel)
        lay.addLayout(btns)

        def do_import():
            added, updated, errs = core.import_products(
                self.conn, rows, self.user["username"])
            dlg.accept()
            self.refresh_products()
            QMessageBox.information(
                self, "تم الاستيراد",
                f"اتضاف {added} صنف جديد واتحدث {updated} صنف موجود"
                + (f"\nأخطاء:\n" + "\n".join(errs[:10]) if errs else ""))

        ok.clicked.connect(do_import)
        dlg.exec()

    # ---------- Inventory ----------
    def page_inventory(self):
        w, lay = self.page_wrap("المخزون")
        self.inv_table = make_table(
            ["المنتج", "القسم", "الكمية", "حد التنبيه", "الصلاحية", "الحالة"])
        btns = QHBoxLayout()
        self.inv_amount = QDoubleSpinBox(
            minimum=0.001, maximum=1000000, decimals=3, value=1)
        btns.addWidget(QLabel("الكمية"))
        btns.addWidget(self.inv_amount)
        for label, sign in [("زود", 1), ("نقص", -1)]:
            b = QPushButton(label)
            b.clicked.connect(
                lambda _, sg=sign: self.inv_adjust(sg * self.inv_amount.value()))
            btns.addWidget(b)
        lay.addWidget(self.inv_table)
        lay.addLayout(btns)
        self.refresh_inventory()
        return w

    def refresh_inventory(self):
        self.inv_products = core.list_products(self.conn)
        expiring = {p["id"]: p for p in core.expiring_products(self.conn)}
        fill_table(self.inv_table, [
            [p["name"], p["category"],
             f"{p['qty']:g} {p.get('unit') or 'قطعة'}", f"{p['min_qty']:g}",
             p.get("expiry_date") or "-",
             ("منتهية الصلاحية" if expiring[p["id"]]["expired"]
              else "قربت تنتهي") if p["id"] in expiring
             else "ناقص" if p["qty"] <= p["min_qty"] else "تمام"]
            for p in self.inv_products])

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
        self.party_credit = QLineEdit(
            placeholderText="حد ائتمان العميل للآجل (فاضي = من غير حد)")
        btns = QHBoxLayout()
        for label, table in [("إضافة عميل", "customers"), ("إضافة مورد", "suppliers")]:
            b = QPushButton(label)
            b.clicked.connect(lambda _, t=table: self.add_party(t))
            btns.addWidget(b)
        self.customers_table = make_table(
            ["عميل", "موبايل", "حد الائتمان", "المديونية"])
        self.suppliers_table = make_table(["مورد", "موبايل", "اللي علينا له"])
        lay.addWidget(self.party_name)
        lay.addWidget(self.party_phone)
        lay.addWidget(self.party_credit)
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
        fill_table(self.customers_table, [
            [c["name"], c["phone"],
             money(c["credit_limit"]) if c.get("credit_limit") is not None
             else "من غير حد",
             money(core.customer_balance(self.conn, c["id"]))]
            for c in core.list_parties(self.conn, "customers")])
        fill_table(self.suppliers_table, [
            [s["name"], s["phone"],
             money(core.supplier_balance(self.conn, s["id"]))]
            for s in core.list_parties(self.conn, "suppliers")])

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
        if not self.party_name.text().strip():
            return
        credit = None
        if table == "customers" and self.party_credit.text().strip():
            try:
                credit = float(self.party_credit.text())
            except ValueError:
                QMessageBox.warning(self, "حد الائتمان",
                                    "حد الائتمان لازم يكون رقم")
                return
        try:
            core.add_party(self.conn, table, self.party_name.text().strip(),
                           self.party_phone.text().strip(),
                           credit_limit=credit)
        except ValueError as e:
            QMessageBox.warning(self, "خطأ", str(e))
            return
        self.refresh_parties()

    # ---------- Debts / credit (الديون والآجل) ----------
    def page_debts(self):
        w, lay = self.page_wrap("الديون والآجل")
        debts = core.list_debts(self.conn)
        owing = [d for d in debts if d["balance"] > 0]
        row = QHBoxLayout()
        for title, value in [
                ("إجمالي ديون العملاء",
                 money(sum(d["balance"] for d in owing))),
                ("عملاء عليهم مديونية", str(len(owing))),
                ("ديون قديمة محتاجة متابعة", str(len(core.old_debts(self.conn))))]:
            c, _ = card(title, value)
            row.addWidget(c)
        lay.addLayout(row)
        self.debt_search = QLineEdit(placeholderText="ابحث باسم العميل أو موبايله…")
        self.debt_search.textChanged.connect(self.refresh_debts)
        lay.addWidget(self.debt_search)
        self.debt_table = make_table(
            ["العميل", "موبايل", "المديونية", "حد الائتمان",
             "آخر حركة", "أقدم دين"])
        lay.addWidget(self.debt_table)
        btns = QHBoxLayout()
        for label, fn in [("تسجيل سداد", self.repay_dialog),
                          ("كشف حساب العميل", self.statement_dialog)]:
            b = QPushButton(label)
            b.clicked.connect(lambda _, f=fn: self._selected_debt(f))
            btns.addWidget(b)
        lay.addLayout(btns)
        self.refresh_debts()
        return w

    def refresh_debts(self):
        self.debt_rows = core.list_debts(self.conn, self.debt_search.text())
        fill_table(self.debt_table, [
            [d["name"], d["phone"] or "-", money(d["balance"]),
             money(d["credit_limit"]) if d["credit_limit"] is not None
             else "من غير حد",
             d["last_movement"] or "-",
             f"{d['oldest_age_days']} يوم" if d["oldest_age_days"] is not None
             else "-"]
            for d in self.debt_rows])

    def _selected_debt(self, fn):
        row = self.debt_table.currentRow()
        if row < 0 or row >= len(self.debt_rows):
            QMessageBox.information(self, "الديون", "اختار عميل الأول")
            return
        fn(self.debt_rows[row])

    def repay_dialog(self, debt):
        if debt["balance"] <= 0:
            QMessageBox.information(self, "السداد",
                                    f"{debt['name']} ما عليهوش مديونية")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"سداد آجل — {debt['name']}")
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel(f"المديونية الحالية: {money(debt['balance'])}"))
        amount = QLineEdit(placeholderText="مبلغ السداد")
        method = QComboBox()
        method.addItems(core.PAYMENT_METHODS)
        note = QLineEdit(placeholderText="ملحوظة (اختياري)")
        form = QFormLayout()
        form.addRow("المبلغ", amount)
        form.addRow("طريقة الدفع", method)
        form.addRow("ملحوظة", note)
        lay.addLayout(form)
        btns = QHBoxLayout()
        ok = QPushButton("تسجيل السداد", objectName="primary")
        cancel = QPushButton("رجوع")
        cancel.clicked.connect(dlg.reject)
        btns.addWidget(ok)
        btns.addWidget(cancel)
        lay.addLayout(btns)

        def do_repay():
            try:
                value = float(amount.text())
            except ValueError:
                QMessageBox.warning(dlg, "السداد", "المبلغ لازم يكون رقم")
                return
            try:
                payment_id, remaining = core.record_debt_payment(
                    self.conn, debt["id"], value, method.currentText(),
                    note.text().strip(), self.user["username"])
            except ValueError as e:
                QMessageBox.warning(dlg, "السداد", str(e))
                return
            dlg.accept()
            answer = QMessageBox.question(
                self, "تم السداد",
                f"اتسجل سداد {money(value)} من {debt['name']}،"
                f" والمتبقي {money(remaining)}.\nتطبع إيصال السداد؟")
            if answer == QMessageBox.Yes:
                try:
                    data = core.repayment_data(self.conn, payment_id)
                    printing.print_html(
                        self.conn, core.repayment_html(data),
                        "repayment_printed", f"#{payment_id}")
                except Exception as e:
                    core.log_error(e, "print repayment")
                    QMessageBox.warning(self, "الطباعة",
                                        core.friendly_error(e))
            self.show_page(5)

        ok.clicked.connect(do_repay)
        dlg.exec()

    def statement_dialog(self, debt):
        stmt = core.customer_statement(self.conn, debt["id"])
        dlg = QDialog(self)
        dlg.setWindowTitle(f"كشف حساب — {debt['name']}")
        dlg.resize(760, 560)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel(
            f"{debt['name']} — الرصيد المستحق: {money(stmt['balance'])}",
            objectName="title"))
        t = make_table(["اليوم", "الحركة", "عليه", "له", "الرصيد"])
        fill_table(t, [[e["day"], e["desc"],
                        money(e["debit"]) if e["debit"] else "-",
                        money(e["credit"]) if e["credit"] else "-",
                        money(e["balance"])] for e in stmt["entries"]])
        lay.addWidget(t)
        btns = QHBoxLayout()
        print_btn = QPushButton("طباعة الكشف")
        preview_btn = QPushButton("معاينة")
        pdf_btn = QPushButton("حفظ PDF")
        close_btn = QPushButton("رجوع")
        close_btn.clicked.connect(dlg.reject)

        def do_print():
            try:
                printing.print_html(self.conn, core.statement_html(stmt),
                                    "statement_printed", debt["name"])
            except Exception as e:
                core.log_error(e, "print statement")
                QMessageBox.warning(dlg, "الطباعة", core.friendly_error(e))

        def do_preview():
            try:
                printing.preview_html(dlg, self.conn,
                                      core.statement_html(stmt),
                                      f"كشف حساب {debt['name']}")
            except Exception as e:
                core.log_error(e, "preview statement")
                QMessageBox.warning(dlg, "المعاينة", core.friendly_error(e))

        def do_pdf():
            path, _ = QFileDialog.getSaveFileName(
                dlg, "حفظ كشف الحساب PDF",
                f"كشف-حساب-{debt['name']}.pdf", "PDF (*.pdf)")
            if not path:
                return
            try:
                printing.save_html_pdf(self.conn, core.statement_html(stmt),
                                       path, "statement_pdf")
                QMessageBox.information(dlg, "تم", f"اتحفظ الكشف في:\n{path}")
            except Exception as e:
                core.log_error(e, "statement pdf")
                QMessageBox.warning(dlg, "حفظ PDF", core.friendly_error(e))

        print_btn.clicked.connect(do_print)
        preview_btn.clicked.connect(do_preview)
        pdf_btn.clicked.connect(do_pdf)
        for b in (print_btn, preview_btn, pdf_btn, close_btn):
            btns.addWidget(b)
        lay.addLayout(btns)
        dlg.exec()

    # ---------- Supplier debts (ديون الموردين) ----------
    def page_supplier_debts(self):
        w, lay = self.page_wrap("ديون الموردين")
        debts = core.list_supplier_debts(self.conn)
        owing = [d for d in debts if d["balance"] > 0]
        row = QHBoxLayout()
        for title, value in [
                ("إجمالي اللي علينا للموردين",
                 money(sum(d["balance"] for d in owing))),
                ("موردين ليهم فلوس عندنا", str(len(owing)))]:
            c, _ = card(title, value)
            row.addWidget(c)
        lay.addLayout(row)
        lay.addWidget(QLabel(
            "الشراء الآجل من تاجر الجملة بيتسجل هنا بدل دفتر التاجر: "
            "اشتري من صفحة المشتريات وادفع جزء، والمتبقي يبقى دين."))
        self.sup_debt_search = QLineEdit(
            placeholderText="ابحث باسم المورد أو موبايله…")
        self.sup_debt_search.textChanged.connect(self.refresh_supplier_debts)
        lay.addWidget(self.sup_debt_search)
        self.sup_debt_table = make_table(
            ["المورد", "موبايل", "اللي علينا", "آخر حركة", "أقدم دين"])
        lay.addWidget(self.sup_debt_table)
        btns = QHBoxLayout()
        for label, fn in [("تسجيل سداد للمورد", self.supplier_repay_dialog),
                          ("كشف حساب المورد",
                           self.supplier_statement_dialog)]:
            b = QPushButton(label)
            b.clicked.connect(lambda _, f=fn: self._selected_supplier_debt(f))
            btns.addWidget(b)
        lay.addLayout(btns)
        self.refresh_supplier_debts()
        return w

    def refresh_supplier_debts(self):
        self.sup_debt_rows = core.list_supplier_debts(
            self.conn, self.sup_debt_search.text())
        fill_table(self.sup_debt_table, [
            [d["name"], d["phone"] or "-", money(d["balance"]),
             d["last_movement"] or "-",
             f"{d['oldest_age_days']} يوم"
             if d["oldest_age_days"] is not None else "-"]
            for d in self.sup_debt_rows])

    def _selected_supplier_debt(self, fn):
        row = self.sup_debt_table.currentRow()
        if row < 0 or row >= len(self.sup_debt_rows):
            QMessageBox.information(self, "ديون الموردين", "اختار مورد الأول")
            return
        fn(self.sup_debt_rows[row])

    def supplier_repay_dialog(self, debt):
        if debt["balance"] <= 0:
            QMessageBox.information(
                self, "السداد", f"ما عليكش حاجة لـ{debt['name']}")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"سداد للمورد — {debt['name']}")
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel(f"اللي عليك: {money(debt['balance'])}"))
        amount = QLineEdit(placeholderText="مبلغ السداد")
        method = QComboBox()
        method.addItems(core.PAYMENT_METHODS)
        note = QLineEdit(placeholderText="ملحوظة (اختياري)")
        form = QFormLayout()
        form.addRow("المبلغ", amount)
        form.addRow("طريقة الدفع", method)
        form.addRow("ملحوظة", note)
        lay.addLayout(form)
        ok = QPushButton("تسجيل السداد", objectName="primary")
        cancel = QPushButton("رجوع")
        cancel.clicked.connect(dlg.reject)
        lay.addWidget(ok)
        lay.addWidget(cancel)
        def do_pay():
            try:
                value = float(amount.text())
                _pid, remaining = core.record_supplier_payment(
                    self.conn, debt["id"], value, method.currentText(),
                    note.text().strip(), self.user["username"])
            except (ValueError, TypeError) as e:
                QMessageBox.warning(dlg, "السداد", core.friendly_error(e)
                                    if not isinstance(e, ValueError)
                                    else str(e))
                return
            dlg.accept()
            QMessageBox.information(
                self, "تم السداد",
                f"اتسجل سداد {money(value)} لـ{debt['name']}،"
                f" والمتبقي {money(remaining)}")
            self.show_page(6)
        ok.clicked.connect(do_pay)
        dlg.exec()

    def supplier_statement_dialog(self, debt):
        stmt = core.supplier_statement(self.conn, debt["id"])
        dlg = QDialog(self)
        dlg.setWindowTitle(f"كشف حساب مورد — {debt['name']}")
        dlg.resize(760, 560)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel(
            f"{debt['name']} — اللي علينا: {money(stmt['balance'])}",
            objectName="title"))
        t = make_table(["اليوم", "الحركة", "علينا", "سددنا/رجعنا", "الرصيد"])
        fill_table(t, [[e["day"], e["desc"],
                        money(e["debit"]) if e["debit"] else "-",
                        money(e["credit"]) if e["credit"] else "-",
                        money(e["balance"])] for e in stmt["entries"]])
        lay.addWidget(t)
        btns = QHBoxLayout()
        for label, action in [("طباعة الكشف", "print"), ("معاينة", "preview"),
                              ("حفظ PDF", "pdf"), ("رجوع", "close")]:
            b = QPushButton(label)
            if action == "close":
                b.clicked.connect(dlg.reject)
            else:
                b.clicked.connect(lambda _, a=action: self._supplier_stmt_doc(
                    dlg, stmt, debt, a))
            btns.addWidget(b)
        lay.addLayout(btns)
        dlg.exec()

    def _supplier_stmt_doc(self, dlg, stmt, debt, action):
        html = core.statement_html(
            {"customer": stmt["supplier"], "entries": stmt["entries"],
             "balance": stmt["balance"], "currency": stmt["currency"],
             "shop_name": stmt["shop_name"]})
        try:
            if action == "print":
                printing.print_html(self.conn, html,
                                    "supplier_statement_printed",
                                    debt["name"])
            elif action == "preview":
                printing.preview_html(dlg, self.conn, html,
                                      f"كشف حساب {debt['name']}")
            else:
                path, _ = QFileDialog.getSaveFileName(
                    dlg, "حفظ كشف الحساب PDF",
                    f"كشف-حساب-مورد-{debt['name']}.pdf", "PDF (*.pdf)")
                if path:
                    printing.save_html_pdf(self.conn, html, path,
                                           "supplier_statement_pdf")
                    QMessageBox.information(dlg, "تم",
                                            f"اتحفظ الكشف في:\n{path}")
        except Exception as e:
            core.log_error(e, "supplier statement")
            QMessageBox.warning(dlg, "الكشف", core.friendly_error(e))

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
        self.buy_qty = QDoubleSpinBox(minimum=0.001, maximum=1000000,
                                      decimals=3, value=1)
        self.buy_cost = QLineEdit(placeholderText="تكلفة الوحدة")
        self.buy_paid = QLineEdit(
            placeholderText="المدفوع دلوقتي (فاضي = كله، أقل = الباقي آجل)")
        self.buy_method = QComboBox()
        self.buy_method.addItems(core.PAYMENT_METHODS)
        form.addRow("المنتج", self.buy_product)
        form.addRow("المورد", self.buy_supplier)
        form.addRow("الكمية", self.buy_qty)
        form.addRow("التكلفة", self.buy_cost)
        form.addRow("المدفوع للمورد", self.buy_paid)
        form.addRow("طريقة الدفع", self.buy_method)
        btn = QPushButton("تسجيل شراء وإضافة للمخزون", objectName="primary")
        btn.clicked.connect(self.do_purchase)
        self.purchases_table = make_table(
            ["رقم", "اليوم", "المورد", "الإجمالي", "المدفوع", "المتبقي آجل"])
        ret_btn = QPushButton("مرتجع للمورد من الشراء المحدد")
        ret_btn.clicked.connect(self.supplier_return_dialog)
        lay.addLayout(form)
        lay.addWidget(btn)
        lay.addWidget(self.purchases_table)
        lay.addWidget(ret_btn)
        self.refresh_purchases()
        return w

    def refresh_purchases(self):
        self.purchase_rows = core.reports(self.conn)["purchases"]
        fill_table(self.purchases_table, [
            [p["id"], p["day"], p["supplier"] or "-", money(p["total"]),
             money(p["paid"] if p["paid"] is not None else p["total"]),
             money(p["total"] - (p["paid"] if p["paid"] is not None
                                 else p["total"]))]
            for p in self.purchase_rows])

    def supplier_return_dialog(self):
        if self.user["role"] != "مدير":
            QMessageBox.warning(self, "مرتجع مورد",
                                "مرتجع المورد بصلاحية المدير بس")
            return
        row = self.purchases_table.currentRow()
        if row < 0 or row >= len(self.purchase_rows):
            QMessageBox.information(self, "مرتجع مورد",
                                    "اختار فاتورة شراء الأول")
            return
        purchase = self.purchase_rows[row]
        items = [i for i in core.purchase_items_of(self.conn, purchase["id"])
                 if i["returnable"] > 0]
        if not items:
            QMessageBox.information(self, "مرتجع مورد",
                                    "مفيش أصناف قابلة للإرجاع")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"مرتجع للمورد — شراء {purchase['id']}")
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("المرتجع بينقص المخزون وينقص اللي عليك للمورد"))
        spins = []
        for i in items:
            r = QHBoxLayout()
            r.addWidget(QLabel(
                f"{i['name']} — اشتريت {i['qty']:g}، "
                f"قابل للإرجاع {i['returnable']:g}"))
            spin = QDoubleSpinBox(minimum=0, maximum=i["returnable"],
                                  decimals=3)
            spins.append((i["id"], spin))
            r.addWidget(spin)
            lay.addLayout(r)
        reason = QLineEdit(placeholderText="سبب المرتجع (اختياري)")
        lay.addWidget(reason)
        ok = QPushButton("تنفيذ المرتجع", objectName="primary")
        cancel = QPushButton("رجوع")
        cancel.clicked.connect(dlg.reject)
        lay.addWidget(ok)
        lay.addWidget(cancel)
        def do_return():
            chosen = [(item_id, sp.value()) for item_id, sp in spins
                      if sp.value() > 0]
            if not chosen:
                QMessageBox.information(dlg, "مرتجع مورد", "اختار كمية الأول")
                return
            try:
                _rid, total = core.return_to_supplier(
                    self.conn, purchase["id"], chosen,
                    self.user["username"], self.user["role"],
                    reason.text().strip())
            except ValueError as e:
                QMessageBox.warning(dlg, "مرتجع مورد", str(e))
                return
            dlg.accept()
            QMessageBox.information(
                self, "تم المرتجع",
                f"نقص المخزون واللي عليك للمورد بقيمة {money(total)}")
            self.show_page(7)
        ok.clicked.connect(do_return)
        dlg.exec()

    def do_purchase(self):
        try:
            paid = (float(self.buy_paid.text())
                    if self.buy_paid.text().strip() else None)
            _pid, total = core.make_purchase(
                self.conn,
                [(self.buy_product.currentData(), self.buy_qty.value(),
                  float(self.buy_cost.text() or 0))],
                self.buy_supplier.currentData(), paid=paid,
                payment=self.buy_method.currentText(),
                username=self.user["username"])
        except Exception as e:
            core.log_error(e, "purchase")
            QMessageBox.warning(self, "خطأ", core.friendly_error(e))
            return
        self.buy_paid.clear()
        self.refresh_purchases()
        remaining = total - (paid if paid is not None else total)
        QMessageBox.information(
            self, "تم",
            "اتسجل الشراء وزاد المخزون"
            + (f"، والمتبقي آجل على المورد {money(remaining)}"
               if remaining > 0 else ""))

    # ---------- Day closing / drawer ----------
    def page_closing(self):
        w, lay = self.page_wrap("تقفيل اليوم والخزنة")
        lay.addWidget(QLabel(
            "عدّ الدرج آخر اليوم وقارن: المتوقع من مبيعات الكاش وسداد "
            "الآجل ناقص المرتجعات، والفرق يبان على طول."))
        form = QFormLayout()
        self.close_opening = QLineEdit(
            placeholderText="الفكة اللي بدأت بيها اليوم في الدرج")
        self.close_counted = QLineEdit(
            placeholderText="المبلغ اللي عديته في الدرج فعليًا")
        self.close_note = QLineEdit(placeholderText="ملحوظة (اختياري)")
        form.addRow("الرصيد الافتتاحي", self.close_opening)
        form.addRow("المعدود في الدرج", self.close_counted)
        form.addRow("ملحوظة", self.close_note)
        lay.addLayout(form)
        self.close_result = QLabel("", objectName="cardValue")
        lay.addWidget(self.close_result)
        btns = QHBoxLayout()
        preview = QPushButton("احسب المتوقع")
        preview.clicked.connect(lambda: self.do_close_day(save=False))
        close_btn = QPushButton("تقفيل اليوم وحفظ", objectName="primary")
        close_btn.clicked.connect(lambda: self.do_close_day(save=True))
        btns.addWidget(preview)
        btns.addWidget(close_btn)
        lay.addLayout(btns)
        lay.addWidget(QLabel("تقارير تقفيل سابقة", objectName="title"))
        self.closings_table = make_table(
            ["اليوم", "افتتاحي", "مبيعات كاش", "سداد كاش", "مرتجعات",
             "المتوقع", "المعدود", "الفرق", "بواسطة"])
        lay.addWidget(self.closings_table)
        self.refresh_closings()
        self.do_close_day(save=False, quiet=True)
        return w

    def refresh_closings(self):
        fill_table(self.closings_table, [
            [c["day"], money(c["opening_cash"]), money(c["cash_sales"]),
             money(c["cash_debt_collected"]), money(c["cash_returns"]),
             money(c["expected_cash"]),
             money(c["counted_cash"]) if c["counted_cash"] is not None else "-",
             money(c["difference"]) if c["difference"] is not None else "-",
             c["username"] or "-"] for c in core.list_closings(self.conn)])

    def do_close_day(self, save, quiet=False):
        try:
            opening = float(self.close_opening.text() or 0)
        except ValueError:
            if not quiet:
                QMessageBox.warning(self, "تقفيل اليوم",
                                    "الرصيد الافتتاحي لازم يكون رقم")
            return
        if not save:
            r = core.day_summary(self.conn, opening_cash=opening)
            self.close_result.setText(
                f"المتوقع في الدرج: {money(r['expected_cash'])}"
                f"  (افتتاحي {money(r['opening_cash'])} + كاش "
                f"{money(r['cash_sales'])} + سداد "
                f"{money(r['cash_debt_collected'])} - مرتجعات "
                f"{money(r['cash_returns'])})")
            return
        try:
            counted = float(self.close_counted.text())
        except ValueError:
            QMessageBox.warning(self, "تقفيل اليوم",
                                "اكتب المبلغ اللي عديته في الدرج")
            return
        try:
            r = core.close_day(self.conn, opening, counted,
                               self.user["username"],
                               note=self.close_note.text().strip())
        except ValueError as e:
            QMessageBox.warning(self, "تقفيل اليوم", str(e))
            return
        diff = r["difference"]
        verdict = ("الدرج مظبوط على المتوقع" if diff == 0 else
                   f"فيه زيادة {money(diff)}" if diff > 0 else
                   f"فيه عجز {money(-diff)}")
        self.close_result.setText(
            f"المتوقع {money(r['expected_cash'])} — المعدود "
            f"{money(r['counted_cash'])} — {verdict}")
        self.refresh_closings()
        QMessageBox.information(
            self, "اتقفل اليوم",
            core.closing_text(r, CURRENCY) + f"\n{verdict}")

    # ---------- Reports ----------
    def page_reports(self):
        w, lay = self.page_wrap("التقارير")
        # Period filter: today / week / month / custom / all time.
        filt = QHBoxLayout()
        self.period_combo = QComboBox()
        for label, key in [("من أول ما ركبت", "all"), ("النهاردة", "today"),
                           ("آخر 7 أيام", "week"), ("الشهر ده", "month"),
                           ("فترة مخصصة", "custom")]:
            self.period_combo.addItem(label, key)
        idx = self.period_combo.findData(self.report_period)
        if idx >= 0:
            self.period_combo.setCurrentIndex(idx)
        self.period_from = QDateEdit(QDate.currentDate().addDays(-30))
        self.period_to = QDateEdit(QDate.currentDate())
        for d in (self.period_from, self.period_to):
            d.setCalendarPopup(True)
            d.setDisplayFormat("yyyy-MM-dd")
            d.setEnabled(self.report_period == "custom")
        apply_btn = QPushButton("عرض الفترة", objectName="primary")
        apply_btn.clicked.connect(self.apply_report_period)
        filt.addWidget(QLabel("الفترة"))
        filt.addWidget(self.period_combo)
        filt.addWidget(QLabel("من"))
        filt.addWidget(self.period_from)
        filt.addWidget(QLabel("لحد"))
        filt.addWidget(self.period_to)
        filt.addWidget(apply_btn)
        lay.addLayout(filt)
        self.report_cards_row = QHBoxLayout()
        lay.addLayout(self.report_cards_row)
        lay.addWidget(QLabel("حسب طريقة الدفع", objectName="title"))
        self.pay_table = make_table(["طريقة الدفع", "حركات", "الإجمالي"])
        lay.addWidget(self.pay_table)
        lay.addWidget(QLabel("الأكثر مبيعًا", objectName="title"))
        self.top_table = make_table(["المنتج", "الكمية المباعة", "الإجمالي"])
        lay.addWidget(self.top_table)
        lay.addWidget(QLabel("سجل الفواتير", objectName="title"))
        search_row = QHBoxLayout()
        self.sales_search = QLineEdit(
            placeholderText="ابحث برقم الفاتورة أو العميل أو التاريخ أو الكاشير…")
        self.sales_search.setText(self.sales_search_text)
        self.sales_search.returnPressed.connect(self.apply_sales_search)
        search_btn = QPushButton("بحث")
        search_btn.clicked.connect(self.apply_sales_search)
        search_row.addWidget(self.sales_search)
        search_row.addWidget(search_btn)
        lay.addLayout(search_row)
        self.sales_table = make_table(
            ["رقم", "اليوم", "العميل", "الدفع", "قبل الخصم",
             "الخصم", "الإجمالي", "مرتجع", "الحالة"])
        lay.addWidget(self.sales_table)
        pager = QHBoxLayout()
        prev_btn = QPushButton("الصفحة اللي قبلها")
        prev_btn.clicked.connect(lambda: self.turn_sales_page(-1))
        next_btn = QPushButton("الصفحة اللي بعدها")
        next_btn.clicked.connect(lambda: self.turn_sales_page(1))
        self.sales_page_label = QLabel("")
        pager.addWidget(prev_btn)
        pager.addWidget(self.sales_page_label)
        pager.addWidget(next_btn)
        lay.addLayout(pager)
        btns = QHBoxLayout()
        for label, fn in [("إعادة طباعة الفاتورة المحددة", self.print_sale),
                          ("معاينة قبل الطباعة", self.preview_sale),
                          ("حفظ PDF", self.pdf_sale),
                          ("مرتجع من الفاتورة المحددة", self.return_sale_dialog),
                          ("إلغاء الفاتورة المحددة", self.cancel_sale_dialog)]:
            b = QPushButton(label)
            b.clicked.connect(lambda _, f=fn: self._selected_sale(f))
            btns.addWidget(b)
        lay.addLayout(btns)
        lay.addWidget(QLabel("تصدير للمحاسب (إكسل)", objectName="title"))
        exp_btns = QHBoxLayout()
        for label, kind in [("تصدير المبيعات", "sales"),
                            ("تصدير المنتجات", "products"),
                            ("تصدير ديون العملاء", "customer_debts"),
                            ("تصدير ديون الموردين", "supplier_debts")]:
            b = QPushButton(label)
            b.clicked.connect(lambda _, k=kind: self.do_export(k))
            exp_btns.addWidget(b)
        lay.addLayout(exp_btns)
        self.refresh_reports()
        return w

    def do_export(self, kind):
        names = {"sales": "المبيعات", "products": "المنتجات",
                 "customer_debts": "ديون-العملاء",
                 "supplier_debts": "ديون-الموردين"}
        path, _ = QFileDialog.getSaveFileName(
            self, "تصدير إكسل", f"{names[kind]}.xlsx",
            "Excel (*.xlsx);;CSV (*.csv)")
        if not path:
            return
        try:
            count = core.export_data(
                self.conn, kind, path, self.report_from, self.report_to,
                self.user["username"])
        except Exception as e:
            core.log_error(e, "export")
            QMessageBox.warning(self, "التصدير", core.friendly_error(e))
            return
        QMessageBox.information(
            self, "تم التصدير", f"اتصدر {count} صف في:\n{path}")

    def apply_report_period(self):
        self.report_period = self.period_combo.currentData()
        custom = self.report_period == "custom"
        self.period_from.setEnabled(custom)
        self.period_to.setEnabled(custom)
        if custom:
            self.report_from = self.period_from.date().toString("yyyy-MM-dd")
            self.report_to = self.period_to.date().toString("yyyy-MM-dd")
            if self.report_from > self.report_to:
                QMessageBox.warning(self, "الفترة",
                                    "تاريخ البداية بعد تاريخ النهاية")
                return
        else:
            self.report_from, self.report_to = core.period_range(
                self.report_period)
        self.refresh_reports()

    def apply_sales_search(self):
        self.sales_search_text = self.sales_search.text().strip()
        self.sales_page = 1
        self.refresh_sales_log()

    def turn_sales_page(self, delta):
        self.sales_page = max(1, self.sales_page + delta)
        self.refresh_sales_log()

    def refresh_sales_log(self):
        rows, total = core.search_sales(
            self.conn, self.sales_search_text, self.sales_page, 25)
        if not rows and total and self.sales_page > 1:
            self.sales_page -= 1
            rows, total = core.search_sales(
                self.conn, self.sales_search_text, self.sales_page, 25)
        self.sales_rows = rows
        fill_table(self.sales_table, [
            [s["id"], s["day"], s["customer"] or "-", s["payment"],
             money(s["subtotal"] or s["total"]),
             money(s["discount_amount"] or 0), money(s["total"]),
             money(s["returned_total"] or 0),
             s["status"] or core.SALE_ACTIVE] for s in rows])
        pages = max(1, -(-total // 25))
        self.sales_page_label.setText(
            f"صفحة {self.sales_page} من {pages} — {total} فاتورة")

    def refresh_reports(self):
        r = core.reports(self.conn, self.report_from, self.report_to)
        while self.report_cards_row.count():
            item = self.report_cards_row.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        period_label = {"all": "من أول ما ركبت", "today": "النهاردة",
                        "week": "آخر 7 أيام", "month": "الشهر ده",
                        "custom": "الفترة المختارة"}[self.report_period]
        for title, value in [
                (f"صافي المبيعات ({period_label})", money(r["total"])),
                (f"مكسب الفترة ({period_label})", money(r["profit"])),
                ("عدد الفواتير", str(r["count"])),
                ("المرتجعات", money(r["returns_total"])),
                ("الخصومات", money(r["discount_total"])),
                ("ضريبة الفترة", money(r["tax_total"])),
                ("اللي علينا للموردين", money(r["total_supplier_debt"]))]:
            c, _ = card(title, value)
            self.report_cards_row.addWidget(c)
        fill_table(self.pay_table, [[p["payment"], p["c"], money(p["t"])]
                                    for p in r["by_payment"]])
        fill_table(self.top_table, [[p["name"], p["q"], money(p["t"])]
                                    for p in r["top"]])
        self.refresh_sales_log()

    def _selected_sale(self, fn):
        row = self.sales_table.currentRow()
        if row < 0 or row >= len(self.sales_rows):
            QMessageBox.information(self, "سجل الفواتير", "اختار فاتورة الأول")
            return
        fn(self.sales_rows[row]["id"])

    def return_sale_dialog(self, sale_id):
        if self.user["role"] != "مدير":
            QMessageBox.warning(self, "المرتجع", "المرتجع بصلاحية المدير بس")
            return
        items = [i for i in core.sale_items_of(self.conn, sale_id)
                 if i["returnable"] > 0]
        if not items:
            QMessageBox.information(self, "المرتجع",
                                    "مفيش أصناف قابلة للإرجاع في الفاتورة دي")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"مرتجع من فاتورة {sale_id}")
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("اختار كمية الإرجاع لكل صنف (0 = مش هيرجع)"))
        spins = []
        for i in items:
            row = QHBoxLayout()
            row.addWidget(QLabel(f"{i['name']} — اتباع {i['qty']:g}، "
                                 f"قابل للإرجاع {i['returnable']:g}"))
            spin = QDoubleSpinBox(minimum=0, maximum=i["returnable"],
                                  decimals=3)
            spins.append((i["id"], spin))
            row.addWidget(spin)
            lay.addLayout(row)
        reason = QLineEdit(placeholderText="سبب المرتجع (اختياري)")
        lay.addWidget(reason)
        full = QPushButton("إرجاع الفاتورة كلها")
        full.clicked.connect(lambda: [sp.setValue(sp.maximum())
                                      for _id, sp in spins])
        lay.addWidget(full)
        btns = QHBoxLayout()
        ok = QPushButton("تنفيذ المرتجع", objectName="primary")
        cancel = QPushButton("رجوع")
        cancel.clicked.connect(dlg.reject)
        btns.addWidget(ok)
        btns.addWidget(cancel)
        lay.addLayout(btns)
        def do_return():
            chosen = [(item_id, sp.value()) for item_id, sp in spins
                      if sp.value() > 0]
            if not chosen:
                QMessageBox.information(dlg, "المرتجع", "اختار كمية الأول")
                return
            try:
                _rid, refund = core.return_sale(
                    self.conn, sale_id, chosen, self.user["username"],
                    self.user["role"], reason.text().strip())
            except ValueError as e:
                QMessageBox.warning(dlg, "المرتجع", str(e))
                return
            dlg.accept()
            QMessageBox.information(
                self, "تم المرتجع",
                f"رجع للمخزون، وقيمة المرتجع {money(refund)}")
            self.show_page(9)
        ok.clicked.connect(do_return)
        dlg.exec()

    def cancel_sale_dialog(self, sale_id):
        if self.user["role"] != "مدير":
            QMessageBox.warning(self, "إلغاء فاتورة",
                                "إلغاء الفاتورة بصلاحية المدير بس")
            return
        answer = QMessageBox.question(
            self, "إلغاء فاتورة",
            f"تلغي فاتورة {sale_id}؟ الأصناف هترجع للمخزون،"
            " والفاتورة هتفضل مسجلة بحالة ملغاة في التقارير والتدقيق.")
        if answer != QMessageBox.Yes:
            return
        try:
            core.cancel_sale(self.conn, sale_id, self.user["username"],
                             self.user["role"])
        except ValueError as e:
            QMessageBox.warning(self, "إلغاء فاتورة", str(e))
            return
        QMessageBox.information(self, "تم", "اتلغت الفاتورة ورجع المخزون")
        self.show_page(9)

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
        form.addRow("طابعة الفواتير", self.printer_combo)
        self.paper_combo = QComboBox()
        self.paper_combo.addItem("رول حراري 80 مم", "80")
        self.paper_combo.addItem("ورق A4", "A4")
        idx = self.paper_combo.findData(
            core.get_setting(self.conn, "receipt_paper", "80"))
        if idx >= 0:
            self.paper_combo.setCurrentIndex(idx)
        form.addRow("مقاس ورق الفاتورة", self.paper_combo)
        self.expiry_alert = QLineEdit(str(core.expiry_alert_days(self.conn)))
        form.addRow("تنبيه الصلاحية قبل انتهائها بكام يوم", self.expiry_alert)
        max_pct, cashier_max = core.discount_limits(self.conn)
        self.discount_max = QLineEdit(f"{max_pct:g}")
        form.addRow("أقصى خصم مسموح %", self.discount_max)
        self.discount_cashier_max = QLineEdit(f"{cashier_max:g}")
        form.addRow("أقصى خصم للكاشير %", self.discount_cashier_max)
        self.debt_alert = QLineEdit(str(core.debt_alert_days(self.conn)))
        form.addRow("تنبيه الدين القديم بعد كام يوم", self.debt_alert)
        self.tax_rate_field = QLineEdit(f"{core.tax_rate(self.conn):g}")
        form.addRow("ضريبة القيمة المضافة % (0 = من غير ضريبة)",
                    self.tax_rate_field)
        self.tax_registration = QLineEdit(
            core.get_setting(self.conn, "tax_registration", ""))
        form.addRow("رقم التسجيل الضريبي (بيظهر في الفاتورة)",
                    self.tax_registration)
        self.theme_ink = QLineEdit(core.get_setting(self.conn, "theme_ink", INK))
        self.theme_accent = QLineEdit(core.get_setting(self.conn, "theme_accent", LIME))
        self.theme_bg = QLineEdit(core.get_setting(self.conn, "theme_bg", BG))
        form.addRow("لون الهوية الأساسي (hex)", self.theme_ink)
        form.addRow("لون الإجراء المهم (hex)", self.theme_accent)
        form.addRow("لون الخلفية (hex)", self.theme_bg)
        save = QPushButton("حفظ", objectName="primary")
        save.clicked.connect(self.save_settings)
        lay.addLayout(form)
        lay.addWidget(save)
        lay.addWidget(QLabel(
            "سطر الضريبة اختياري للمحلات المسجلة، وهو مش فاتورة "
            "إلكترونية رسمية ولا ربط بمصلحة الضرائب."))
        # ---- License / activation / updates ----
        lay.addWidget(QLabel("الترخيص والتفعيل", objectName="title"))
        st = licensing.license_status(self.conn)
        plan = licensing.PLANS.get(st["plan"], st["plan"] or "-")
        if st["state"] == "trial":
            lic_text = (f"نسخة تجريبية بكل المميزات، باقي {st['days_left']} يوم "
                        f"(تنتهي {st['expires']})")
        elif st["state"] == "active":
            lic_text = f"مفعلة: باقة {plan}" + (
                f"، باقي {st['days_left']} يوم (تنتهي {st['expires']})"
                if st["days_left"] is not None else "، مدى الحياة")
        else:
            lic_text = (st.get("reason") or "الترخيص منتهي") + (
                ". البيع والشراء واقفين لحد التفعيل، وبياناتك زي ما هي.")
        lay.addWidget(QLabel(lic_text))
        lay.addWidget(QLabel(
            "الباقة الأساسية: بيع ومخزون ومنتجات وتقارير وطباعة. "
            "الاحترافية بتضيف: آجل وديون عملاء وموردين، تقفيل يوم، "
            "تصدير إكسل، سعر جملة، ملصقات باركود، وسطر ضريبة."))
        lay.addWidget(QLabel(f"كود جهازك: {st['device']}"))
        lay.addWidget(QLabel(
            "ابعت كود الجهاز للدعم وخد مفتاح التفعيل، والصقه هنا. "
            "التفعيل بيشتغل أوفلاين ومش محتاج نت."))
        self.license_key_field = QLineEdit(
            placeholderText="الصق مفتاح التفعيل هنا")
        lay.addWidget(self.license_key_field)
        lic_btns = QHBoxLayout()
        activate_btn = QPushButton("تفعيل", objectName="primary")
        activate_btn.clicked.connect(self.do_activate)
        update_btn = QPushButton("فحص تحديث جديد")
        update_btn.clicked.connect(self.do_check_update)
        lic_btns.addWidget(activate_btn)
        lic_btns.addWidget(update_btn)
        lay.addLayout(lic_btns)
        lay.addWidget(QLabel(f"إصدار البرنامج: {paths.APP_VERSION}"))
        lay.addWidget(QLabel("النسخ الاحتياطي والاسترجاع", objectName="title"))
        lay.addWidget(QLabel(
            "كل نسخة باسمها وتوقيتها ومش بتتكتب فوق اللي قبلها. "
            "اختار فولدر على فلاشة أو Drive عشان النسخ ما تبقاش "
            "على نفس الجهاز بس."))
        self.backup_folder_label = QLabel(
            f"فولدر النسخ الحالي: {core.backup_folder(self.conn)}")
        lay.addWidget(self.backup_folder_label)
        backup_btns = QHBoxLayout()
        backup = QPushButton("عمل نسخة احتياطية دلوقتي", objectName="primary")
        backup.clicked.connect(self.do_backup)
        choose_folder = QPushButton("اختيار فولدر النسخ")
        choose_folder.clicked.connect(self.choose_backup_folder)
        backup_btns.addWidget(backup)
        backup_btns.addWidget(choose_folder)
        lay.addLayout(backup_btns)
        self.backups_table = make_table(["النسخة", "التوقيت", "الحجم"])
        lay.addWidget(self.backups_table)
        restore = QPushButton("استرجاع النسخة المحددة")
        restore.clicked.connect(self.do_restore)
        lay.addWidget(restore)
        self.refresh_backups()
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
        lay.addWidget(QLabel("إدارة المستخدمين", objectName="title"))
        lay.addWidget(QLabel(
            "اعمل حساب لكل كاشير عشان كل بيعة تبقى باسم اللي باعها، "
            "مش كله على حساب صاحب المحل."))
        user_form = QFormLayout()
        self.new_username = QLineEdit(placeholderText="اسم مستخدم الكاشير")
        self.new_user_pw = QLineEdit(placeholderText="8 حروف على الأقل")
        self.new_user_pw.setEchoMode(QLineEdit.Password)
        self.new_user_role = QComboBox()
        self.new_user_role.addItems(core.ROLES)
        self.new_user_role.setCurrentText("كاشير")
        user_form.addRow("اسم المستخدم", self.new_username)
        user_form.addRow("كلمة المرور", self.new_user_pw)
        user_form.addRow("الدور", self.new_user_role)
        lay.addLayout(user_form)
        add_user = QPushButton("إضافة مستخدم", objectName="primary")
        add_user.clicked.connect(self.do_create_user)
        lay.addWidget(add_user)
        self.users_table = make_table(["المستخدم", "الدور", "الحالة"])
        lay.addWidget(self.users_table)
        user_btns = QHBoxLayout()
        for label, fn in [("تعطيل / تفعيل المحدد", self.do_toggle_user),
                          ("تغيير دور المحدد", self.do_change_role),
                          ("إعادة تعيين كلمة مرور المحدد",
                           self.do_reset_password)]:
            b = QPushButton(label)
            b.clicked.connect(fn)
            user_btns.addWidget(b)
        lay.addLayout(user_btns)
        self.refresh_users()
        lay.addWidget(QLabel("سجل التدقيق (آخر 30 حركة)", objectName="title"))
        audit_table = make_table(["الوقت", "المستخدم", "الحركة", "تفاصيل"])
        rows = self.conn.execute(
            "SELECT ts,username,action,details FROM audit_log ORDER BY id DESC LIMIT 30")
        fill_table(audit_table, [[r["ts"], r["username"], r["action"], r["details"]]
                                 for r in rows])
        lay.addWidget(audit_table)
        lay.addStretch()
        return w


    def do_activate(self):
        try:
            st = licensing.activate(self.conn,
                                    self.license_key_field.text())
        except ValueError as e:
            QMessageBox.warning(self, "التفعيل", str(e))
            return
        self.license_status = st
        QMessageBox.information(
            self, "تم التفعيل",
            f"اتفعّلت باقة {licensing.PLANS.get(st['plan'], st['plan'])}"
            + (f"، باقي {st['days_left']} يوم"
               if st["days_left"] is not None else " مدى الحياة")
            + ". اقفل البرنامج وافتحه عشان كل الصفحات تتفتح.")
        self.show_page(10)

    def do_check_update(self):
        answer = QMessageBox.question(
            self, "فحص التحديث",
            "الفحص محتاج نت لحظة واحدة عشان يسأل GitHub عن إصدار جديد. "
            "أكمل؟")
        if answer != QMessageBox.Yes:
            return
        try:
            result = core.check_update(self.conn)
        except ValueError as e:
            QMessageBox.warning(self, "التحديث", str(e))
            return
        if not result["available"]:
            QMessageBox.information(
                self, "التحديث", "انت على أحدث إصدار متاح.")
            return
        answer = QMessageBox.question(
            self, "فيه تحديث جديد",
            f"الإصدار الجديد: {result['name']}\n"
            "تفتح صفحة التحميل؟ بياناتك في مكان آمن ومش هتتأثر "
            "بالتحديث، واعمل نسخة احتياطية قبل التثبيت احتياطيًا.")
        if answer == QMessageBox.Yes:
            QDesktopServices.openUrl(QUrl(result["url"]))

    def refresh_backups(self):
        self.backup_rows = core.list_backups(self.conn)
        fill_table(self.backups_table, [
            [b["name"], b["mtime"].replace("T", " "),
             f"{b['size'] / 1024:.0f} KB"] for b in self.backup_rows])

    def do_backup(self):
        try:
            dest = core.backup(conn=self.conn)
        except Exception as e:
            core.log_error(e, "backup")
            QMessageBox.warning(self, "نسخ احتياطي", core.friendly_error(e))
            return
        self.refresh_backups()
        QMessageBox.information(self, "نسخ احتياطي", f"اتحفظت نسخة في:\n{dest}")

    def choose_backup_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self, "اختار فولدر النسخ الاحتياطي (فلاشة أو Drive)")
        if not folder:
            return
        core.set_setting(self.conn, "backup_folder", folder)
        self.backup_folder_label.setText(f"فولدر النسخ الحالي: {folder}")
        self.refresh_backups()
        QMessageBox.information(
            self, "فولدر النسخ",
            "النسخ الجاية هتتحفظ في الفولدر ده. اعمل نسخة دلوقتي للتأكد.")

    def do_restore(self):
        row = self.backups_table.currentRow()
        if row < 0 or row >= len(self.backup_rows):
            QMessageBox.information(self, "استرجاع", "اختار نسخة الأول")
            return
        chosen = self.backup_rows[row]
        answer = QMessageBox.question(
            self, "استرجاع نسخة احتياطية",
            f"ترجع بياناتك لنسخة {chosen['name']}؟\n"
            "هيتعمل نسخة أمان من بياناتك الحالية الأول، "
            "وبعدين البرنامج هيعيد فتح قاعدة البيانات.")
        if answer != QMessageBox.Yes:
            return
        db_path = core.DB_PATH
        self.conn.close()
        try:
            safety = core.restore_backup(chosen["path"], db_path)
        except Exception as e:
            core.log_error(e, "restore backup")
            self.conn = core.init_db(seed=False)
            QMessageBox.warning(self, "استرجاع", core.friendly_error(e))
            return
        self.conn = core.init_db(seed=False)
        core.audit(self.conn, self.user["username"], "backup_restored",
                   chosen["path"])
        QMessageBox.information(
            self, "تم الاسترجاع",
            "رجعت بياناتك من النسخة المختارة."
            + (f"\nنسخة الأمان من بياناتك اللي قبلها في:\n{safety}"
               if safety else ""))
        self.show_page(10)

    def refresh_users(self):
        self.user_rows = core.list_users(self.conn)
        fill_table(self.users_table, [
            [u["username"], u["role"],
             "شغال" if u["active"] else "معطل"] for u in self.user_rows])

    def _selected_user(self):
        row = self.users_table.currentRow()
        if row < 0 or row >= len(self.user_rows):
            QMessageBox.information(self, "المستخدمين", "اختار مستخدم الأول")
            return None
        return self.user_rows[row]

    def do_create_user(self):
        try:
            core.create_user(self.conn, self.new_username.text(),
                             self.new_user_pw.text(),
                             self.new_user_role.currentText(),
                             self.user["username"])
        except Exception as e:
            QMessageBox.warning(self, "إضافة مستخدم", core.friendly_error(e))
            return
        self.new_username.clear()
        self.new_user_pw.clear()
        self.refresh_users()
        QMessageBox.information(self, "تم", "اتعمل الحساب ويقدر يدخل بيه دلوقتي")

    def do_toggle_user(self):
        u = self._selected_user()
        if not u:
            return
        try:
            core.set_user_active(self.conn, u["id"], not u["active"],
                                 self.user["username"])
        except ValueError as e:
            QMessageBox.warning(self, "المستخدمين", str(e))
            return
        self.refresh_users()

    def do_change_role(self):
        u = self._selected_user()
        if not u:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"دور {u['username']}")
        lay = QVBoxLayout(dlg)
        role = QComboBox()
        role.addItems(core.ROLES)
        role.setCurrentText(u["role"])
        lay.addWidget(role)
        ok = QPushButton("حفظ الدور", objectName="primary")
        lay.addWidget(ok)
        def save():
            try:
                core.set_user_role(self.conn, u["id"], role.currentText(),
                                   self.user["username"])
            except ValueError as e:
                QMessageBox.warning(dlg, "الدور", str(e))
                return
            dlg.accept()
            self.refresh_users()
        ok.clicked.connect(save)
        dlg.exec()

    def do_reset_password(self):
        u = self._selected_user()
        if not u:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"كلمة مرور جديدة — {u['username']}")
        lay = QVBoxLayout(dlg)
        pw = QLineEdit(placeholderText="8 حروف على الأقل")
        pw.setEchoMode(QLineEdit.Password)
        lay.addWidget(pw)
        ok = QPushButton("حفظ كلمة المرور", objectName="primary")
        lay.addWidget(ok)
        def save():
            try:
                core.admin_reset_password(self.conn, u["id"], pw.text(),
                                          self.user["username"])
            except ValueError as e:
                QMessageBox.warning(dlg, "كلمة المرور", str(e))
                return
            dlg.accept()
            QMessageBox.information(self, "تم",
                                    f"اتغيرت كلمة مرور {u['username']}")
        ok.clicked.connect(save)
        dlg.exec()

    def save_settings(self):
        core.set_setting(self.conn, "shop_name", self.shop_name.text())
        core.set_setting(self.conn, "shop_phone", self.shop_phone.text().strip())
        core.set_setting(self.conn, "shop_address", self.shop_address.text().strip())
        core.set_setting(self.conn, "receipt_thanks", self.receipt_thanks.text().strip())
        core.set_setting(self.conn, "printer_name",
                         self.printer_combo.currentData() or "")
        core.set_setting(self.conn, "receipt_paper",
                         self.paper_combo.currentData() or "80")
        try:
            days = int(float(self.expiry_alert.text()))
            if days >= 0:
                core.set_setting(self.conn, "expiry_alert_days", str(days))
        except ValueError:
            pass
        for field, key in [(self.discount_max, "discount_max_percent"),
                           (self.discount_cashier_max,
                            "discount_cashier_max_percent")]:
            try:
                value = float(field.text())
                if 0 <= value <= 100:
                    core.set_setting(self.conn, key, f"{value:g}")
            except ValueError:
                pass
        try:
            days = int(float(self.debt_alert.text()))
            if days >= 1:
                core.set_setting(self.conn, "debt_alert_days", str(days))
        except ValueError:
            pass
        try:
            rate = float(self.tax_rate_field.text() or 0)
            if 0 <= rate <= 100:
                core.set_setting(self.conn, "tax_rate", f"{rate:g}")
        except ValueError:
            pass
        core.set_setting(self.conn, "tax_registration",
                         self.tax_registration.text().strip())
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
    app.setApplicationName(paths.APP_NAME)
    app.setApplicationVersion(paths.APP_VERSION)
    _install_error_handler(app)
    try:
        paths.ensure_legacy_db()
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
