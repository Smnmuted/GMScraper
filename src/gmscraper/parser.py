"""Pure parsing and normalization helpers for Google Maps text and URLs."""

from __future__ import annotations

import hashlib
import re
from urllib.parse import unquote

# Currency symbols used by Google Maps for price tiers (1..4 repeated symbols)
_PRICE_SYMBOLS = r"[$€£₴₽₸¥₩₹₺₫₱₪]"
_PRICE_SYMBOL_RE = re.compile(rf"(?:^|\s|·)({_PRICE_SYMBOLS}{{1,4}})(?:\s|·|$)")
_PRICE_RANGE_RE = re.compile(
    r"(\d[\d\s,.]*)\s*[–\-−]\s*(\d[\d\s,.]*)\s*(?:[^\s·]{1,6})?",
    re.UNICODE,
)

# Rating patterns: "4.7", "4,7"
_RATING_RE = re.compile(r"\b([1-5][.,]\d)\b")

# Review counts: "(1,234)", "(1 234)", "1.2K", "1,2 тыс.", "3.4M", "2 млн"
_REVIEWS_COMPACT_RE = re.compile(
    r"\(?\s*(\d+(?:[.,]\d+)?)\s*(k|m|тыс\.?|млн\.?)\s*\)?",
    re.IGNORECASE | re.UNICODE,
)
_REVIEWS_PLAIN_RE = re.compile(r"\(\s*([\d\s\u00a0,]+)\s*\)")

# Coordinates in Google Maps URLs
_COORDS_DATA_RE = re.compile(r"!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)")
_COORDS_AT_RE = re.compile(r"@(-?\d+\.\d+),(-?\d+\.\d+)")

# Place hex ID (0x...:0x...) in Google Maps URLs
_PLACE_HEX_ID_RE = re.compile(r"(0x[0-9a-fA-F]+:0x[0-9a-fA-F]+)")


def parse_rating(text: str | None) -> float | None:
    """Extract a 1.0..5.0 float rating from localized text."""
    if not text:
        return None
    match = _RATING_RE.search(text.strip())
    if not match:
        return None
    value = float(match.group(1).replace(",", "."))
    if 1.0 <= value <= 5.0:
        return value
    return None


def parse_reviews_count(text: str | None) -> int | None:
    """Extract an integer review count from localized Google Maps text."""
    if not text:
        return None
    cleaned = text.replace("\u00a0", " ").strip()

    compact = _REVIEWS_COMPACT_RE.search(cleaned)
    if compact:
        num = float(compact.group(1).replace(",", "."))
        suffix = compact.group(2).lower().rstrip(".")
        multiplier = 1_000 if suffix in {"k", "тыс"} else 1_000_000
        return int(round(num * multiplier))

    plain = _REVIEWS_PLAIN_RE.search(cleaned)
    if plain:
        digits = re.sub(r"[^\d]", "", plain.group(1))
        if digits:
            return int(digits)

    # Fallback: plain number like "1 234 reviews" or "540 отзывов"
    fallback = re.search(
        r"([\d\s]+)\s*(?:review|reviews|отзыв|отзыва|отзывов|оцен)",
        cleaned,
        re.IGNORECASE | re.UNICODE,
    )
    if fallback:
        digits = re.sub(r"[^\d]", "", fallback.group(1))
        if digits:
            return int(digits)

    return None


def parse_price(text: str | None) -> tuple[int | None, str | None]:
    """Return (normalized price_level 1..4, raw price string) if present."""
    if not text:
        return None, None
    cleaned = text.replace("\u00a0", " ").strip()

    symbol_match = _PRICE_SYMBOL_RE.search(cleaned)
    if symbol_match:
        raw = symbol_match.group(1)
        level = min(max(len(raw), 1), 4)
        return level, raw

    range_match = _PRICE_RANGE_RE.search(cleaned)
    if range_match:
        raw = range_match.group(0).strip()
        # Keep raw range; level is not inferred because currencies vary wildly across cities
        return None, raw

    return None, None


def extract_coordinates_from_url(url: str | None) -> tuple[float | None, float | None]:
    """Extract (latitude, longitude) from a Google Maps place URL."""
    if not url:
        return None, None
    decoded = unquote(url)
    # Prefer exact pin coordinates (!3d...!4d...) over viewport center (@lat,lng)
    for pattern in (_COORDS_DATA_RE, _COORDS_AT_RE):
        match = pattern.search(decoded)
        if match:
            lat, lng = float(match.group(1)), float(match.group(2))
            if -90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0:
                return lat, lng
    return None, None


def extract_place_id(
    url: str | None,
    name: str,
    city: str,
    address: str | None = None,
) -> str:
    """Extract a stable place_id from URL or compute a deterministic fallback hash."""
    if url:
        match = _PLACE_HEX_ID_RE.search(url)
        if match:
            return match.group(1).lower()
    key = f"{city.strip().lower()}|{name.strip().lower()}|{(address or '').strip().lower()}"
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
    return f"hash:{digest}"


def slugify(text: str) -> str:
    """Convert city or label into a filesystem-safe slug."""
    normalized = re.sub(r"[^\w\s-]", "", text.strip().lower(), flags=re.UNICODE)
    normalized = re.sub(r"[-\s]+", "_", normalized).strip("_")
    return normalized or "city"
