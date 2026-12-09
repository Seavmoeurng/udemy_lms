import io
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas


def generate_certificate_pdf(
    *,
    student_name: str,
    course_title: str,
    verification_code: str,
    issued_at: datetime,
) -> bytes:
    """Renders a branded landscape A4 completion certificate PDF using ReportLab."""
    buffer = io.BytesIO()
    width, height = landscape(A4)
    pdf = canvas.Canvas(buffer, pagesize=landscape(A4))
    pdf.setTitle(f"Certificate - {course_title}")

    # Background and double border
    pdf.setFillColor(colors.HexColor("#F8FAFC"))
    pdf.rect(0, 0, width, height, fill=1, stroke=0)

    pdf.setStrokeColor(colors.HexColor("#1E293B"))
    pdf.setLineWidth(4)
    pdf.rect(28, 28, width - 56, height - 56, fill=0, stroke=1)

    pdf.setStrokeColor(colors.HexColor("#6D28D9"))
    pdf.setLineWidth(1.5)
    pdf.rect(38, 38, width - 76, height - 76, fill=0, stroke=1)

    # Top accent bar
    pdf.setFillColor(colors.HexColor("#6D28D9"))
    pdf.rect(38, height - 92, width - 76, 54, fill=1, stroke=0)

    pdf.setFillColor(colors.white)
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawCentredString(width / 2, height - 72, "UDEMY-CLASS LMS PLATFORM")

    # Certificate heading
    pdf.setFillColor(colors.HexColor("#0F172A"))
    pdf.setFont("Helvetica-Bold", 32)
    pdf.drawCentredString(width / 2, height - 155, "CERTIFICATE OF COMPLETION")

    pdf.setFillColor(colors.HexColor("#475569"))
    pdf.setFont("Helvetica", 14)
    pdf.drawCentredString(width / 2, height - 205, "This certifies that")

    # Student name
    pdf.setFillColor(colors.HexColor("#4C1D95"))
    pdf.setFont("Helvetica-Bold", 28)
    pdf.drawCentredString(width / 2, height - 248, student_name)

    pdf.setStrokeColor(colors.HexColor("#CBD5E1"))
    pdf.setLineWidth(1)
    pdf.line(width * 0.25, height - 262, width * 0.75, height - 262)

    pdf.setFillColor(colors.HexColor("#475569"))
    pdf.setFont("Helvetica", 14)
    pdf.drawCentredString(width / 2, height - 298, "has successfully completed all requirements for the course")

    # Course title
    pdf.setFillColor(colors.HexColor("#0F172A"))
    pdf.setFont("Helvetica-Bold", 20)
    pdf.drawCentredString(width / 2, height - 338, course_title[:80])

    # Footer metadata
    issued_str = issued_at.strftime("%B %d, %Y")
    pdf.setFillColor(colors.HexColor("#334155"))
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(72, 92, f"Issued: {issued_str}")
    pdf.drawRightString(width - 72, 92, f"Verification Code: {verification_code}")

    pdf.setFillColor(colors.HexColor("#64748B"))
    pdf.setFont("Helvetica", 9)
    pdf.drawCentredString(
        width / 2,
        64,
        f"Verify authenticity at /api/v1/certificates/{verification_code}",
    )

    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
