"""QR issuing: the label holds only https://<host>/p/<batteryPassportId>, never battery data."""
from __future__ import annotations

import io
from urllib.parse import quote

import qrcode
from qrcode.constants import ERROR_CORRECT_M
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from ..config import settings


def passport_url(bpid: str) -> str:
    return f"{settings.public_base_url}/p/{quote(bpid)}"


def qr_png(url: str, box: int = 10) -> bytes:
    qr = qrcode.QRCode(error_correction=ERROR_CORRECT_M, box_size=box, border=2)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0f172a", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class LabelSheet:
    """A4 sheet of cols x rows label slots, each with the QR code, the identifier and the model."""

    def __init__(self, cols: int = 3, rows: int = 7):
        self.cols, self.rows = cols, rows
        self.items: list[tuple[str, str, str]] = []

    def add(self, url: str, bpid: str, model: str) -> None:
        self.items.append((url, bpid, model))

    def as_pdf(self) -> bytes:
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=A4)
        c.setTitle("Battery Passport QR labels")
        page_w, page_h = A4
        margin_x, margin_y = 8 * mm, 10 * mm
        cell_w = (page_w - 2 * margin_x) / self.cols
        cell_h = (page_h - 2 * margin_y) / self.rows
        per_page = self.cols * self.rows
        for n, (url, bpid, model) in enumerate(self.items):
            if n and n % per_page == 0:
                c.showPage()
            slot = n % per_page
            col, row = slot % self.cols, slot // self.cols
            x = margin_x + col * cell_w
            y = page_h - margin_y - (row + 1) * cell_h
            c.setStrokeColorRGB(0.85, 0.87, 0.9)
            c.setDash(2, 2)
            c.roundRect(x + 2 * mm, y + 2 * mm, cell_w - 4 * mm, cell_h - 4 * mm, 3 * mm)
            c.setDash()
            size = cell_h - 10 * mm
            c.drawImage(ImageReader(io.BytesIO(qr_png(url, box=6))), x + 4 * mm, y + 5 * mm, size, size)
            tx = x + 6 * mm + size
            c.setFillColorRGB(0.06, 0.09, 0.16)
            c.setFont("Helvetica-Bold", 11)
            c.drawString(tx, y + cell_h / 2 + 4 * mm, bpid)
            c.setFont("Helvetica", 7.5)
            c.setFillColorRGB(0.3, 0.34, 0.4)
            c.drawString(tx, y + cell_h / 2 - 1 * mm, model[:28])
            c.setFont("Helvetica", 6)
            c.drawString(tx, y + cell_h / 2 - 5 * mm, "EU Battery Passport")
        c.save()
        return buf.getvalue()
