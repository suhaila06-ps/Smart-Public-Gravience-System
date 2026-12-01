import io
import csv
from datetime import datetime, timezone
import pandas as pd
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors

def generate_csv_report(grievances: list) -> str:
    """Generates standard CSV content string from grievance list."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Grievance ID", "Title", "Category", "Department", "Priority", 
        "Status", "District", "Locality", "Submitted Date", "ML Confidence"
    ])
    for g in grievances:
        writer.writerow([
            g.tracking_id,
            g.title,
            g.final_category,
            g.department.name if g.department else "Unassigned",
            g.priority,
            g.status,
            g.district,
            g.locality,
            g.created_at.strftime("%Y-%m-%d %H:%M") if g.created_at else "",
            f"{round(g.ml_confidence * 100, 1)}%" if g.ml_confidence else "N/A"
        ])
    return output.getvalue()

def generate_excel_report(grievances: list) -> bytes:
    """Generates Excel workbook bytes using pandas & openpyxl."""
    data = []
    for g in grievances:
        data.append({
            "Grievance ID": g.tracking_id,
            "Title": g.title,
            "Category": g.final_category,
            "Department": g.department.name if g.department else "Unassigned",
            "Priority": g.priority,
            "Status": g.status,
            "District": g.district,
            "City": g.city,
            "Locality": g.locality,
            "Submitted Date": g.created_at.strftime("%Y-%m-%d %H:%M") if g.created_at else "",
            "Resolved Date": g.resolved_at.strftime("%Y-%m-%d %H:%M") if g.resolved_at else "",
            "ML Confidence": f"{round(g.ml_confidence * 100, 1)}%" if g.ml_confidence else "N/A"
        })
    df = pd.DataFrame(data)
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name="Grievances")
    return output.getvalue()

def generate_pdf_report(title: str, grievances: list, filters_text: str = "All") -> bytes:
    """Generates a styled government executive report PDF."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
    elements = []
    styles = getSampleStyleSheet()

    # Header
    title_style = ParagraphStyle(
        'GovTitle',
        parent=styles['Heading1'],
        fontSize=18,
        leading=22,
        textColor=colors.HexColor("#0f172a"),
        alignment=1 # Center
    )
    elements.append(Paragraph("SMART PUBLIC GRIEVANCE MANAGEMENT SYSTEM", title_style))
    elements.append(Spacer(1, 4))
    
    sub_style = ParagraphStyle(
        'GovSub',
        parent=styles['Normal'],
        fontSize=11,
        textColor=colors.HexColor("#475569"),
        alignment=1
    )
    elements.append(Paragraph(f"Official Executive Report: {title}", sub_style))
    elements.append(Spacer(1, 6))

    meta_text = f"<b>Generated:</b> {datetime.now(timezone.utc).strftime('%d %b %Y, %H:%M UTC')} | <b>Filter Scope:</b> {filters_text} | <b>Total Records:</b> {len(grievances)}"
    elements.append(Paragraph(meta_text, styles['Normal']))
    elements.append(Spacer(1, 14))

    # Table Header & Data
    data = [["ID", "Title", "Category", "Dept", "Priority", "Status", "Date"]]
    for g in grievances[:100]: # Top 100 in PDF for crisp layout
        data.append([
            g.tracking_id,
            Paragraph(g.title[:35] + ("..." if len(g.title) > 35 else ""), styles['Normal']),
            Paragraph(g.final_category, styles['Normal']),
            Paragraph(g.department.code if g.department else "-", styles['Normal']),
            g.priority,
            g.status,
            g.created_at.strftime("%d/%m/%y") if g.created_at else ""
        ])

    t = Table(data, colWidths=[80, 150, 110, 60, 50, 50, 45])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#1e293b")),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 9),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 6),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ('FONTSIZE', (0, 1), (-1, -1), 8),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")])
    ]))

    elements.append(t)
    doc.build(elements)
    return buffer.getvalue()
