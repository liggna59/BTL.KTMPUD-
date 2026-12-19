"""Vietnamese accent-free search normalization and safe filename slug helpers."""

from __future__ import annotations

import re
import unicodedata


def normalize_vi_search(raw: str) -> str:
    """Normalize Vietnamese product/customer text for fast accent-free search.

    Preserves decimal dots and dimension separator ``x`` (e.g. ``2x1.5``, ``4.0``).
    Example:
        ``"Dây điện Cadisun 2x1.5 (Đỏ)"`` -> ``"day dien cadisun 2x1.5 do"``
    """
    if not isinstance(raw, str):
        raise TypeError("raw must be a str")

    text = raw.strip().lower().replace("đ", "d")
    no_marks = "".join(
        ch for ch in unicodedata.normalize("NFD", text) if unicodedata.category(ch) != "Mn"
    )
    cleaned = re.sub(r"[^a-z0-9.x]+", " ", no_marks)
    normalized = re.sub(r"\s+", " ", cleaned).strip()

    # Assertion: normalized search keys must never retain line breaks or outer whitespace
    assert "\n" not in normalized and "\r" not in normalized
    assert normalized == normalized.strip()
    return normalized


def tokenize_vi_search(query: str) -> tuple[str, ...]:
    """Split a search query into unique normalized tokens preserving input order."""
    normalized = normalize_vi_search(query)
    if not normalized:
        return ()
    seen: dict[str, None] = {}
    for token in normalized.split(" "):
        if token and token not in seen:
            seen[token] = None
    return tuple(seen.keys())


def matches_search_tokens(search_text: str, query: str) -> bool:
    """Match all query tokens with AND semantics regardless of token order."""
    tokens = tokenize_vi_search(query)
    if not tokens:
        return True
    haystack = normalize_vi_search(search_text)
    return all(token in haystack for token in tokens)


def build_safe_customer_slug(customer_name: str | None, max_len: int = 35) -> str:
    """Convert customer name into an ASCII filename slug (fallback ``Khach_Le``)."""
    if max_len <= 0:
        raise ValueError("max_len must be positive")
    if not customer_name:
        return "Khach_Le"
    normalized = normalize_vi_search(customer_name).replace(".", "")
    parts = [word.capitalize() for word in normalized.split(" ") if word]
    slug = "_".join(parts)
    if not slug:
        return "Khach_Le"
    trimmed = slug[:max_len].rstrip("_")
    return trimmed or "Khach_Le"
