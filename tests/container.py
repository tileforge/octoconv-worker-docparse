"""Run in a disposable Linux image using tests/container.sh."""

import io
import json
import os
import socket
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFont

from octoconv_worker_docparse.convert import ConversionError, convert_pdf
from octoconv_worker_docparse.isolate import confine
from octoconv_worker_docparse.previews import preview_receipts


def sample():
    image = Image.new("RGB", (1275, 1650), "white")
    paint = ImageDraw.Draw(image)
    font = ImageFont.truetype("DejaVuSans.ttf", 48)
    for i, text in enumerate(
        [
            "OctoConv report",
            "Inspection record",
            "Material steel",
            "Quantity 120",
            "Control sample",
            "Result accepted",
        ]
    ):
        paint.text((130, 200 + 105 * i), text, font=font, fill="black")
    out = io.BytesIO()
    image.save(out, "PDF", resolution=150)
    return out.getvalue()


def main():
    assert os.geteuid() != 0
    payload = sample()
    with pdfium.PdfDocument(payload) as f:
        assert len(f) == 1
    deadline = time.time() + 240
    md = convert_pdf(payload, "md", 1024**2, deadline, lambda: False)
    assert "steel" in md.decode().lower(), "missing OCR text in Markdown"
    doc = json.loads(convert_pdf(payload, "json", 1024**2, deadline, lambda: False))
    assert len(doc["pages"]) == 1 and any(
        "steel" in block["text"].lower() and block["prov"][0]["page_no"] == 1 for block in doc["texts"]
    )
    print("OCR, JSON provenance and Markdown OK")

    def upload(method, url, *, body, **kwargs):
        assert method == "PUT"
        with Image.open(io.BytesIO(body)) as im:
            assert im.size == (256, 256)
            assert im.convert("L").getextrema()[0] < 200
        return 200, b""

    flag = SimpleNamespace(lease_until=deadline, outcome="")
    for fmt in ["png", "webp"]:
        plan = {"enabled": True, "format": fmt, "sizes": [256], "links": ["https://example.org/cover"]}
        with patch("octoconv_worker_docparse.previews.request", side_effect=upload):
            assert (
                len(preview_receipts(payload, {"extensions": {"preview": plan}}, None, flag, deadline))
                == 1
            )
    print("Preview receipts OK")
    try:
        convert_pdf(b"%PDF-malformed", "md", 1024**2, deadline, lambda: False)
    except ConversionError:
        pass
    else:
        raise RuntimeError("malformed input accepted")

    # Keep the probe outside the path granted to the parser.
    with tempfile.NamedTemporaryFile() as canary:
        path = Path(canary.name)
        path.read_bytes()
        root = Path(tempfile.mkdtemp())
        os.chdir(root)
        confine(Path("/opt/models"))
        for fn in [path.read_bytes, socket.socket, lambda: Path("/tmp/escape").write_text("blocked")]:
            try:
                fn()
            except PermissionError:
                pass
            else:
                raise RuntimeError("missing isolation")
        (root / "result").write_text("ok")
        print("Landlock and seccomp OK", flush=True)
        # The isolated process has no permission to unlink the external canary.
        os._exit(0)


if __name__ == "__main__":
    main()
