"""Exploratory Data Analysis (EDA) for Amazon Reviews 2023 (All_Beauty).

Computes sparsity, long-tail distributions, top categories/brands, user activity
buckets, temporal trends, and generates publication-grade PNG charts under data/eda/.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from config_loader import load_config, resolve_path

sns.set_theme(style="whitegrid", palette="viridis")


def run_eda(processed_dir: Path | None = None, eda_dir: Path | None = None) -> dict[str, Any]:
    """Generate EDA summary statistics and visualizations from processed Parquet files."""
    cfg = load_config()
    ds = cfg["dataset"]
    processed_dir = processed_dir or resolve_path(ds["processed_dir"])
    eda_dir = eda_dir or resolve_path(ds["eda_dir"])
    eda_dir.mkdir(parents=True, exist_ok=True)

    interactions = pd.read_parquet(processed_dir / "interactions_all.parquet")
    products = pd.read_parquet(processed_dir / "products.parquet")
    train = pd.read_parquet(processed_dir / "train.parquet")
    test = pd.read_parquet(processed_dir / "test.parquet")

    n_users = interactions["user_id"].nunique()
    n_items = interactions["product_id"].nunique()
    n_inter = len(interactions)
    sparsity = 1.0 - (n_inter / max(1, n_users * n_items))

    user_counts = interactions.groupby("user_id").size()
    item_counts = interactions.groupby("product_id").size()

    # 1. Long-tail distribution (Items & Users)
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    sorted_items = np.sort(item_counts.values)[::-1]
    axes[0].plot(np.arange(1, len(sorted_items) + 1), sorted_items, color="#6366f1", linewidth=2)
    axes[0].fill_between(np.arange(1, len(sorted_items) + 1), sorted_items, alpha=0.18, color="#6366f1")
    axes[0].set_yscale("log")
    axes[0].set_title("Long-Tail Product Popularity (Log Scale)", fontweight="bold")
    axes[0].set_xlabel("Product Rank")
    axes[0].set_ylabel("Interaction Count (log)")

    axes[1].hist(np.clip(user_counts.values, 0, 50), bins=25, color="#ec4899", edgecolor="white", alpha=0.85)
    axes[1].set_title("User Activity Distribution (Clipped at 50)", fontweight="bold")
    axes[1].set_xlabel("Interactions per User")
    axes[1].set_ylabel("Number of Users")
    plt.tight_layout()
    plt.savefig(eda_dir / "long_tail_and_user_activity.png", dpi=150)
    plt.close(fig)

    # 2. Top Categories & Rating / Implicit Weight Distribution
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    top_cats = products["category"].value_counts().head(10)
    sns.barplot(x=top_cats.values, y=top_cats.index, ax=axes[0], hue=top_cats.index, palette="magma", legend=False)
    axes[0].set_title("Top 10 Product Sub-Categories", fontweight="bold")
    axes[0].set_xlabel("Catalog Item Count")
    axes[0].set_ylabel("")

    rating_counts = interactions["rating"].value_counts().sort_index()
    sns.barplot(x=rating_counts.index.astype(str), y=rating_counts.values, ax=axes[1], hue=rating_counts.index.astype(str), palette="crest", legend=False)
    axes[1].set_title("Explicit Rating Distribution (Before Implicit Mapping)", fontweight="bold")
    axes[1].set_xlabel("Star Rating")
    axes[1].set_ylabel("Review Count")
    plt.tight_layout()
    plt.savefig(eda_dir / "categories_and_ratings.png", dpi=150)
    plt.close(fig)

    # 3. Price Distribution & Temporal Activity
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    valid_prices = products["price"].clip(0, 25000)
    axes[0].hist(valid_prices, bins=30, color="#14b8a6", edgecolor="white", alpha=0.85)
    axes[0].set_title("Product Price Distribution (INR ₹, Clipped at ₹25,000)", fontweight="bold")
    axes[0].set_xlabel("Price (₹)")
    axes[0].set_ylabel("Number of Products")

    ts_dt = pd.to_datetime(interactions["timestamp"], unit="s", utc=True)
    yearly = ts_dt.dt.year.value_counts().sort_index()
    axes[1].plot(yearly.index, yearly.values, marker="o", color="#f59e0b", linewidth=2.2)
    axes[1].fill_between(yearly.index, yearly.values, alpha=0.15, color="#f59e0b")
    axes[1].set_title("Interactions Over Time (Yearly)", fontweight="bold")
    axes[1].set_xlabel("Year")
    axes[1].set_ylabel("Interaction Count")
    plt.tight_layout()
    plt.savefig(eda_dir / "price_and_temporal_trends.png", dpi=150)
    plt.close(fig)

    summary = {
        "n_users": int(n_users),
        "n_items": int(n_items),
        "n_interactions": int(n_inter),
        "n_catalog_products": int(len(products)),
        "train_interactions": int(len(train)),
        "test_interactions": int(len(test)),
        "sparsity_pct": round(sparsity * 100.0, 4),
        "avg_interactions_per_user": round(float(user_counts.mean()), 2),
        "median_interactions_per_user": float(user_counts.median()),
        "avg_interactions_per_item": round(float(item_counts.mean()), 2),
        "median_interactions_per_item": float(item_counts.median()),
        "top_20_pct_items_share_pct": round(
            float(sorted_items[: max(1, len(sorted_items) // 5)].sum() / sorted_items.sum() * 100.0), 2
        ),
        "avg_price": round(float(products["price"].mean()), 2),
        "median_price": round(float(products["price"].median()), 2),
        "missing_raw_price_pct": round(float(products["price_imputed"].mean() * 100.0), 2),
        "top_categories": {str(k): int(v) for k, v in top_cats.items()},
        "rating_distribution": {str(k): int(v) for k, v in rating_counts.items()},
    }

    with (eda_dir / "eda_summary.json").open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print(f"[eda] Saved EDA charts & summary to {eda_dir}")
    print(f"[eda] Users={n_users:,}, Items={n_items:,}, Interactions={n_inter:,}, Sparsity={sparsity*100:.3f}%")
    return summary


if __name__ == "__main__":
    run_eda()
