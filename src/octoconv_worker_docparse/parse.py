"""Docling adapter. Run only in the per-document child process."""

import json
import os
import sys
from pathlib import Path

MAX_PAGES = 64


def inspect_pdf(path):
    import pypdfium2 as pdfium

    # The byte limit alone cannot bound the cost of rendering a huge page.
    with pdfium.PdfDocument(path) as pdf:
        if pdfium.raw.FPDF_GetSecurityHandlerRevision(pdf.raw) != -1 or not 1 <= len(pdf) <= MAX_PAGES:
            raise ValueError("unsupported PDF")
        for i in range(len(pdf)):
            w, h = pdf.get_page_size(i)
            if not (0 < w <= 3600 and 0 < h <= 3600 and w * h <= 3000000):
                raise ValueError("unsupported page dimensions")
        return len(pdf)


def export(doc, target):
    if target == "md":
        value = doc.export_to_markdown()
        if not value.strip():
            raise ValueError("empty Markdown")
        return value.encode("utf-8")
    if target != "json":
        raise ValueError("unknown format")
    return json.dumps(
        doc.export_to_dict(), ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode("utf-8")


def parse(path, target, models):
    page_count = inspect_pdf(path)
    import torch
    from docling.datamodel.accelerator_options import (
        AcceleratorDevice,
        AcceleratorOptions,
    )
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import (
        PdfPipelineOptions,
        TableFormerMode,
        TableStructureOptions,
        TesseractCliOcrOptions,
    )
    from docling.document_converter import DocumentConverter, PdfFormatOption

    torch.set_num_threads(4)
    opts = PdfPipelineOptions(
        artifacts_path=models,
        accelerator_options=AcceleratorOptions(num_threads=4, device=AcceleratorDevice.CPU),
        do_ocr=True,
        ocr_options=TesseractCliOcrOptions(lang=["rus", "eng"]),
        do_table_structure=True,
        table_structure_options=TableStructureOptions(
            do_cell_matching=True, mode=TableFormerMode.ACCURATE
        ),
        enable_remote_services=False,
    )
    parser = DocumentConverter(
        allowed_formats=[InputFormat.PDF],
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)},
    )
    result = parser.convert(path, max_num_pages=MAX_PAGES)
    if result.status.value.lower() != "success" or len(result.document.pages) != page_count:
        raise ValueError("incomplete parse")
    return export(result.document, target)


def render_covers(path, fmt, sizes, limit):
    import io

    import pypdfium2 as pdfium
    from PIL import Image, ImageOps

    inspect_pdf(path)
    with pdfium.PdfDocument(path) as pdf:
        page = pdf[0]
        bitmap = page.render(scale=max(sizes) / max(page.get_size()))
        image = bitmap.to_pil().convert("RGB")
        for ordinal, edge in enumerate(sizes, 1):
            out = io.BytesIO()
            thumb = ImageOps.pad(image, (edge, edge), method=Image.Resampling.LANCZOS, color="white")
            thumb.save(out, format=fmt.upper(), lossless=True, method=2)
            if out.tell() <= limit:
                Path(f"cover-{ordinal}").write_bytes(out.getvalue())


def main():
    models = Path(os.environ["DOCPARSE_MODELS"]).resolve(strict=True)
    # -I omits the script directory. Import only from the installed application.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from isolate import confine

    try:
        confine(models)
    except (OSError, RuntimeError):
        return 72
    if sys.argv[1] in ("png", "webp"):
        render_covers(Path("source.pdf"), sys.argv[1], list(map(int, sys.argv[3:])), int(sys.argv[2]))
        return 0
    data = parse(Path("source.pdf"), sys.argv[1], models)
    if len(data) > int(sys.argv[2]):
        return 73
    Path("result").write_bytes(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
