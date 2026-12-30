import io
import qrcode
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas


def build_certificate_pdf(cert_id, data, verify_url) -> bytes:
    """Create the FINAL certificate PDF, QR code included. Hash it only after this returns."""
    qr_img = qrcode.make(verify_url)
    qr_buf = io.BytesIO()
    qr_img.save(qr_buf, format='PNG')
    qr_buf.seek(0)

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4, invariant=1)   # invariant=1 removes timestamps from the PDF
    w, h = A4
    c.setFont('Helvetica-Bold', 26)
    c.drawCentredString(w / 2, h - 120, 'Certificate of Achievement')
    c.setFont('Helvetica', 14)
    c.drawCentredString(w / 2, h - 170, 'This is to certify that')
    c.setFont('Helvetica-Bold', 22)
    c.drawCentredString(w / 2, h - 210, data['student_name'])
    c.setFont('Helvetica', 14)
    c.drawCentredString(w / 2, h - 250, f"Student number: {data['student_ref']}")
    c.drawCentredString(w / 2, h - 290, 'has been awarded')
    c.setFont('Helvetica-Bold', 18)
    c.drawCentredString(w / 2, h - 325, data['award_title'])
    if data.get('classification'):
        c.setFont('Helvetica', 14)
        c.drawCentredString(w / 2, h - 355, data['classification'])
    c.setFont('Helvetica', 12)
    c.drawCentredString(w / 2, h - 395, f"Awarded on {data['award_date']}")
    c.drawImage(ImageReader(qr_buf), w / 2 - 60, 120, width=120, height=120)
    c.setFont('Helvetica', 8)
    c.drawCentredString(w / 2, 105, f'Scan to verify. Certificate ID: {cert_id}')
    c.drawCentredString(w / 2, 40, 'SYNTHETIC DEMONSTRATION CERTIFICATE - NOT A REAL QUALIFICATION')
    c.showPage()
    c.save()
    return buf.getvalue()
