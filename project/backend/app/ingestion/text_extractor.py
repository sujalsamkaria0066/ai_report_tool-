from __future__ import annotations

from io import BytesIO
import re


def extract_text(content: bytes) -> str:
    """Improved PDF text extraction with structure preservation."""

    if not content:
        return ""

    text = ""

    # ✅ STEP 1: Try pypdf
    try:
        from pypdf import PdfReader

        reader = PdfReader(BytesIO(content))
        pages_text: list[str] = []

        for page in reader.pages:
            page_text = page.extract_text() or ""

            # 🔥 FIX: normalize spacing (IMPORTANT)
            page_text = _normalize_spacing(page_text)

            if page_text.strip():
                pages_text.append(page_text)

        extracted = "\n".join(pages_text).strip()

        if extracted:
            return extracted

    except Exception:
        pass

    # ❌ fallback only if absolutely needed
    try:
        text = content.decode("utf-8", errors="ignore")
    except Exception:
        text = content.decode("latin-1", errors="ignore")

    return _normalize_spacing(text).strip()


# 🔥 IMPORTANT FUNCTION
def _normalize_spacing(text: str) -> str:
    """
    Normalize PDF text to make table detection easier.
    """

    if not text:
        return ""

    # remove weird characters
    text = text.replace("\x00", "").replace("\u0000", "")

    # normalize line breaks
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # collapse excessive spaces BUT preserve column gaps
    lines = []
    for line in text.split("\n"):
        # 🔥 keep multiple spaces (important for table detection)
        cleaned = re.sub(r"[ \t]+", " ", line).strip()

        if cleaned:
            lines.append(cleaned)

    return "\n".join(lines)