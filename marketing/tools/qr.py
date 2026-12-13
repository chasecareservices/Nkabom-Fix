"""Writes assets/qr-*.svg: QR codes for the site pages named in config.json.

Run: python3 marketing/tools/qr.py   (needs: pip install qrcode)
"""
import json
from pathlib import Path

import qrcode
import qrcode.image.svg

ROOT = Path(__file__).resolve().parent.parent
cfg = json.loads((ROOT / "config.json").read_text())
base = cfg["siteUrl"].rstrip("/")
PAGES = {"home": "/", "report": "/report", "hire": "/hire", "join": "/fixers/join"}
for name, path in PAGES.items():
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=0, box_size=10,
                       image_factory=qrcode.image.svg.SvgPathImage)
    qr.add_data(base + path)
    qr.make(fit=True)
    qr.make_image().save(ROOT / "assets" / f"qr-{name}.svg")
    print(name, base + path)
