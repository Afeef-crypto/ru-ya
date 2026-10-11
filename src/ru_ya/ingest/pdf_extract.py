"""PDF text extraction with quality checks and optional Arabic OCR fallback."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path


_ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
# Poppler + Tesseract: never rasterize an entire book in one call (OOM / multi-hour hang).
_OCR_BATCH_SIZE = 4


class OcrCancelled(Exception):
    """Raised when a cancel callback aborts OCR mid-job."""


@dataclass
class PageText:
    page_number: int  # 1-indexed
    text: str
    source: str  # "text_layer" | "ocr" | "empty"
    arabic_chars: int = 0


@dataclass
class PdfExtractResult:
    path: str
    pages: list[PageText] = field(default_factory=list)
    used_ocr: bool = False
    warnings: list[str] = field(default_factory=list)

    @property
    def full_text(self) -> str:
        return "\n\n".join(p.text for p in self.pages if p.text.strip())

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def arabic_ratio(self) -> float:
        sample = self.full_text
        if not sample:
            return 0.0
        arabic = sum(1 for c in sample if _ARABIC_RE.match(c))
        letters = sum(1 for c in sample if c.isalpha() or _ARABIC_RE.match(c))
        return arabic / max(letters, 1)


def arabic_char_count(text: str) -> int:
    return sum(1 for c in text if _ARABIC_RE.match(c))


def text_quality_ok(text: str, *, min_chars: int = 40, min_arabic_ratio: float = 0.15) -> bool:
    stripped = text.strip()
    if len(stripped) < min_chars:
        return False
    letters = [c for c in stripped if c.isalpha() or _ARABIC_RE.match(c)]
    if len(letters) < max(20, min_chars // 3):
        return False
    arabic = sum(1 for c in letters if _ARABIC_RE.match(c))
    latin = sum(1 for c in letters if "a" <= c.lower() <= "z")
    arabic_ratio = arabic / len(letters)
    latin_ratio = latin / len(letters)
    # Reject mojibake / broken encodings common in scanned Arabic PDFs
    weird = sum(1 for c in stripped if c in "$&\\^`~|{}" or ord(c) > 0xFF and not _ARABIC_RE.match(c))
    weird_ratio = weird / max(len(stripped), 1)
    if weird_ratio > 0.02 and arabic_ratio < min_arabic_ratio:
        return False
    # Accept strong Arabic OR clean Latin (English sources)
    if arabic_ratio >= min_arabic_ratio:
        return True
    if latin_ratio >= 0.55 and weird_ratio <= 0.02:
        # Prefer real words over letter salad
        words = [w for w in re.findall(r"[A-Za-z]{3,}", stripped)]
        return len(words) >= 8
    return False


def extract_pdf(
    path: str | Path,
    *,
    max_pages: int | None = None,
    enable_ocr: bool = True,
    ocr_lang: str = "ara+eng",
    dpi: int = 200,
    on_progress: Callable[[dict], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> PdfExtractResult:
    path = Path(path)
    result = PdfExtractResult(path=str(path))
    if on_progress:
        on_progress({"stage": "text_layer", "message": "Reading PDF text layer…"})
    layer_pages = _extract_text_layer(path, max_pages=max_pages, warnings=result.warnings)

    pages: list[PageText] = []
    need_ocr_idxs: list[int] = []
    for page in layer_pages:
        if text_quality_ok(page.text):
            page.arabic_chars = arabic_char_count(page.text)
            page.source = "text_layer"
            pages.append(page)
        else:
            need_ocr_idxs.append(page.page_number)
            pages.append(
                PageText(
                    page_number=page.page_number,
                    text="",
                    source="empty",
                    arabic_chars=0,
                )
            )

    if enable_ocr and need_ocr_idxs:
        if on_progress:
            on_progress(
                {
                    "stage": "ocr",
                    "pages_done": 0,
                    "pages_total": len(need_ocr_idxs),
                    "message": f"OCR {len(need_ocr_idxs)} pages (batches of {_OCR_BATCH_SIZE})…",
                }
            )
        ocr_map = _ocr_pages(
            path,
            page_numbers=need_ocr_idxs,
            lang=ocr_lang,
            dpi=dpi,
            warnings=result.warnings,
            on_progress=on_progress,
            should_cancel=should_cancel,
        )
        if ocr_map:
            result.used_ocr = True
            for i, page in enumerate(pages):
                if page.page_number in ocr_map:
                    text = ocr_map[page.page_number]
                    pages[i] = PageText(
                        page_number=page.page_number,
                        text=text,
                        source="ocr" if text.strip() else "empty",
                        arabic_chars=arabic_char_count(text),
                    )

    result.pages = pages
    if not result.full_text.strip():
        result.warnings.append("No usable text extracted; OCR may be unavailable or pages are blank")
    return result


def _extract_text_layer(
    path: Path,
    *,
    max_pages: int | None,
    warnings: list[str],
) -> list[PageText]:
    try:
        import pymupdf
    except ImportError:
        try:
            import fitz as pymupdf  # older package name
        except ImportError:
            warnings.append("pymupdf not installed; falling back to pypdf")
            return _extract_with_pypdf(path, max_pages=max_pages, warnings=warnings)

    doc = pymupdf.open(path)
    try:
        n = doc.page_count
        limit = min(n, max_pages) if max_pages else n
        out: list[PageText] = []
        for i in range(limit):
            text = doc.load_page(i).get_text("text") or ""
            out.append(PageText(page_number=i + 1, text=text, source="text_layer"))
        return out
    finally:
        doc.close()


def _extract_with_pypdf(
    path: Path,
    *,
    max_pages: int | None,
    warnings: list[str],
) -> list[PageText]:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("Install pymupdf or pypdf for PDF extraction") from exc

    try:
        reader = PdfReader(str(path))
    except Exception as exc:  # noqa: BLE001
        warnings.append(f"pypdf open failed: {exc}")
        return []

    n = len(reader.pages)
    limit = min(n, max_pages) if max_pages else n
    out: list[PageText] = []
    for i in range(limit):
        try:
            text = reader.pages[i].extract_text() or ""
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"pypdf page {i+1} failed: {exc}")
            text = ""
        out.append(PageText(page_number=i + 1, text=text, source="text_layer"))
    return out


def _configure_tesseract(pytesseract_module) -> None:
    from ru_ya.config import get_settings

    settings = get_settings()
    cmd = settings.ruya_tesseract_cmd or r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    if Path(cmd).exists():
        pytesseract_module.pytesseract.tesseract_cmd = cmd
    prefix = settings.ruya_tessdata_prefix
    if not prefix:
        local = Path(__file__).resolve().parents[3] / "tessdata"
        if local.exists():
            prefix = str(local)
    if prefix:
        import os

        os.environ["TESSDATA_PREFIX"] = prefix


def _ocr_pages(
    path: Path,
    *,
    page_numbers: list[int],
    lang: str,
    dpi: int,
    warnings: list[str],
    on_progress: Callable[[dict], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> dict[int, str]:
    """OCR selected 1-indexed pages in small batches. Requires pdf2image + pytesseract."""
    try:
        from pdf2image import convert_from_path
        import pytesseract
    except ImportError:
        warnings.append(
            "OCR skipped: install pdf2image, pytesseract, and system Tesseract (ara+eng)"
        )
        return {}

    _configure_tesseract(pytesseract)

    try:
        out: dict[int, str] = {}
        from ru_ya.config import get_settings

        poppler_path = get_settings().ruya_poppler_path or None
        total = len(set(page_numbers))
        done = 0
        for range_start, range_end in _contiguous_ranges(page_numbers):
            for start in range(range_start, range_end + 1, _OCR_BATCH_SIZE):
                if should_cancel and should_cancel():
                    raise OcrCancelled("ingest cancelled during OCR")
                end = min(start + _OCR_BATCH_SIZE - 1, range_end)
                images = convert_from_path(
                    str(path),
                    dpi=dpi,
                    first_page=start,
                    last_page=end,
                    poppler_path=poppler_path or None,
                )
                for offset, image in enumerate(images):
                    page_no = start + offset
                    if should_cancel and should_cancel():
                        raise OcrCancelled("ingest cancelled during OCR")
                    try:
                        text = pytesseract.image_to_string(image, lang=lang) or ""
                    except pytesseract.TesseractError as exc:
                        warnings.append(f"tesseract page {page_no}: {exc}")
                        text = ""
                    except Exception as exc:  # noqa: BLE001
                        warnings.append(f"OCR page {page_no} failed: {exc}")
                        text = ""
                    out[page_no] = text
                    done += 1
                    if on_progress:
                        on_progress(
                            {
                                "stage": "ocr",
                                "pages_done": done,
                                "pages_total": total,
                                "current_page": page_no,
                                "message": f"OCR page {page_no} ({done}/{total})",
                            }
                        )
        return out
    except OcrCancelled:
        raise
    except Exception as exc:  # noqa: BLE001
        warnings.append(
            f"OCR failed (is poppler/tesseract installed?): {exc}"
        )
        return {}


def _contiguous_ranges(nums: list[int]) -> list[tuple[int, int]]:
    if not nums:
        return []
    ordered = sorted(set(nums))
    ranges: list[tuple[int, int]] = []
    start = prev = ordered[0]
    for n in ordered[1:]:
        if n == prev + 1:
            prev = n
            continue
        ranges.append((start, prev))
        start = prev = n
    ranges.append((start, prev))
    return ranges
