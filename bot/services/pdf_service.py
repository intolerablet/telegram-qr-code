from __future__ import annotations

from io import BytesIO

import qrcode
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from bot.db.models import DeviceDetails
from bot.services.fonts import find_cyrillic_font_path
from bot.services.qr_service import build_device_deep_link


_FONT_REGULAR_NAME = "InvCyrillicRegular"
_FONT_BOLD_NAME = "InvCyrillicBold"
_FONTS_REGISTERED = False


def _ensure_pdf_fonts() -> tuple[str, str]:
    global _FONTS_REGISTERED
    if not _FONTS_REGISTERED:
        reg_path = find_cyrillic_font_path(bold=False)
        bold_path = find_cyrillic_font_path(bold=True)
        if reg_path is not None:
            pdfmetrics.registerFont(TTFont(_FONT_REGULAR_NAME, str(reg_path)))
        if bold_path is not None:
            pdfmetrics.registerFont(TTFont(_FONT_BOLD_NAME, str(bold_path)))
        _FONTS_REGISTERED = True

    registered = set(pdfmetrics.getRegisteredFontNames())
    reg = _FONT_REGULAR_NAME if _FONT_REGULAR_NAME in registered else "Helvetica"
    bold = _FONT_BOLD_NAME if _FONT_BOLD_NAME in registered else reg
    return reg, bold


def _make_raw_qr_bytes(url: str) -> bytes:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=6,
        border=2,
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _fit_text(c: canvas.Canvas, text: str, font_name: str, font_size: float, max_width: float) -> str:
    cleaned = " ".join(text.split())
    if c.stringWidth(cleaned, font_name, font_size) <= max_width:
        return cleaned
    ellipsis = "…"
    while cleaned and c.stringWidth(cleaned + ellipsis, font_name, font_size) > max_width:
        cleaned = cleaned[:-1]
    return (cleaned.rstrip() + ellipsis) if cleaned else ellipsis


def generate_labels_pdf(devices: list[DeviceDetails], bot_username: str) -> bytes:
    reg_font, bold_font = _ensure_pdf_fonts()

    page_w, page_h = A4
    margin_x = 10 * mm
    margin_y = 10 * mm
    cols = 3
    rows = 7
    per_page = cols * rows

    cell_w = (page_w - 2 * margin_x) / cols
    cell_h = (page_h - 2 * margin_y) / rows
    qr_size = 26 * mm

    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    c.setTitle("Инвентаризационные этикетки оборудования")

    for idx, device in enumerate(devices):
        if idx > 0 and idx % per_page == 0:
            c.showPage()

        pos_on_page = idx % per_page
        row = pos_on_page // cols
        col = pos_on_page % cols

        x = margin_x + col * cell_w
        y = page_h - margin_y - (row + 1) * cell_h

        c.saveState()
        c.setStrokeColor(colors.HexColor("#B0B8C1"))
        c.setLineWidth(0.5)
        c.setDash(2, 2)
        c.rect(x, y, cell_w, cell_h)
        c.restoreState()

        url = build_device_deep_link(bot_username, device.inventory_number)
        qr_reader = ImageReader(BytesIO(_make_raw_qr_bytes(url)))
        qr_x = x + 3 * mm
        qr_y = y + (cell_h - qr_size) / 2
        c.drawImage(qr_reader, qr_x, qr_y, width=qr_size, height=qr_size)

        text_x = qr_x + qr_size + 2.5 * mm
        max_text_w = (x + cell_w - 2.5 * mm) - text_x

        c.setFillColor(colors.HexColor("#111111"))
        c.setFont(bold_font, 10)
        c.drawString(
            text_x,
            y + cell_h - 9.5 * mm,
            _fit_text(c, device.inventory_number, bold_font, 10, max_text_w),
        )

        c.setFont(bold_font, 8)
        c.drawString(
            text_x,
            y + cell_h - 15.5 * mm,
            _fit_text(c, device.name, bold_font, 8, max_text_w),
        )

        c.setFillColor(colors.HexColor("#333333"))
        c.setFont(reg_font, 7.5)
        c.drawString(
            text_x,
            y + cell_h - 21 * mm,
            _fit_text(c, device.model, reg_font, 7.5, max_text_w),
        )

        c.setFillColor(colors.HexColor("#1F4E78"))
        c.setFont(reg_font, 7.5)
        c.drawString(
            text_x,
            y + cell_h - 27.5 * mm,
            _fit_text(c, device.location, reg_font, 7.5, max_text_w),
        )

    c.save()
    return buffer.getvalue()
