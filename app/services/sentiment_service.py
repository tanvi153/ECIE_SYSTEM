"""
Sentiment Analysis & Explainable AI (XAI) Service.

Pure business logic extracted from `app/streamlit_app.py`. Returns structured
JSON token spans instead of raw HTML so callers (Jinja2/JS/API clients) render
highlights safely without XSS risk.
"""

import re
from typing import Any, Dict, List

import numpy as np

from app.utils.text_preprocessing import clean_text_for_inference

PRESET_REVIEWS: List[Dict[str, str]] = [
    {
        "id": "rave_positive",
        "label": "Rave Positive (5★): Wireless Headphones",
        "text": (
            "Outstanding wireless headphones! The noise cancellation is phenomenal, "
            "battery lasts forever, and sound is crystal clear."
        ),
    },
    {
        "id": "critical_negative",
        "label": "Critical Negative (1★): Defective Zipper",
        "text": (
            "Completely defective garbage. The zipper broke on the first day, "
            "terrible material quality, and customer service refused to refund."
        ),
    },
    {
        "id": "mixed_review",
        "label": "Nuanced Mixed Review: Sound vs Hinge",
        "text": (
            "The sound quality is fantastic and comfortable, "
            "but the plastic hinge snapped after two weeks of use."
        ),
    },
    {
        "id": "subtle_critique",
        "label": "Subtle Critique: Slow Shipping",
        "text": (
            "It works as advertised, but shipping was painfully slow "
            "and packaging arrived damaged."
        ),
    },
]


def compute_softmax(scores: np.ndarray) -> np.ndarray:
    """Numerically stable softmax for continuous confidence display."""
    arr = np.atleast_1d(np.asarray(scores, dtype=float))
    shifted = arr - np.max(arr)
    exp_scores = np.exp(shifted)
    return exp_scores / np.sum(exp_scores)


def estimate_star_band(label: str) -> str:
    lower = label.lower()
    if lower == "positive":
        return "4-5 Stars"
    if lower == "negative":
        return "1-2 Stars"
    return "3 Stars"


def get_presets() -> List[Dict[str, str]]:
    """Returns demonstration preset review scenarios."""
    return list(PRESET_REVIEWS)


def explain_review_decision(cleaned_text: str, pipeline: Any) -> Dict[str, Any]:
    """
    Computes unigram/bigram contributions using TF-IDF sparse activations and
    linear classifier coefficients. Returns structured token spans (no HTML).
    """
    try:
        vec = pipeline.named_steps["tfidf"]
        clf = pipeline.named_steps["clf"]
        feature_names = np.array(vec.get_feature_names_out())
        classes = [str(c).lower() for c in getattr(clf, "classes_", [])]

        if clf.coef_.shape[0] == 1:
            sign = 1.0 if (len(classes) == 2 and classes[1] == "positive") else -1.0
            polarity_coefs = clf.coef_[0] * sign
        elif "positive" in classes and "negative" in classes:
            pos_idx = classes.index("positive")
            neg_idx = classes.index("negative")
            polarity_coefs = clf.coef_[pos_idx] - clf.coef_[neg_idx]
        else:
            polarity_coefs = clf.coef_[0]

        x_vec = vec.transform([cleaned_text])
        nz_indices = x_vec.nonzero()[1]
        values = x_vec.data

        contributions: List[Dict[str, Any]] = []
        phrase_weights: Dict[str, float] = {}

        for idx, val in zip(nz_indices, values):
            phrase = str(feature_names[idx])
            weight = float(polarity_coefs[idx] * val)
            contributions.append({
                "word": phrase,
                "weight": round(weight, 6),
                "polarity": "positive" if weight > 0 else "negative",
            })
            if abs(weight) > 0.05:
                phrase_weights[phrase.lower()] = weight

        contributions.sort(key=lambda item: abs(item["weight"]), reverse=True)
        top_positive = [c for c in contributions if c["weight"] > 0][:5]
        top_negative = [c for c in contributions if c["weight"] < 0][:5]

        spans: List[Dict[str, Any]] = []
        if phrase_weights:
            sorted_phrases = sorted(phrase_weights.keys(), key=len, reverse=True)
            regex = re.compile(
                r"\b(" + "|".join(re.escape(p) for p in sorted_phrases) + r")\b",
                re.IGNORECASE,
            )
            last_end = 0
            for match in regex.finditer(cleaned_text):
                if match.start() > last_end:
                    spans.append({
                        "text": cleaned_text[last_end:match.start()],
                        "polarity": "neutral",
                        "weight": 0.0,
                    })
                matched = match.group(0)
                w = phrase_weights.get(matched.lower(), 0.0)
                spans.append({
                    "text": matched,
                    "polarity": "positive" if w > 0 else "negative",
                    "weight": round(w, 6),
                })
                last_end = match.end()
            if last_end < len(cleaned_text):
                spans.append({
                    "text": cleaned_text[last_end:],
                    "polarity": "neutral",
                    "weight": 0.0,
                })
        elif cleaned_text:
            spans.append({"text": cleaned_text, "polarity": "neutral", "weight": 0.0})

        return {
            "top_positive": top_positive,
            "top_negative": top_negative,
            "spans": spans,
            "has_explanation": len(contributions) > 0,
        }
    except Exception:
        return {
            "top_positive": [],
            "top_negative": [],
            "spans": [{"text": cleaned_text, "polarity": "neutral", "weight": 0.0}] if cleaned_text else [],
            "has_explanation": False,
        }


def analyze_review(text: str, pipeline: Any) -> Dict[str, Any]:
    """Predicts sentiment class, probabilities, and XAI attribution for a review."""
    cleaned = clean_text_for_inference(text)
    pred_label = str(pipeline.predict([cleaned])[0])
    classes = [str(c) for c in getattr(pipeline, "classes_", [])]

    if hasattr(pipeline, "predict_proba"):
        probs = np.asarray(pipeline.predict_proba([cleaned])[0], dtype=float)
    elif hasattr(pipeline, "decision_function"):
        scores = np.asarray(pipeline.decision_function([cleaned]), dtype=float)
        if scores.ndim == 1 and len(classes) == 2:
            # Binary decision_function returns scalar margin toward classes[1]
            margin = float(scores[0])
            pos_prob = 1.0 / (1.0 + np.exp(-np.clip(margin, -50, 50)))
            probs = np.array([1.0 - pos_prob, pos_prob], dtype=float)
        else:
            probs = compute_softmax(scores.reshape(-1))
    else:
        probs = np.full(len(classes), 1.0 / max(len(classes), 1), dtype=float)

    prob_map = {cls: round(float(prob), 6) for cls, prob in zip(classes, probs)}
    confidence = float(prob_map.get(pred_label, 0.0))
    xai = explain_review_decision(cleaned, pipeline)

    return {
        "sentiment": pred_label,
        "confidence": confidence,
        "estimated_star_band": estimate_star_band(pred_label),
        "classes": classes,
        "probabilities": prob_map,
        "preprocessed_text": cleaned,
        **xai,
    }
