from __future__ import annotations

from io import BytesIO

import qrcode
from PIL import Image, ImageDraw, ImageFont

from bot.services.fonts import find_cyrillic_font_path


DEEP_LINK_PREFIX = "inv_"


def build_device_deep_link(bot_username: str, inventory_number: str) -> str:
    clean_user = bot_username.strip().lstrip("@")
    clean_inv = inventory_number.strip().upper()
    return f"https://t.me/{clean_user}?start={DEEP_LINK_PREFIX}{clean_inv}"


def parse_device_deep_link_arg(arg: str | None) -> str | None:
    if not arg:
        return None
    cleaned = arg.strip()
    if not cleaned.lower().startswith(DEEP_LINK_PREFIX):
        return None
    inv = cleaned[len(DEEP_LINK_PREFIX) :].strip().upper()
    return inv or None


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    font_path = find_cyrillic_font_path(bold=bold)
    if font_path is not None:
        return ImageFont.truetype(str(font_path), size=size)
    return ImageFont.load_default()


def _truncate(text: str, max_len: int) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 1].rstrip() + "…"


def generate_qr_png(url: str, inventory_number: str, title: str = "") -> bytes:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(url)
    qr.make(fit=True)

    qr_img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    qr_w, qr_h = qr_img.size

    footer_h = 84 if title.strip() else 52
    canvas = Image.new("RGB", (qr_w, qr_h + footer_h), "white")
    canvas.paste(qr_img, (0, 0))

    draw = ImageDraw.Draw(canvas)
    font_inv = _load_font(26, bold=True)
    font_title = _load_font(18, bold=False)

    inv_text = inventory_number.strip().upper()
    inv_bbox = draw.textbbox((0, 0), inv_text, font=font_inv)
    inv_w = inv_bbox[2] - inv_bbox[0]
    draw.text(((qr_w - inv_w) / 2, qr_h + 6), inv_text, fill="#111111", font=font_inv)

    if title.strip():
        sub_text = _truncate(title, 34)
        sub_bbox = draw.textbbox((0, 0), sub_text, font=font_title)
        sub_w = sub_bbox[2] - sub_bbox[0]
        draw.text(((qr_w - sub_w) / 2, qr_h + 44), sub_text, fill="#444444", font=font_title)

    buffer = BytesIO()
    canvas.save(buffer, format="PNG")
    return buffer.getvalue()
