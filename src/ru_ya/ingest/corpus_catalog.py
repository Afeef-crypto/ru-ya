"""Catalog of local curated PDFs for the ingest portal."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from ru_ya.config import get_settings

FOLDER_DEFAULTS = {
    "1 - Hadith Dream Chapters": {
        "tier": 1,
        "tags": ["taxonomy", "ta'bir", "hadith"],
    },
    "2 - Commentaries and Classical Imams": {
        "tier": 1,
        "tags": ["commentary", "ta'bir"],
    },
    "3 - Classical Tabir Books": {
        "tier": 2,
        "tags": ["symbol", "ta'bir", "dictionary"],
    },
    "4 - Modern Salafi and Sunni Books": {
        "tier": 2,
        "tags": ["fatwa", "ta'bir", "adab"],
    },
}


@dataclass
class CatalogBook:
    id: str
    title: str
    path: Path
    collection: str
    tier: int
    topic_tags: list[str] = field(default_factory=list)
    author: str | None = None
    lang: str = "ar"
    size_bytes: int = 0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "path": str(self.path),
            "collection": self.collection,
            "tier": self.tier,
            "topic_tags": self.topic_tags,
            "author": self.author,
            "lang": self.lang,
            "size_bytes": self.size_bytes,
        }


def default_corpus_root() -> Path:
    settings = get_settings()
    configured = getattr(settings, "ruya_corpus_root", "") or ""
    if configured:
        return Path(configured)
    root = Path(__file__).resolve().parents[3]
    return root / "Dream-Interpretation-Books-PDFs" / "Dream-Interpretation-Books-PDFs"


def _book_id(path: Path) -> str:
    digest = hashlib.sha1(str(path.resolve()).encode("utf-8")).hexdigest()[:12]
    return digest


def _infer_author(stem: str) -> str | None:
    name = stem.lower()
    mapping = [
        ("dinawari", "al-Dinawari"),
        ("nabulsi", "al-Nabulsi"),
        ("bukhari", "al-Bukhari"),
        ("muslim", "Muslim"),
        ("ibn majah", "Ibn Majah"),
        ("tirmidhi", "al-Tirmidhi"),
        ("ibn hajar", "Ibn Hajar"),
        ("fath al-bari", "Ibn Hajar"),
        ("ibn al-qayyim", "Ibn al-Qayyim"),
        ("ibn qutayba", "Ibn Qutayba"),
        ("ibn shahin", "Ibn Shahin"),
        ("ibn abi al-dunya", "Ibn Abi al-Dunya"),
        ("nawawi", "al-Nawawi"),
        ("ibn sirin", "Attrib. Ibn Sirin"),
    ]
    for key, author in mapping:
        if key in name:
            return author
    return None


def list_catalog_books(root: Path | None = None) -> list[CatalogBook]:
    base = root or default_corpus_root()
    if not base.exists():
        return []
    books: list[CatalogBook] = []
    for pdf in sorted(base.rglob("*.pdf")):
        collection = pdf.parent.name
        defaults = FOLDER_DEFAULTS.get(
            collection, {"tier": 3, "tags": ["ta'bir"]}
        )
        tier = int(defaults["tier"])
        tags = list(defaults["tags"])
        stem_l = pdf.stem.lower()
        if "ibn sirin" in stem_l or "tafaul" in stem_l or "mujam tafsir" in stem_l:
            tier = 3
            tags = ["symbol", "dictionary", "disputed_attribution"]
        books.append(
            CatalogBook(
                id=_book_id(pdf),
                title=pdf.stem,
                path=pdf.resolve(),
                collection=collection,
                tier=tier,
                topic_tags=tags,
                author=_infer_author(pdf.stem),
                size_bytes=pdf.stat().st_size,
            )
        )
    return books


def resolve_book(book_id: str, root: Path | None = None) -> CatalogBook | None:
    for book in list_catalog_books(root):
        if book.id == book_id:
            return book
    return None
