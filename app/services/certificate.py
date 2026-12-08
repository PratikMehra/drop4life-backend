from io import BytesIO
from datetime import date
from reportlab.lib.pagesizes import landscape, A4
from reportlab.lib import colors
from reportlab.pdfgen import canvas

def generate_donor_certificate_pdf(user: dict) -> bytes:
    buffer = BytesIO()
    width, height = landscape(A4)
    c = canvas.Canvas(buffer, pagesize=landscape(A4))

    # Border
    c.setStrokeColor(colors.HexColor("#DC2626"))
    c.setLineWidth(6)
    c.rect(30, 30, width - 60, height - 60)

    c.setStrokeColor(colors.HexColor("#FCA5A5"))
    c.setLineWidth(2)
    c.rect(42, 42, width - 84, height - 84)

    # Header
    c.setFillColor(colors.HexColor("#DC2626"))
    c.setFont("Helvetica-Bold", 32)
    c.drawCentredString(width / 2, height - 115, "DROP4LIFE")

    c.setFillColor(colors.HexColor("#374151"))
    c.setFont("Helvetica-Bold", 16)
    c.drawCentredString(width / 2, height - 148, "CERTIFICATE OF LIFE-SAVING BLOOD DONATION")

    # Body
    c.setFont("Helvetica", 14)
    c.setFillColor(colors.HexColor("#4B5563"))
    c.drawCentredString(width / 2, height - 210, "This certificate is proudly presented to")

    c.setFillColor(colors.HexColor("#111827"))
    c.setFont("Helvetica-Bold", 30)
    c.drawCentredString(width / 2, height - 255, user.get("full_name", "Drop4Life Hero"))

    org = user.get("college_or_station") or "Bhopal Volunteer Network"
    bg = user.get("blood_group") or "N/A"
    donations = user.get("total_donations", 0)
    points = user.get("points", 0)

    c.setFont("Helvetica", 13)
    c.setFillColor(colors.HexColor("#374151"))
    c.drawCentredString(
        width / 2,
        height - 295,
        f"Blood Group: {bg}   |   Organization: {org}   |   Total Donations: {donations}   |   Hero Points: {points}",
    )

    c.setFont("Helvetica-Oblique", 13)
    c.drawCentredString(
        width / 2,
        height - 345,
        "In grateful recognition of your selfless emergency response and commitment to saving lives.",
    )

    # Footer
    c.setFont("Helvetica-Bold", 11)
    c.setFillColor(colors.HexColor("#6B7280"))
    c.drawString(80, 85, f"Issued On: {date.today().strftime('%d %B %Y')}")
    c.drawRightString(width - 80, 85, "Verified by Drop4Life AI Dispatch Network")

    c.showPage()
    c.save()
    buffer.seek(0)
    return buffer.read()