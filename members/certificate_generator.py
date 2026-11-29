from io import BytesIO
import os
import qrcode
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.utils import ImageReader
from django.utils import timezone
from django.conf import settings
from django.core.files import File
from django.core.files.base import ContentFile

def generate_member_certificate(member):
    """
    Generate a complete membership certificate matching the original NAPPMED design.
    """
    
    # ========================================
    # PAGE SETUP - PORTRAIT A4
    # ========================================
    buffer = BytesIO()
    width, height = A4  # 595 x 842 points
    c = canvas.Canvas(buffer, pagesize=A4)
    
    CX = width / 2
    
    # ========================================
    # COLOR PALETTE
    # ========================================
    GREEN = colors.HexColor("#006B3F")
    GOLD = colors.HexColor("#C8A951")
    DARK_BLUE = colors.HexColor("#1A2A4A")
    RED = colors.HexColor("#CC0000")
    BLACK = colors.black
    
    # ========================================
    # WATERMARK (Background)
    # ========================================
    c.saveState()
    c.setFillColorRGB(0.85, 0.85, 0.85, alpha=0.08)
    c.setFont("Helvetica-Bold", 100)
    c.rotate(25)
    c.drawCentredString(350, 50, "NAPPMED")
    c.restoreState()
    
    c.saveState()
    c.setFillColorRGB(0.85, 0.85, 0.85, alpha=0.06)
    c.setFont("Helvetica-Bold", 80)
    c.rotate(-15)
    c.drawCentredString(150, 400, "MEMBERSHIP")
    c.restoreState()
    
    # ========================================
    # SECURITY BORDERS
    # ========================================
    margin = 30
    
    c.setStrokeColor(GREEN)
    c.setLineWidth(6)
    c.rect(margin, margin, width - (margin * 2), height - (margin * 2))
    
    c.setStrokeColor(GOLD)
    c.setLineWidth(1.5)
    c.rect(margin + 12, margin + 12, width - (margin * 2) - 24, height - (margin * 2) - 24)
    
    # ========================================
    # HEADER SECTION
    # ========================================
    start_y = height - 120
    
    logo_path = os.path.join(settings.BASE_DIR, "static", "logo", "nappmed_logo.png")
    if os.path.exists(logo_path):
        try:
            c.drawImage(logo_path, 60, height - 130, width=80, height=80, mask='auto')
        except:
            pass
    
    # ========================================
    # FIXED: CERTIFICATE NUMBER (BROUGHT INSIDE THE GOLDEN BORDER)
    # ========================================
    c.setFillColor(BLACK)
    c.setFont("Helvetica", 10)
    # Changed from height - 25 to height - 44 to place it securely inside the top margin
    c.drawRightString(width - 60, height - 70, f"Certificate No: {member.registration_number}")
    
    coat_path = os.path.join(settings.BASE_DIR, "static", "coat", "coat_of_arm.png")
    if os.path.exists(coat_path):
        try:
            c.drawImage(coat_path, CX - 30, start_y - 10, width=60, height=60, mask='auto')
        except:
            pass
    
    c.setFillColor(BLACK)
    c.setFont("Helvetica-Bold", 14)
    c.drawCentredString(CX, start_y - 65, "Federal Republic of Nigeria")
    
    c.setFillColor(GREEN)
    c.setFont("Helvetica-Bold", 16)
    c.drawCentredString(CX, start_y - 95, "NIGERIAN ASSOCIATION OF PATENT")
    # ========================================
    # FIXED: TYPO (PROPRIETARY)
    # ========================================
    c.drawCentredString(CX, start_y - 120, "AND PROPRIETARY MEDICINE DEALERS")
    
    c.setStrokeColor(GOLD)
    c.setLineWidth(2)
    c.line(CX - 200, start_y - 135, CX + 200, start_y - 135)
    
    # ========================================
    # "Certificate of MEMBERSHIP" Title
    # ========================================
    title_y = start_y - 180
    
    c.setFillColor(RED)
    c.setFont("Times-BoldItalic", 40)
    c.drawCentredString(CX, title_y, "Certificate")
    
    c.setFillColor(BLACK)
    c.setFont("Times-Italic", 14)
    c.drawCentredString(CX, title_y - 30, "of")
    
    c.setFillColor(DARK_BLUE)
    c.setFont("Times-Bold", 28)
    c.drawCentredString(CX, title_y - 60, "MEMBERSHIP")
    
    c.setStrokeColor(GOLD)
    c.setLineWidth(2)
    c.line(CX - 120, title_y - 75, CX + 120, title_y - 75)


    # ========================================
    # PASSPORT PHOTOGRAPH SECTION (Cloudinary Safe)
    # ========================================
    # ========================================
    # PASSPORT PHOTOGRAPH SECTION
    # ========================================
    if member.passport_photo:
        try:
            # LOCAL MODE -> use filesystem path
            if settings.DEBUG:
                passport_source = member.passport_photo.path

            # PRODUCTION (Cloudinary) -> use URL
            else:
                passport_source = member.passport_photo.url

            print("=" * 60)
            print("PASSPORT DEBUG")
            print("Source:", passport_source)
            print("=" * 60)

            photo_width = 70
            photo_height = 85

            photo_top_y = start_y - 160
            photo_bottom_y = photo_top_y - photo_height
            photo_right_x = width - 80
            photo_left_x = photo_right_x - photo_width

            # Golden Frame
            c.setStrokeColor(GOLD)
            c.setLineWidth(2)
            c.rect(
                photo_left_x - 3,
                photo_bottom_y - 3,
                photo_width + 6,
                photo_height + 6
            )

            # Draw Image
            c.drawImage(
                passport_source,
                photo_left_x,
                photo_bottom_y,
                width=photo_width,
                height=photo_height,
                mask='auto'
            )

        except Exception as e:
            print("PASSPORT ERROR:", str(e))
    
    # ========================================
    # MEMBER NAME SECTION
    # ========================================
    member_y = title_y - 120
    
    c.setFillColor(BLACK)
    c.setFont("Times-Italic", 16)
    c.drawCentredString(CX, member_y, "This is to certify that")
    
    c.setFillColor(GREEN)
    c.setFont("Times-BoldItalic", 36)
    full_name = member.full_name.title() if member.full_name else "MEMBER NAME"
    c.drawCentredString(CX, member_y - 45, full_name)
    
    c.setStrokeColor(GOLD)
    c.setLineWidth(1.5)
    name_width = len(full_name) * 10
    underline_width = min(name_width + 60, 400)
    c.line(CX - underline_width/2, member_y - 58, CX + underline_width/2, member_y - 58)
    
    # ========================================
    # ASSOCIATION DETAILS
    # ========================================
    c.setFillColor(BLACK)
    c.setFont("Times-Italic", 16)
    c.drawCentredString(CX, member_y - 85, "is a registered member of")
    
    c.setFillColor(GREEN)
    c.setFont("Helvetica-Bold", 16)
    c.drawCentredString(CX, member_y - 115, "NIGERIAN ASSOCIATION OF PATENT AND")
    c.drawCentredString(CX, member_y - 137, "PROPRIETARY MEDICINE DEALERS")
    
    c.setFillColor(BLACK)
    c.setFont("Helvetica-Bold", 18)
    c.drawCentredString(CX, member_y - 163, "(NAPPMED)")
    
    # ========================================
    # REGISTRATION NUMBER
    # ========================================
    reg_y = member_y - 195
    c.setFillColor(BLACK)
    c.setFont("Helvetica-Bold", 14)
    reg_text = f"Reg. No.: {member.registration_number}" if member.registration_number else "Reg. No.: N/A"
    c.drawCentredString(CX, reg_y, reg_text)

    # ========================================
    # BUSINESS NAME AND ADDRESS
    # ========================================
    business_y = reg_y - 35
    
    # Fetch data directly from the database
    business_name = member.business_name.strip() if member.business_name else ""
    business_address = member.business_address.strip() if member.business_address else ""
    print(
         f"CERTIFICATE BUSINESS NAME: {business_name}"
    )

    print(
        f"CERTIFICATE BUSINESS ADDRESS: {business_address}"
    )
    # Print Business Name
    c.setFillColor(BLACK)
    c.setFont("Helvetica-Bold", 13)
    if business_name:
        print(f"SUCCESS: Printing Business Name -> {business_name}") # Check Railway Logs
        c.drawCentredString(CX, business_y, business_name.upper())
    else:
        c.drawCentredString(CX, business_y, "NO BUSINESS REGISTERED")
    
    # Print Business Address
    c.setFillColor(BLACK)
    c.setFont("Helvetica", 11)
    if business_address:
        print(f"SUCCESS: Printing Business Address -> {business_address}") # Check Railway Logs
        
        address_lines = []
        if len(business_address) <= 50:
            address_lines = [business_address]
        else:
            words = business_address.split()
            current_line = ""
            for word in words:
                if len(current_line + " " + word) <= 50:
                    current_line += " " + word if current_line else word
                else:
                    address_lines.append(current_line)
                    current_line = word
            if current_line:
                address_lines.append(current_line)
        
        addr_y = business_y - 20
        for line in address_lines[:3]:
            c.drawCentredString(CX, addr_y, line)
            addr_y -= 18
        date_y = addr_y - 15
    else:
        c.drawCentredString(CX, business_y - 20, "Address not provided")
        # FIX: We must account for the height of the address text when calculating date_y!
        date_y = business_y - 20 - 18 - 15  # 20px for address line, 18px for line height, 15px padding
        
    # ========================================
    # DATE POSITIONING
    # ========================================
    issued_date = (
        member.approved_at.strftime("%d %B, %Y")
        if member.approved_at
        else timezone.now().strftime("%d %B, %Y")
    )
    
    c.setFillColor(BLACK)
    c.setFont("Times-Italic", 13)
    c.drawCentredString(CX, date_y, f"Dated this......{issued_date}")
    
    # ========================================
    # OFFICIAL SEAL
    # ========================================
    seal_y = date_y - 55
    
    c.setStrokeColor(GOLD)
    c.setLineWidth(3)
    c.circle(CX, seal_y, 45)
    
    c.setStrokeColor(GREEN)
    c.setLineWidth(1.5)
    c.circle(CX, seal_y, 38)
    c.circle(CX, seal_y, 30)
    
    c.setFillColor(GOLD)
    c.setFont("Helvetica-Bold", 10)
    c.drawCentredString(CX, seal_y + 5, "NAPPMED")
    c.setFont("Helvetica", 8)
    c.drawCentredString(CX, seal_y - 8, "OFFICIAL SEAL")
    c.drawCentredString(CX, seal_y - 20, "NIGERIA")
    
    c.setFillColor(GOLD)
    c.setFont("Helvetica", 14)
    c.drawCentredString(CX, seal_y - 3, "★")
    
    # ========================================
    # SIGNATURES SECTION
    # ========================================
    sig_y = seal_y - 90 - 22 - 20
    
    if sig_y < 120:
        sig_y = 120
    
    left_sig_x = 160
    right_sig_x = width - 160
    
    # CHAIRMAN
    chairman_path = os.path.join(settings.BASE_DIR, "static", "signatures", "chairman_signature.png")
    if os.path.exists(chairman_path):
        try:
            c.drawImage(chairman_path, left_sig_x - 45, sig_y + 10, width=90, height=45, mask='auto')
        except:
            pass
    
    c.setStrokeColor(BLACK)
    c.setLineWidth(1.5)
    c.line(left_sig_x - 55, sig_y - 5, left_sig_x + 55, sig_y - 5)
    
    c.setFillColor(BLACK)
    c.setFont("Helvetica-Bold", 10)
    c.drawCentredString(left_sig_x, sig_y - 21, "PRINCE JOEL ODOH")
    c.setFont("Helvetica", 9)
    c.drawCentredString(left_sig_x, sig_y - 35, "National President")
    
    # SECRETARY
    secretary_path = os.path.join(settings.BASE_DIR, "static", "signatures", "secretary_signature.png")
    if os.path.exists(secretary_path):
        try:
            c.drawImage(secretary_path, right_sig_x - 45, sig_y + 10, width=90, height=45, mask='auto')
        except:
            pass
    
    c.setStrokeColor(BLACK)
    c.setLineWidth(1.5)
    c.line(right_sig_x - 55, sig_y - 5, right_sig_x + 55, sig_y - 5)
    
    c.setFillColor(BLACK)
    c.setFont("Helvetica-Bold", 10)
    c.drawCentredString(right_sig_x, sig_y - 21, "HON. TUNDE OKE")
    c.setFont("Helvetica", 9)
    c.drawCentredString(right_sig_x, sig_y - 35, "National Secretary")
    
    # ========================================
    # QR CODE
    # ========================================
    qr_size = 60
    qr_x = width - 100
    qr_y = 100
    
    c.setStrokeColor(GOLD)
    c.setLineWidth(1.5)
    c.roundRect(qr_x - 5, qr_y - 5, qr_size + 10, qr_size + 10, 5)
    
    try:
        verification_url = (
        f"https://nappmed.org/verify/{member.verification_code}"
    )


        qr = qrcode.make(verification_url)
        qr_buffer = BytesIO()
        qr.save(qr_buffer, format="PNG")
        qr_buffer.seek(0)
        
        c.drawImage(ImageReader(qr_buffer), qr_x, qr_y, width=qr_size, height=qr_size)
        
        c.setFillColor(BLACK)
        c.setFont("Helvetica", 7)
        c.drawCentredString(qr_x + qr_size/2, qr_y - 12, "Scan to Verify")
    except:
        pass
    
    # ========================================
    # FOOTER
    # ========================================
    footer_y = 30
    
    c.setFillColor(GREEN)
    c.setFont("Helvetica-Bold", 8)
    c.drawCentredString(CX, footer_y + 15, "NAPPMED - Nigerian Association of Patent and Proprietary Medicine Dealers")
    
    c.setFillColor(colors.grey)
    c.setFont("Helvetica-Oblique", 7)
    c.drawCentredString(CX, footer_y + 5, "This certificate is permanently valid and digitally verifiable via the official NAPPMED portal.")
    
    c.setStrokeColor(GOLD)
    c.setLineWidth(1)
    c.line(CX - 150, footer_y + 22, CX + 150, footer_y + 22)
    
    # ========================================
    from django.core.files.base import ContentFile

    # ========================================
    # SAVE CERTIFICATE
    # ========================================
    c.save()

    buffer.seek(0)

    pdf_content = buffer.getvalue()

    member.certificate_file.save(
        f"{member.registration_number}.pdf",
        ContentFile(pdf_content),
        save=False
    )

    member.certificate_generated = True
    member.save()

    print("CERTIFICATE URL:", member.certificate_file.url)

    return member.certificate_file.url