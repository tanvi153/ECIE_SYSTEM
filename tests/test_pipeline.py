"""
Test Suite for ECIE Security, Sentiment Analysis, and Preprocessing Pipeline.
"""

import re
import joblib
import pytest
from sklearn.pipeline import Pipeline

from src.config import (
    PROJECT_ROOT,
    SENTIMENT_PIPELINE_PATH,
)
from src.database import test_db_connection as check_db_connection
from src.models.predict import predict_sentiment
from src.train_sentiment import expand_contractions


def test_no_hardcoded_passwords_or_windows_paths():
    """Verifies no passwords, legacy POSTGRES_* vars, or Windows paths exist in tracked files."""
    forbidden_patterns = [
        ("C:\\TANVI", re.compile(r"C:\\TANVI", re.IGNORECASE)),
        ("C:\\Users", re.compile(r"C:\\Users", re.IGNORECASE)),
        ("hardcoded password", re.compile(r"tanvi" + r"0906", re.IGNORECASE)),
        ("hardcoded db password", re.compile(r"tanvi" + r"postgres", re.IGNORECASE)),
        ("legacy POSTGRES_* env var", re.compile(r"\bPOSTGRES_(HOST|PORT|DB|USER|PASSWORD)\b")),
    ]

    scan_files = (
        list(PROJECT_ROOT.glob("src/**/*.py"))
        + list(PROJECT_ROOT.glob("app/**/*.py"))
        + list(PROJECT_ROOT.glob("scripts/**/*.py"))
        + [
            PROJECT_ROOT / "run_app.sh",
            PROJECT_ROOT / "docker-compose.yml",
            PROJECT_ROOT / "docs" / "powerbi_guide.md",
            PROJECT_ROOT / ".env.example",
            PROJECT_ROOT / "sql" / "schema.sql",
        ]
    )

    for fpath in scan_files:
        if fpath.exists():
            content = fpath.read_text(encoding="utf-8")
            for label, pattern in forbidden_patterns:
                assert not pattern.search(content), f"Found {label} in {fpath}"


def test_env_file_is_gitignored():
    """.env file must exist and must be ignored by Git."""
    gitignore_path = PROJECT_ROOT / ".gitignore"
    assert gitignore_path.exists(), ".gitignore does not exist"
    gitignore_content = gitignore_path.read_text(encoding="utf-8")
    assert ".env" in gitignore_content.splitlines(), ".env not in .gitignore"


def test_database_connection():
    """PostgreSQL database connectivity check using .env configuration (skips if offline in CI)."""
    try:
        connected = check_db_connection()
    except Exception:
        connected = False

    if not connected:
        pytest.skip("PostgreSQL database is offline or running in isolated CI runner.")
    assert connected is True


def test_contraction_expansion():
    """Validates ordered contraction expansion handling."""
    test_cases = [
        ("I won't accept this", "I will not accept this"),
        ("I can't believe it", "I cannot believe it"),
        ("They didn't arrive", "They did not arrive"),
        ("It's wonderful, we're glad", "It is wonderful, we are glad"),
        ("You won’t regret it", "You will not regret it"),  # Curly apostrophe
    ]
    for raw, expected in test_cases:
        assert expand_contractions(raw) == expected, f"Failed on '{raw}'"


def test_clean_and_sanitize_html_entities():
    """Validates HTML unescaping, contraction expansion, and whitespace sanitization."""
    raw_html = "I didn&#39;t like it.&amp; It was really bad!<br />"
    cleaned = expand_contractions(raw_html)
    assert "did not" in cleaned
    assert "&#39;" not in cleaned
    assert "<br" not in cleaned


def test_sentiment_pipeline_artifact():
    """Ensures the unified pipeline artifact exists and can predict valid classes."""
    assert SENTIMENT_PIPELINE_PATH.exists(), f"Missing {SENTIMENT_PIPELINE_PATH}"
    pipeline = joblib.load(SENTIMENT_PIPELINE_PATH)
    assert isinstance(pipeline, Pipeline), "Pipeline artifact is not an sklearn Pipeline"

    classes = set(pipeline.classes_)
    assert classes in ({"negative", "positive"}, {"negative", "neutral", "positive"}), f"Unexpected classes: {classes}"


def test_sentiment_prediction_inference():
    """Tests end-to-end sentiment inference and class probability output."""
    pos_res = predict_sentiment("This product is exceptional! Outstanding quality and great performance.")
    assert pos_res["sentiment"] == "positive"
    assert "confidence" in pos_res and 0.0 <= pos_res["confidence"] <= 1.0
    assert "probabilities" in pos_res
    assert sum(pos_res["probabilities"].values()) == pytest.approx(1.0, abs=1e-4)

    neg_res = predict_sentiment("Completely defective, broke on first use. Do not buy.")
    assert neg_res["sentiment"] == "negative"
    assert "confidence" in neg_res and 0.0 <= neg_res["confidence"] <= 1.0
    assert sum(neg_res["probabilities"].values()) == pytest.approx(1.0, abs=1e-4)

    neu_res = predict_sentiment("The item was ok. Neither particularly good nor terrible.")
    assert "probabilities" in neu_res
    assert neu_res["sentiment"] in neu_res["probabilities"]
    assert sum(neu_res["probabilities"].values()) == pytest.approx(1.0, abs=1e-4)


def test_sentiment_handles_empty_and_whitespace_input():
    """Validates that empty strings and whitespace do not crash the pipeline."""
    for empty_input in ["", "   ", "\n\t", "  a  "]:
        res = predict_sentiment(empty_input)
        assert "probabilities" in res
        assert res["sentiment"] in res["probabilities"]
        assert "confidence" in res and 0.0 <= res["confidence"] <= 1.0
        assert sum(res["probabilities"].values()) == pytest.approx(1.0, abs=1e-4)
