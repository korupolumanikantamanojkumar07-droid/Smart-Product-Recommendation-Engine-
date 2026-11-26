"""Train all 7 recommendation models and persist artifacts with joblib."""

from __future__ import annotations

import time
import joblib
import pandas as pd

from config_loader import load_config, resolve_path
from models.als_model import ALSRecommender
from models.base import build_mappings
from models.collaborative import ItemKNNRecommender, UserKNNRecommender
from models.content_based import ContentBasedRecommender
from models.hybrid import HybridRecommender
from models.ncf import NCFRecommender
from models.popularity import PopularityRecommender


def train_all() -> dict[str, float]:
    """Load processed train/products Parquet, train every model, and save bundle."""
    cfg = load_config()
    processed_dir = resolve_path(cfg["dataset"]["processed_dir"])
    artifacts_dir = resolve_path(cfg["models"]["artifacts_dir"])
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    train_df = pd.read_parquet(processed_dir / "train.parquet")
    products_df = pd.read_parquet(processed_dir / "products.parquet")
    mappings = build_mappings(train_df, products_df)

    m_cfg = cfg["models"]
    timings: dict[str, float] = {}

    t0 = time.perf_counter()
    pop = PopularityRecommender(**m_cfg["popularity"]).fit(train_df, mappings)
    timings["popularity"] = round(time.perf_counter() - t0, 2)

    t0 = time.perf_counter()
    content = ContentBasedRecommender(**m_cfg["content_based"]).fit(mappings)
    timings["content"] = round(time.perf_counter() - t0, 2)

    t0 = time.perf_counter()
    item_knn = ItemKNNRecommender(
        k=m_cfg["knn"]["item_k"], shrinkage=m_cfg["knn"]["shrinkage"]
    ).fit(mappings)
    timings["item_knn"] = round(time.perf_counter() - t0, 2)

    t0 = time.perf_counter()
    user_knn = UserKNNRecommender(
        k=m_cfg["knn"]["user_k"], shrinkage=m_cfg["knn"]["shrinkage"]
    ).fit(mappings)
    timings["user_knn"] = round(time.perf_counter() - t0, 2)

    t0 = time.perf_counter()
    als = ALSRecommender(**m_cfg["als"]).fit(mappings)
    timings["als"] = round(time.perf_counter() - t0, 2)

    t0 = time.perf_counter()
    ncf = NCFRecommender(**m_cfg["ncf"]).fit(mappings)
    timings["ncf"] = round(time.perf_counter() - t0, 2)

    t0 = time.perf_counter()
    hybrid = HybridRecommender(
        popularity=pop,
        content=content,
        item_knn=item_knn,
        als=als,
        mappings=mappings,
        **m_cfg["hybrid"],
    )
    timings["hybrid"] = round(time.perf_counter() - t0, 2)

    bundle = {
        "mappings": mappings,
        "popularity": pop,
        "content": content,
        "item_knn": item_knn,
        "user_knn": user_knn,
        "als": als,
        "ncf": ncf,
        "hybrid": hybrid,
        "timings": timings,
    }
    bundle_path = artifacts_dir / "recommender_bundle.joblib"
    joblib.dump(bundle, bundle_path, compress=3)
    print(f"[train] Saved model bundle to {bundle_path}")
    print(f"[train] Training timings (sec): {timings}")
    return timings


if __name__ == "__main__":
    train_all()
