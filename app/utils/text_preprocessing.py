"""
Lightweight Text Preprocessing Utilities for E-CIE.

Extracted from `src/train_sentiment.py` so runtime inference and API services
never pull in training-only dependencies (`matplotlib`, `mlflow`, `sqlalchemy`).
"""

import html
import re
from typing import List, Tuple

ORDERED_CONTRACTIONS: List[Tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bwon['’]t\b", re.IGNORECASE), "will not"),
    (re.compile(r"\bcan['’]t\b", re.IGNORECASE), "cannot"),
    (re.compile(r"\bshan['’]t\b", re.IGNORECASE), "shall not"),
    (re.compile(r"\blet['’]s\b", re.IGNORECASE), "let us"),
    (re.compile(r"n['’]t\b", re.IGNORECASE), " not"),
    (re.compile(r"['’]re\b", re.IGNORECASE), " are"),
    (re.compile(r"['’]s\b", re.IGNORECASE), " is"),
    (re.compile(r"['’]d\b", re.IGNORECASE), " would"),
    (re.compile(r"['’]ll\b", re.IGNORECASE), " will"),
    (re.compile(r"['’]ve\b", re.IGNORECASE), " have"),
    (re.compile(r"['’]m\b", re.IGNORECASE), " am"),
]

HTML_TAG_PATTERN = re.compile(r"<[^>]+>")
MULTI_SPACE_PATTERN = re.compile(r"\s+")

SENTIMENT_PRESERVING_WORDS = {
    "no", "not", "nor", "never", "none", "nothing", "neither",
    "nobody", "nowhere", "cannot", "without", "against",
    "hardly", "scarcely", "barely",
}


def expand_contractions(text_value: str) -> str:
    """
    Decodes HTML entities, strips raw HTML tags, and applies ordered regex rules
    to expand English contractions while handling curly apostrophes.
    """
    if not isinstance(text_value, str):
        return ""
    expanded = html.unescape(text_value)
    expanded = HTML_TAG_PATTERN.sub(" ", expanded)
    for pattern, replacement in ORDERED_CONTRACTIONS:
        expanded = pattern.sub(replacement, expanded)
    return MULTI_SPACE_PATTERN.sub(" ", expanded).strip()


def clean_text_for_inference(text_value: str) -> str:
    """Lowercases, trims, unescapes HTML, and expands contractions for inference."""
    if not isinstance(text_value, str):
        return ""
    return expand_contractions(text_value.lower().strip())
