"""Reports & export routes."""
import io
from datetime import datetime, timezone, timedelta
from flask import Blueprint, render_template, request, send_file
from app.auth import login_required
from app.db import query

reports_bp = Blueprint("reports", __name__, url_prefix="/reports")


def _get_transactions(args):
    conditions, params = ["1=1"], []
    dfrom = args.get("date_from", (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%d"))
    dto   = args.get("date_to",   datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    conditions.append("created_at>=?"); params.append(dfrom)
    conditions.append("created_at<=?"); params.append(dto + " 23:59:59")
    if v := args.get("tx_type"):  conditions.append("tx_type=?");  params.append(v)
    if v := args.get("status"):   conditions.append("status=?");   params.append(v)
    return query(f"SELECT * FROM transactions WHERE {' AND '.join(conditions)} ORDER BY created_at DESC",
                 params)


@reports_bp.route("/")
@login_required
def index():
    now = datetime.now(timezone.utc)
    default_from = (now - timedelta(days=30)).strftime("%Y-%m-%d")
    default_to   = now.strftime("%Y-%m-%d")
    txs = _get_transactions(request.args)

    total_volume = sum(t["amount"] for t in txs)
    by_type   = {}
    by_status = {}
    for t in txs:
        by_type[t["tx_type"]]    = by_type.get(t["tx_type"], 0) + float(t["amount"])
        by_status[t["status"]] = by_status.get(t["status"], 0) + 1

    return render_template("reports/index.html",
                           transactions=txs,
                           total_count=len(txs),
                           total_volume=total_volume,
                           by_type=by_type,
                           by_status=by_status,
                           args=request.args,
                           default_from=default_from,
                           default_to=default_to)


@reports_bp.route("/export/excel")
@login_required
def export_excel():
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment

    txs = _get_transactions(request.args)
    wb  = openpyxl.Workbook()
    ws  = wb.active
    ws.title = "Transactions"

    hfont = Font(bold=True, color="FFFFFF")
    hfill = PatternFill("solid", fgColor="1E3A5F")
    headers = ["Reference","Date","Type","Status","Sender","Sender Account",
               "Receiver","Receiver Account","Amount","Currency","Fee"]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = hfont; cell.fill = hfill
        cell.alignment = Alignment(horizontal="center")

    for t in txs:
        ws.append([t["reference"], t["created_at"][:16], t["tx_type"], t["status"],
                   t["sender_name"], t["sender_account"],
                   t["receiver_name"], t["receiver_account"],
                   float(t["amount"]), t["currency"], float(t["fee"] or 0)])

    for col in ws.columns:
        max_l = max(len(str(c.value or "")) for c in col)
        ws.column_dimensions[col[0].column_letter].width = min(max_l + 4, 40)

    buf = io.BytesIO()
    wb.save(buf); buf.seek(0)
    fname = f"cedacri_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M')}.xlsx"
    return send_file(buf,
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                     as_attachment=True, download_name=fname)


@reports_bp.route("/export/pdf")
@login_required
def export_pdf():
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.units import cm

    txs = _get_transactions(request.args)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4),
                            leftMargin=1*cm, rightMargin=1*cm,
                            topMargin=1.5*cm, bottomMargin=1.5*cm)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph("Cedacri International – Transaction Report", styles["h1"]),
        Paragraph(f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} · "
                  f"Records: {len(txs)}", styles["Normal"]),
        Spacer(1, 0.5*cm),
    ]

    data = [["Reference","Date","Type","Status","Sender","Receiver","Amount","CCY"]]
    for t in txs[:500]:
        data.append([t["reference"], t["created_at"][:10], t["tx_type"], t["status"],
                     str(t["sender_name"])[:22], str(t["receiver_name"])[:22],
                     f"{float(t['amount']):,.2f}", t["currency"]])

    tbl = Table(data,
                colWidths=[4*cm, 2.5*cm, 1.8*cm, 2.2*cm, 4.2*cm, 4.2*cm, 3*cm, 1.5*cm],
                repeatRows=1)
    tbl.setStyle(TableStyle([
        ("BACKGROUND",   (0,0),(-1,0),   colors.HexColor("#1E3A5F")),
        ("TEXTCOLOR",    (0,0),(-1,0),   colors.white),
        ("FONTNAME",     (0,0),(-1,0),   "Helvetica-Bold"),
        ("FONTSIZE",     (0,0),(-1,-1),  7),
        ("ROWBACKGROUNDS",(0,1),(-1,-1), [colors.white, colors.HexColor("#F0F4F8")]),
        ("GRID",         (0,0),(-1,-1),  0.25, colors.HexColor("#CBD5E0")),
        ("ALIGN",        (6,1),(6,-1),   "RIGHT"),
        ("TOPPADDING",   (0,0),(-1,-1),  3),
        ("BOTTOMPADDING",(0,0),(-1,-1),  3),
    ]))
    elements.append(tbl)
    doc.build(elements)
    buf.seek(0)
    fname = f"cedacri_report_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M')}.pdf"
    return send_file(buf, mimetype="application/pdf", as_attachment=True, download_name=fname)
