"""Branded learning and bookkeeping report; all text is escaped before rendering."""

import html

from academy_os.invoice_export import branding_logo, write_pdf
from academy_os.operations_ui import money


def export_report(academy, theme, data, tr, path):
    def esc(value):
        return html.escape(str(value))

    financial = "".join(
        "<tr><td>"
        + esc(row["currency"])
        + "</td>"
        + "".join(
            "<td>" + esc(money(row[k], row["currency"], tr)) + "</td>"
            for k in ("charged", "received", "outstanding", "credit")
        )
        + "</tr>"
        for row in data["financial"]
    )
    headings = "".join(
        "<th>" + esc(tr(k)) + "</th>"
        for k in ("currency", "charged", "received", "outstanding", "credit")
    )
    review = "".join(
        "<tr><td>"
        + esc(tr(r["rule"]))
        + "</td><td>"
        + esc(r["record"])
        + "</td><td>"
        + esc(r["detail"])
        + "</td><td>"
        + esc(money(r["amount"], r["currency"], tr))
        + "</td></tr>"
        for r in data["findings"]
    )
    body = f"""<html><body style="font-family:Arial;color:#172238;font-size:10pt;">
    {branding_logo(theme)}<h1 style="color:{theme.primary};">{esc(academy.name)}</h1><p>{
        esc(academy.tagline)
    }</p>
    <h2>{esc(tr("observatory"))}</h2><p>{esc(data["starts"])} — {esc(data["ends"])}</p>
    <table width="100%" cellpadding="8" border="1"
        cellspacing="0"><tr>{headings}</tr>{financial}</table>
    <h2>{esc(tr("learning_pulse"))}</h2><p>{esc(tr("period_lessons"))}: {data["lesson_count"]} ·
    {esc(tr("attendance_rate"))}: {
        str(data["attendance_rate"]) + "%" if data["attendance_rate"] is not None else "—"
    }<br>
    {esc(tr("minutes"))}: {data["practice_minutes"]} · {esc(tr("students"))}:
        {data["practice_students"]}</p>
    <h2>{esc(tr("review"))}</h2><table width="100%" cellpadding="6" border="1"
        cellspacing="0">{review}</table>
    <p>{esc(tr("audit_help"))}</p></body></html>"""
    write_pdf(body, academy.name + " · " + tr("observatory"), path)
