"""
Centralized Runtime Registry for Pre-trained ML Models & Analytical Snapshots.

Replaces Streamlit's `@st.cache_resource` and `@st.cache_data`. Artifacts are
loaded once during FastAPI `lifespan` startup and shared across requests.
"""

import ctypes
import gc
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
import pandas as pd

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError
from app.core.logging import get_logger

logger = get_logger("app.ml_registry")


def _release_memory() -> None:
    """Runs GC and asks glibc to return freed heap pages to the OS on Linux."""
    gc.collect()
    try:
        libc = ctypes.CDLL("libc.so.6")
        if hasattr(libc, "malloc_trim"):
            libc.malloc_trim(0)
    except Exception:
        pass


@dataclass
class MLRegistry:
    """In-memory holder for ML pipelines and pre-aggregated snapshot datasets."""

    settings: Settings
    sentiment_pipeline: Optional[Any] = None
    recommender_bundle: Optional[Dict[str, Any]] = None
    products_df: Optional[pd.DataFrame] = None
    asin_to_idx: Dict[str, int] = field(default_factory=dict)
    seller_catalog_df: Optional[pd.DataFrame] = None
    seller_feedback: Optional[Dict[str, Dict[str, List[Dict[str, Any]]]]] = None
    powerbi_master_df: Optional[pd.DataFrame] = None
    price_vs_rating_df: Optional[pd.DataFrame] = None

    def load_all(self) -> None:
        """Best-effort eager preload at startup (never crashes process if missing)."""
        self._load_sentiment()
        self._load_recommender()
        self._load_snapshots()

    def _evict_recommender(self) -> None:
        if self.recommender_bundle is not None or self.products_df is not None:
            self.recommender_bundle = None
            self.products_df = None
            self.asin_to_idx = {}
            _release_memory()

    def _evict_sentiment(self) -> None:
        if self.sentiment_pipeline is not None:
            self.sentiment_pipeline = None
            _release_memory()

    def _load_sentiment(self) -> None:
        if self.settings.single_model_mode:
            self._evict_recommender()
        path = self.settings.sentiment_pipeline_path
        if path.exists():
            self.sentiment_pipeline = joblib.load(path)
            _release_memory()
            logger.info("Loaded sentiment pipeline from %s", path.name)
        else:
            logger.warning("Sentiment pipeline not found at %s", path)

    def _load_recommender(self) -> None:
        if self.settings.single_model_mode:
            self._evict_sentiment()
        path = self.settings.recommender_model_path
        if not path.exists():
            logger.warning("Recommender bundle not found at %s", path)
            return
        bundle = joblib.load(path)
        nn_model = bundle.get("nn_model")
        fit_x = getattr(nn_model, "_fit_X", None)
        if fit_x is not None and getattr(fit_x, "dtype", None) == np.float64:
            nn_model._fit_X = fit_x.astype(np.float32)
        self.recommender_bundle = bundle
        df = bundle.get("products_df")
        if df is None:
            csv_path = self.settings.data_dir / "products_sample.csv"
            if csv_path.exists():
                df = pd.read_csv(csv_path)
        if df is not None:
            self.products_df = self._standardize_catalog(df)
            self.asin_to_idx = {
                str(asin).strip().upper(): idx
                for idx, asin in enumerate(self.products_df["parent_asin"])
            }
        _release_memory()
        logger.info(
            "Loaded recommender bundle from %s (%d products)",
            path.name,
            len(self.products_df) if self.products_df is not None else 0,
        )

    @staticmethod
    def _standardize_catalog(df: pd.DataFrame) -> pd.DataFrame:
        cleaned = df.copy()
        cleaned["product_title"] = cleaned["product_title"].fillna("Unknown Product").astype(str).str.strip()
        cleaned["category"] = cleaned["category"].fillna("General Merchandise").astype(str).str.strip()
        if "main_category" in cleaned.columns:
            cleaned["main_category"] = cleaned["main_category"].fillna("General").astype(str).str.strip()
        else:
            cleaned["main_category"] = cleaned["category"]
        cleaned["price"] = pd.to_numeric(cleaned["price"], errors="coerce").fillna(19.99).round(2)
        cleaned["avg_rating"] = pd.to_numeric(cleaned["avg_rating"], errors="coerce").fillna(4.0).round(2)
        cleaned["review_count"] = pd.to_numeric(cleaned["review_count"], errors="coerce").fillna(1).astype(int)
        return cleaned.reset_index(drop=True)

    def _load_snapshots(self) -> None:
        data_dir = Path(self.settings.data_dir)
        seller_csv = data_dir / "seller_catalog_performance.csv"
        if seller_csv.exists():
            self.seller_catalog_df = pd.read_csv(seller_csv)
            logger.info("Loaded seller_catalog_performance.csv (%d rows)", len(self.seller_catalog_df))

        feedback_json = data_dir / "seller_sample_feedback.json"
        if feedback_json.exists():
            with open(feedback_json, "r", encoding="utf-8") as fh:
                self.seller_feedback = json.load(fh)
            logger.info("Loaded seller_sample_feedback.json (%d stores)", len(self.seller_feedback))

        master_csv = data_dir / "powerbi" / "master_unified_report.csv"
        if master_csv.exists():
            self.powerbi_master_df = pd.read_csv(master_csv)
            logger.info("Loaded master_unified_report.csv (%d rows)", len(self.powerbi_master_df))

        pvr_csv = data_dir / "powerbi" / "price_vs_rating_catalog.csv"
        if pvr_csv.exists():
            self.price_vs_rating_df = pd.read_csv(pvr_csv)
            logger.info("Loaded price_vs_rating_catalog.csv (%d rows)", len(self.price_vs_rating_df))

    def require_sentiment_pipeline(self) -> Any:
        if self.sentiment_pipeline is None:
            self._load_sentiment()
        if self.sentiment_pipeline is None:
            raise ServiceUnavailableError("Sentiment pipeline artifact is unavailable.")
        return self.sentiment_pipeline

    def require_recommender(self) -> tuple[Dict[str, Any], pd.DataFrame, Dict[str, int]]:
        if self.recommender_bundle is None or self.products_df is None:
            self._load_recommender()
        if self.recommender_bundle is None or self.products_df is None:
            raise ServiceUnavailableError("Product recommender artifact is unavailable.")
        return self.recommender_bundle, self.products_df, self.asin_to_idx

    def get_seller_catalog_df(self) -> pd.DataFrame:
        if self.seller_catalog_df is None:
            self._load_snapshots()
        return self.seller_catalog_df if self.seller_catalog_df is not None else pd.DataFrame()

    def get_seller_feedback(self) -> Dict[str, Dict[str, List[Dict[str, Any]]]]:
        if self.seller_feedback is None:
            self._load_snapshots()
        return self.seller_feedback if self.seller_feedback is not None else {}

    def get_powerbi_master_df(self) -> pd.DataFrame:
        if self.powerbi_master_df is None:
            self._load_snapshots()
        return self.powerbi_master_df if self.powerbi_master_df is not None else pd.DataFrame()

    def get_price_vs_rating_df(self) -> pd.DataFrame:
        if self.price_vs_rating_df is None:
            self._load_snapshots()
        return self.price_vs_rating_df if self.price_vs_rating_df is not None else pd.DataFrame()

    def get_sentiment_classes(self) -> List[str]:
        if self.sentiment_pipeline is None:
            self._load_sentiment()
        if self.sentiment_pipeline is None:
            return []
        return [str(c) for c in getattr(self.sentiment_pipeline, "classes_", [])]

    def clear(self) -> None:
        self.sentiment_pipeline = None
        self.recommender_bundle = None
        self.products_df = None
        self.asin_to_idx = {}
        self.seller_catalog_df = None
        self.seller_feedback = None
        self.powerbi_master_df = None
        self.price_vs_rating_df = None
