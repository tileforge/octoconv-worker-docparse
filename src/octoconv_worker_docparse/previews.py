"""Optional first-page thumbnails. Rendering stays inside a separate parser sandbox."""

import hashlib
import http.client
import tempfile
import time
from pathlib import Path

from .convert import ConversionError, read_result, run_child
from .origin import OriginRejected, request, require_https

MAX_PREVIEW = 8 << 20


def preview_receipts(pdf, assignment, file_ctx, flag, deadline):
    extensions = assignment.get("extensions")
    plan = extensions.get("preview") if isinstance(extensions, dict) else None
    if not isinstance(plan, dict) or plan.get("enabled") is not True or plan.get("animated"):
        return []
    fmt, sizes, links = plan.get("format"), plan.get("sizes"), plan.get("links")
    if (
        fmt not in ("webp", "png")
        or not isinstance(sizes, list)
        or not 1 <= len(sizes) <= 3
        or not isinstance(links, list)
        or len(sizes) != len(links)
        or not all(type(s) is int and 64 <= s <= 1280 for s in sizes)
        or sizes != sorted(set(sizes))
    ):
        return []
    until = min(deadline - 10, flag.lease_until - 5, time.time() + 8)
    if flag.outcome or until <= time.time():
        return []
    receipts = []
    try:
        for url in links:
            require_https(url)
        with tempfile.TemporaryDirectory(prefix="docparse-cover-") as tmp:
            root = Path(tmp)
            (root / "source.pdf").write_bytes(pdf)
            run_child(root, fmt, MAX_PREVIEW, until, lambda: bool(flag.outcome), sizes=sizes)
            for ordinal, link in enumerate(links, 1):
                try:
                    data = read_result(root / f"cover-{ordinal}", MAX_PREVIEW)
                    timeout = min(2, until - time.time())
                    if timeout <= 0 or flag.outcome:
                        break
                    status, _ = request(
                        "PUT",
                        link,
                        body=data,
                        context=file_ctx,
                        read_body=False,
                        headers={"Content-Type": "image/" + fmt},
                        timeout=timeout,
                        deadline=until,
                        cancelled=lambda: bool(flag.outcome),
                    )
                    if 200 <= status < 300:
                        receipts.append(
                            {
                                "ordinal": ordinal,
                                "sha256": hashlib.sha256(data).hexdigest(),
                                "byte_size": len(data),
                            }
                        )
                except (
                    ConversionError,
                    OriginRejected,
                    OSError,
                    http.client.HTTPException,
                    ValueError,
                ):
                    continue
    except (ConversionError, OriginRejected, OSError, ValueError):
        pass
    return receipts
