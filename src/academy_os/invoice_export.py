import base64
import html
from pathlib import Path

from PySide6.QtCore import QMarginsF, QRectF, QSizeF
from PySide6.QtGui import QPageSize, QPainter, QPdfWriter, QTextDocument

from academy_os.operations_ui import money


def export_invoice(academy, theme, invoice, tr, path):
    def escape(value):
        return html.escape(str(value))

    logo = branding_logo(theme)
    rows = "".join(
        f"<tr><td>{escape(tr(key))}</td><td align='right'>"
        f"{escape(money(invoice[field], invoice['currency'], tr))}</td></tr>"
        for key, field in (("amount", "amount"), ("payment", "paid"), ("remaining", "remaining"))
    )
    body = f"""<html><body style="font-family:Arial;color:#172238;font-size:11pt;">
        {logo}<h1 style="color:{theme.primary};">{escape(academy.name)}</h1>
        <p>{escape(academy.tagline)}<br>{escape(academy.address)}<br>
        {escape(academy.phone)} · {escape(academy.email)}</p><hr>
        <h2>{escape(tr("invoices"))} · INV-{invoice["id"]:05}</h2>
        <p>{escape(tr("student_id"))}: {escape(invoice["student"])}<br>
        {escape(tr("plan"))}: {escape(invoice["plan"])}<br>
        {escape(tr("due"))}: {escape(invoice["due"])}</p>
        <table width="100%" cellpadding="12" border="1" cellspacing="0">{rows}</table>
        <p>{escape(tr("status"))}: {escape(tr(invoice["state"]))}</p>
        <p>{escape(academy.website)}</p></body></html>"""
    write_pdf(body, academy.name + f" · INV-{invoice['id']:05}", path)


def write_pdf(body, title, path):
    document = QTextDocument()
    document.setHtml(body)
    writer = QPdfWriter(str(path))
    writer.setResolution(96)
    writer.setPageSize(QPageSize(QPageSize.A4))
    writer.setPageMargins(QMarginsF(18, 18, 18, 18))
    writer.setTitle(title)
    document.setPageSize(QSizeF(writer.width(), writer.height()))
    painter = QPainter(writer)
    for page in range(document.pageCount()):
        if page:
            writer.newPage()
        painter.save()
        painter.setClipRect(QRectF(0, 0, writer.width(), writer.height()))
        painter.translate(0, -page * writer.height())
        document.drawContents(
            painter, QRectF(0, page * writer.height(), writer.width(), writer.height())
        )
        painter.restore()
    painter.end()
    del writer
    if not Path(path).is_file() or not Path(path).read_bytes().startswith(b"%PDF"):
        raise OSError("PDF was not created")


def branding_logo(theme):
    logo = ""
    if theme.logo and Path(theme.logo).is_file():
        data = base64.b64encode(Path(theme.logo).read_bytes()).decode()
        suffix = Path(theme.logo).suffix.lower()
        mime = "image/jpeg" if suffix in (".jpg", ".jpeg") else "image/png"
        logo = f'<img width="72" src="data:{mime};base64,{data}">'
    return logo
