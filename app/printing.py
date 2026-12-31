"""Receipt printing via PySide6 QtPrintSupport (already installed with the app).

80mm thermal roll: page width fixed at 80mm, height grows with content.
No new libraries, no network.
"""
from PySide6.QtCore import QMarginsF, QRectF, QSizeF
from PySide6.QtGui import QPageLayout, QPageSize, QPainter, QTextDocument
from PySide6.QtPrintSupport import QPrintPreviewDialog, QPrinter, QPrinterInfo

from . import core

ROLL_WIDTH_MM = core.RECEIPT_WIDTH_MM
# Long roll segment; thermal printers cut at content end / feed setting.
ROLL_HEIGHT_MM = 297


def available_printers():
    """Names of printers Windows knows about (empty if none installed)."""
    return [p.printerName() for p in QPrinterInfo.availablePrinters()]


class PrinterMissingError(Exception):
    """No usable printer: the cashier must be told, never silent."""


def require_printer(conn, printer_name=None):
    """Resolve the printer to use or raise PrinterMissingError (Arabic)."""
    available = available_printers()
    name = printer_name
    if name is None:
        name = core.get_setting(conn, "printer_name", "")
    if name:
        if name not in available:
            raise PrinterMissingError(
                f"الطابعة «{name}» مش موجودة على الجهاز. "
                "اتأكد إنها متوصلة وشغالة، أو اختار طابعة تانية من "
                "الإعدادات، أو احفظ الفاتورة PDF.")
        return name
    default = default_printer_name()
    if not default or not available:
        raise PrinterMissingError(
            "الطابعة مش موجودة: مفيش طابعة متعرفة على الجهاز. "
            "وصّل الطابعة وعرّفها في ويندوز واختارها من الإعدادات، "
            "أو احفظ الفاتورة PDF دلوقتي.")
    return default


def default_printer_name():
    info = QPrinterInfo.defaultPrinter()
    return info.printerName() if not info.isNull() else ""


def receipt_paper(conn):
    """'80' thermal roll (default) or 'A4' full invoice page."""
    return "A4" if core.get_setting(conn, "receipt_paper", "80") == "A4" else "80"


def _make_printer(printer_name="", paper="80"):
    printer = QPrinter(QPrinter.HighResolution)
    if printer_name:
        printer.setPrinterName(printer_name)
    if paper == "A4":
        layout = QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait,
                             QMarginsF(15, 15, 15, 15),
                             QPageLayout.Millimeter)
    else:
        layout = QPageLayout(
            QPageSize(QSizeF(ROLL_WIDTH_MM, ROLL_HEIGHT_MM),
                      QPageSize.Millimeter),
            QPageLayout.Portrait, QMarginsF(3, 3, 3, 3),
            QPageLayout.Millimeter)
    printer.setPageLayout(layout)
    printer.setFullPage(False)
    return printer


def _fit_document(doc, printer):
    """Bind the document to the printer's real page width.

    Without this QTextDocument lays out at its default (wide) width and
    the 80mm roll clips names and shoves numbers off the paper -- the
    A4 page looked fine only because the default is close to A4.
    Height is left unbounded: we render one page ourselves (see _render),
    so there is no pagination and no page number under the invoice.
    """
    rect = printer.pageRect(QPrinter.Point)
    doc.setTextWidth(rect.width())
    doc.setDocumentMargin(0)
    doc.setPageSize(QSizeF(rect.width(), 100000))
    return doc


def _render(doc, printer):
    """Draw the whole document on ONE page, no footer/page number.

    QTextDocument printing paginates (and a stray page number / extra
    blank page showed under the invoice). Drawing directly keeps the
    receipt a single page; if content is taller than the page (long A4
    invoice) it scales down to fit instead of spilling to page 2.
    """
    rect = printer.pageRect(QPrinter.Point)
    doc.setTextWidth(rect.width())
    doc.setDocumentMargin(0)
    height = doc.size().height()
    painter = QPainter(printer)
    try:
        # Document units are points; painter units are device pixels.
        scale = printer.resolution() / 72.0
        painter.scale(scale, scale)
        if height > rect.height():
            fit = rect.height() / height
            painter.scale(fit, fit)
        doc.drawContents(painter, QRectF(0, 0, rect.width(), height))
    finally:
        painter.end()


