"""Receipt printing via PySide6 QtPrintSupport (already installed with the app).

80mm thermal roll: page width fixed at 80mm, height grows with content.
No new libraries, no network.
"""
from PySide6.QtCore import QMarginsF, QSizeF
from PySide6.QtGui import QPageLayout, QPageSize, QTextDocument
from PySide6.QtPrintSupport import QPrintPreviewDialog, QPrinter, QPrinterInfo

from . import core

ROLL_WIDTH_MM = core.RECEIPT_WIDTH_MM
# Long roll segment; thermal printers cut at content end / feed setting.
ROLL_HEIGHT_MM = 297


def available_printers():
    """Names of printers Windows knows about (empty if none installed)."""
    return [p.printerName() for p in QPrinterInfo.availablePrinters()]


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
    printer.setFullPage(True)
    return printer


def _fit_document(doc, printer):
    """Bind the document to the printer's real page width.

    Without this QTextDocument lays out at its default (wide) width and
    the 80mm roll clips names and shoves numbers off the paper -- the
    A4 page looked fine only because the default is close to A4.
    """
    rect = printer.pageRect(QPrinter.Point)
    doc.setPageSize(QSizeF(rect.width(), rect.height()))
    doc.setTextWidth(rect.width())
    doc.setDocumentMargin(0)
    return doc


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
    name = core.get_setting(conn, "printer_name", "")
    printer = _make_printer(name)
    _html_document(html, printer).print_(printer)
    core.audit(conn, "print", audit_action, details)
    return name or default_printer_name()


def preview_html(parent, conn, html, title):
    printer = _make_printer(core.get_setting(conn, "printer_name", ""))
    dialog = QPrintPreviewDialog(printer, parent)
    dialog.setWindowTitle(title)
    dialog.paintRequested.connect(lambda p: _html_document(html, p).print_(p))
    dialog.exec()


def save_html_pdf(conn, html, path, audit_action="document_pdf"):
    printer = _make_printer()
    printer.setOutputFormat(QPrinter.PdfFormat)
    printer.setOutputFileName(path)
    _html_document(html, printer).print_(printer)
    core.audit(conn, "print", audit_action, path)
    return path


def preview_receipt(parent, conn, sale_id):
    """Print preview dialog; user can print from inside it."""
    data = core.receipt_data(conn, sale_id)
    paper = receipt_paper(conn)
    printer = _make_printer(core.get_setting(conn, "printer_name", ""), paper)
    dialog = QPrintPreviewDialog(printer, parent)
    dialog.setWindowTitle(f"معاينة فاتورة {sale_id}")
    dialog.paintRequested.connect(lambda p: _document(data, paper, p).print_(p))
    dialog.exec()
    core.audit(conn, "print", "receipt_preview", f"#{sale_id}")


def print_receipt(conn, sale_id, printer_name=None):
    """Send the receipt straight to the chosen/default printer."""
    data = core.receipt_data(conn, sale_id)
    name = printer_name
    if name is None:
        name = core.get_setting(conn, "printer_name", "")
    paper = receipt_paper(conn)
    printer = _make_printer(name, paper)
    _document(data, paper, printer).print_(printer)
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
    _document(data, paper, printer).print_(printer)
    core.audit(conn, "print", "receipt_pdf", f"#{sale_id} -> {path}")
    return path