def _shrink_roll_to_content(doc, printer):
    """80mm: set page height to the receipt height (no blank tail page)."""
    height_pt = doc.size().height()
    height_mm = height_pt * 25.4 / 72.0 + 6  # top+bottom margins
    height_mm = max(40.0, min(ROLL_HEIGHT_MM, height_mm))
    layout = QPageLayout(
        QPageSize(QSizeF(ROLL_WIDTH_MM, height_mm), QPageSize.Millimeter),
        QPageLayout.Portrait, QMarginsF(3, 3, 3, 3),
        QPageLayout.Millimeter)
    printer.setPageLayout(layout)
    return _fit_document(doc, printer)


def _document(data, paper="80", printer=None):
    doc = QTextDocument()
    doc.setHtml(core.receipt_html(data, paper))
    return _fit_document(doc, printer) if printer is not None else doc


def _html_document(html, printer=None):
    doc = QTextDocument()
    doc.setHtml(html)
    return _fit_document(doc, printer) if printer is not None else doc


def print_html(conn, html, audit_action="document_printed", details=""):
    """Print any 80mm HTML document (repayment receipt, statement)."""
    name = require_printer(conn)
    printer = _make_printer(name)
    _render(_html_document(html, printer), printer)
    core.audit(conn, "print", audit_action, details)
    return name or default_printer_name()


def preview_html(parent, conn, html, title):
    printer = _make_printer(core.get_setting(conn, "printer_name", ""))
    dialog = QPrintPreviewDialog(printer, parent)
    dialog.setWindowTitle(title)
    dialog.paintRequested.connect(lambda p: _render(_html_document(html, p), p))
    dialog.exec()


def save_html_pdf(conn, html, path, audit_action="document_pdf"):
    printer = _make_printer()
    printer.setOutputFormat(QPrinter.PdfFormat)
    printer.setOutputFileName(path)
    _render(_html_document(html, printer), printer)
    core.audit(conn, "print", audit_action, path)
    return path


def preview_receipt(parent, conn, sale_id):
    """Print preview dialog; user can print from inside it."""
    data = core.receipt_data(conn, sale_id)
    paper = receipt_paper(conn)
    printer = _make_printer(core.get_setting(conn, "printer_name", ""), paper)
    dialog = QPrintPreviewDialog(printer, parent)
    dialog.setWindowTitle(f"معاينة فاتورة {sale_id}")
    dialog.paintRequested.connect(lambda p: _render(_document(data, paper, p), p))
    dialog.exec()
    core.audit(conn, "print", "receipt_preview", f"#{sale_id}")


def print_receipt(conn, sale_id, printer_name=None):
    """Send the receipt straight to the chosen/default printer."""
    data = core.receipt_data(conn, sale_id)
    name = require_printer(conn, printer_name)
    paper = receipt_paper(conn)
    printer = _make_printer(name, paper)
    doc = _document(data, paper, printer)
    if paper == "80":
        doc = _shrink_roll_to_content(doc, printer)
    _render(doc, printer)
    core.audit(conn, "print", "receipt_printed",
               f"#{sale_id} -> {name or 'default'}")
    return name or default_printer_name()


def save_receipt_pdf(conn, sale_id, path):
    """Save the receipt as PDF in the chosen paper size (80mm or A4)."""
    data = core.receipt_data(conn, sale_id)
    paper = receipt_paper(conn)
    printer = _make_printer(paper=paper)
    printer.setOutputFormat(QPrinter.PdfFormat)
    printer.setOutputFileName(path)
    doc = _document(data, paper, printer)
    if paper == "80":
        doc = _shrink_roll_to_content(doc, printer)
    _render(doc, printer)
    core.audit(conn, "print", "receipt_pdf", f"#{sale_id} -> {path}")
    return path
