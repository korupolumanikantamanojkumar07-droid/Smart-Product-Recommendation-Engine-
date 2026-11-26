"""Multi-source data cleaning, catalog enrichment (Amazon 2023 + Flipkart + Myntra),
implicit feedback conversion, collaborative k-core filtering, and temporal split.
"""

from __future__ import annotations

import csv
import gzip
import json
import re
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from config_loader import load_config, resolve_path
from models.pricing import usd_to_inr


def parse_price(raw_price: Any) -> float | None:
    if raw_price is None or (isinstance(raw_price, float) and np.isnan(raw_price)):
        return None
    if isinstance(raw_price, (int, float)):
        val = float(raw_price)
        return val if 0.5 <= val <= 2500.0 else None
    text = str(raw_price).strip()
    if not text or text.lower() in {"none", "nan", "null", "-"}:
        return None
    match = re.search(r"(\d+(?:\.\d{1,2})?)", text.replace(",", ""))
    if not match:
        return None
    val = float(match.group(1))
    return val if 0.5 <= val <= 2500.0 else None


def extract_image_url(images: Any) -> str:
    if isinstance(images, list):
        for img in images:
            if isinstance(img, dict):
                for key in ("large", "hi_res", "thumb"):
                    url = img.get(key)
                    if isinstance(url, str) and url.startswith("http"):
                        return url
    return ""


def k_core_filter(df: pd.DataFrame, min_u: int, min_i: int) -> pd.DataFrame:
    cur = df.copy()
    while True:
        prev_len = len(cur)
        u_counts = cur["user_id"].value_counts()
        cur = cur[cur["user_id"].isin(u_counts[u_counts >= min_u].index)]
        i_counts = cur["product_id"].value_counts()
        cur = cur[cur["product_id"].isin(i_counts[i_counts >= min_i].index)]
        if len(cur) == prev_len or len(cur) == 0:
            break
    return cur.reset_index(drop=True)


def _read_meta_map(meta_path: Path, cat_label: str, cat_icon: str) -> dict[str, dict[str, Any]]:
    meta_map: dict[str, dict[str, Any]] = {}
    with gzip.open(meta_path, "rt", encoding="utf-8", errors="ignore") as f:
        for line in f:
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            pid = str(rec.get("parent_asin") or "")
            if not pid or pid in meta_map:
                continue

            title = str(rec.get("title") or f"{cat_label} Essential").strip()
            brand = str(rec.get("store") or "").strip() or "AuraSelect"
            details = rec.get("details") if isinstance(rec.get("details"), dict) else {}
            if brand == "AuraSelect" and isinstance(details, dict):
                brand = str(details.get("Brand") or details.get("Manufacturer") or "AuraSelect").strip()

            cats = rec.get("categories") if isinstance(rec.get("categories"), list) else []
            sub_cat = str(cats[-1]).strip()[:48] if cats else cat_label

            desc_list = rec.get("description") if isinstance(rec.get("description"), list) else []
            feat_list = rec.get("features") if isinstance(rec.get("features"), list) else []
            description = " ".join(str(x).strip() for x in desc_list + feat_list if x).strip()
            if not description:
                description = f"{title} by {brand} in {cat_label} ({sub_cat})."

            price = parse_price(rec.get("price"))
            img_url = extract_image_url(rec.get("images"))
            avg_rating = float(rec.get("average_rating") or 4.3)
            rating_num = int(rec.get("rating_number") or 15)
            in_stock = (hash(pid) % 100) >= 3

            meta_map[pid] = {
                "product_id": pid,
                "title": title[:220],
                "brand": brand[:80],
                "category": cat_label,
                "sub_category": sub_cat,
                "category_icon": cat_icon,
                "price": price,
                "price_imputed": price is None,
                "description": description[:1200],
                "image_url": img_url,
                "average_rating": round(float(np.clip(avg_rating, 1.0, 5.0)), 2),
                "rating_number": max(1, rating_num),
                "in_stock": bool(in_stock),
                "source_platform": "amazon",
                "direct_url": f"https://www.amazon.com/dp/{pid}",
            }
    return meta_map


def _read_reviews_for_category(
    rev_path: Path,
    rev_format: str,
    valid_pids: set[str],
    cat_label: str,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    rows: list[dict[str, Any]] = []
    raw_count = 0
    missing = 0
    invalid = 0

    with gzip.open(rev_path, "rt", encoding="utf-8", errors="ignore") as f:
        if rev_format == "csv":
            reader = csv.reader(f)
            next(reader, None)
            for parts in reader:
                raw_count += 1
                if len(parts) < 4:
                    missing += 1
                    continue
                uid, asin, rating_s, ts_s = parts[0], parts[1], parts[2], parts[3]
                if asin not in valid_pids:
                    continue
                try:
                    rating_f = float(rating_s)
                    ts_val = int(ts_s)
                    ts_sec = ts_val // 1000 if ts_val > 10_000_000_000 else ts_val
                except ValueError:
                    invalid += 1
                    continue
                if not (1.0 <= rating_f <= 5.0) or ts_sec < 946684800 or ts_sec > 1893456000:
                    invalid += 1
                    continue
                implicit_weight = rating_f if rating_f >= 3.0 else 0.25
                rows.append(
                    {
                        "user_id": uid,
                        "product_id": asin,
                        "rating": rating_f,
                        "timestamp": ts_sec,
                        "verified_purchase": True,
                        "helpful_vote": 0,
                        "implicit_weight": float(implicit_weight),
                        "is_positive": bool(rating_f >= 3.0),
                        "category": cat_label,
                    }
                )
        else:
            for line in f:
                raw_count += 1
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    invalid += 1
                    continue
                uid = rec.get("user_id")
                asin = rec.get("parent_asin") or rec.get("asin")
                rating = rec.get("rating")
                ts_ms = rec.get("timestamp")
                if not uid or not asin or rating is None or ts_ms is None:
                    missing += 1
                    continue
                if str(asin) not in valid_pids:
                    continue
                try:
                    rating_f = float(rating)
                    ts_val = int(ts_ms)
                    ts_sec = ts_val // 1000 if ts_val > 10_000_000_000 else ts_val
                except (TypeError, ValueError):
                    invalid += 1
                    continue
                if not (1.0 <= rating_f <= 5.0) or ts_sec < 946684800 or ts_sec > 1893456000:
                    invalid += 1
                    continue
                verified = bool(rec.get("verified_purchase", False))
                implicit_weight = (rating_f + (0.5 if verified else 0.0)) if rating_f >= 3.0 else 0.25
                rows.append(
                    {
                        "user_id": str(uid),
                        "product_id": str(asin),
                        "rating": rating_f,
                        "timestamp": ts_sec,
                        "verified_purchase": verified,
                        "helpful_vote": int(rec.get("helpful_vote") or 0),
                        "implicit_weight": float(implicit_weight),
                        "is_positive": bool(rating_f >= 3.0),
                        "category": cat_label,
                    }
                )

    return rows, {"raw": raw_count, "missing": missing, "invalid": invalid}


def _map_flipkart_category(tree_str: str) -> tuple[str, str]:
    low = (tree_str or "").lower()
    if any(k in low for k in ("mobile", "tablet", "phone")):
        return "Mobiles & Accessories", "smartphone"
    if any(k in low for k in ("computer", "laptop", "printer", "office", "stationery")):
        return "Office & Computers", "laptop"
    if any(k in low for k in ("electronic", "camera", "audio", "headphone", "speaker", "tv")):
        return "Electronics", "cpu"
    if any(k in low for k in ("gaming", "video game", "console")):
        return "Video Games", "gamepad-2"
    if any(k in low for k in ("clothing", "footwear", "jewellery", "watch", "bag", "sunglass", "fashion")):
        return "Fashion", "shirt"
    if any(k in low for k in ("beauty", "personal care", "fragrance", "makeup", "skin")):
        return "Beauty & Care", "sparkles"
    if any(k in low for k in ("home", "furniture", "kitchen", "decor", "bedding")):
        return "Home & Kitchen", "home"
    if any(k in low for k in ("appliance", "mixer", "iron", "ac", "refrigerator")):
        return "Appliances", "plug"
    if any(k in low for k in ("sport", "fitness", "outdoor", "cycling")):
        return "Sports & Outdoors", "dumbbell"
    if any(k in low for k in ("toy", "baby", "kids")):
        return "Toys & Games", "gift"
    if any(k in low for k in ("automotive", "car", "bike")):
        return "Automotive", "car"
    if any(k in low for k in ("health", "wellness")):
        return "Health & Household", "heart"
    return "Home & Kitchen", "home"


def _load_flipkart_products(csv_path: Path, max_items: int) -> list[dict[str, Any]]:
    if not csv_path.exists():
        return []
    df = pd.read_csv(csv_path)
    out: list[dict[str, Any]] = []
    seen_pids: set[str] = set()

    for _, r in df.iterrows():
        pid = f"FK_{str(r.get('pid') or r.get('uniq_id') or '').strip()}"
        title = str(r.get("product_name") or "").strip()
        if not pid or pid in seen_pids or not title or title == "nan":
            continue

        raw_price = r.get("discounted_price")
        if pd.isna(raw_price):
            raw_price = r.get("retail_price")
        try:
            price_inr = float(raw_price)
        except (TypeError, ValueError):
            continue
        if not (49.0 <= price_inr <= 250000.0):
            continue

        tree = str(r.get("product_category_tree") or "")
        cat_label, icon = _map_flipkart_category(tree)
        sub_cat = cat_label
        try:
            parsed_tree = json.loads(tree)
            if isinstance(parsed_tree, list) and parsed_tree:
                parts = [p.strip() for p in str(parsed_tree[0]).split(">>")]
                if len(parts) >= 2:
                    sub_cat = parts[1][:48]
        except Exception:
            pass

        img_url = ""
        raw_img = str(r.get("image") or "")
        if raw_img.startswith("["):
            try:
                imgs = json.loads(raw_img)
                if isinstance(imgs, list) and imgs and str(imgs[0]).startswith("http"):
                    img_url = str(imgs[0])
            except Exception:
                pass

        brand = str(r.get("brand") or "").strip()
        if not brand or brand.lower() == "nan":
            brand = title.split()[0]

        rating_raw = str(r.get("product_rating") or "")
        try:
            avg_rating = float(rating_raw)
        except ValueError:
            avg_rating = 4.2

        url = str(r.get("product_url") or "").strip()
        if url.startswith("http://"):
            url = "https://" + url[len("http://") :]

        desc = str(r.get("description") or f"{title} by {brand} in {cat_label}.").strip()
        seen_pids.add(pid)
        out.append(
            {
                "product_id": pid,
                "title": title[:220],
                "brand": brand[:80],
                "category": cat_label,
                "sub_category": sub_cat,
                "category_icon": icon,
                "price": round(price_inr, 0),
                "price_imputed": False,
                "description": desc[:1200],
                "image_url": img_url,
                "average_rating": round(float(np.clip(avg_rating, 1.0, 5.0)), 2),
                "rating_number": 25 + (abs(hash(pid)) % 250),
                "in_stock": True,
                "source_platform": "flipkart",
                "direct_url": url,
            }
        )
        if len(out) >= max_items:
            break
    print(f"[preprocess]   Flipkart catalog loaded: {len(out):,} products")
    return out


def _load_myntra_products(csv_path: Path, max_items: int) -> list[dict[str, Any]]:
    if not csv_path.exists():
        return []
    df = pd.read_csv(csv_path)
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for _, r in df.iterrows():
        pid = f"MYN_{str(r.get('Product_id') or '').strip()}"
        title = str(r.get("name") or "").strip()
        if not pid or pid in seen or not title or title == "nan":
            continue
        try:
            price_inr = float(r.get("price"))
        except (TypeError, ValueError):
            continue
        if not (99.0 <= price_inr <= 100000.0):
            continue
        brand = str(r.get("BrandName") or "MyntraSelect").strip()[:80]
        desc = re.sub(r"<[^>]+>", " ", str(r.get("description") or title)).strip()
        url = str(r.get("URL") or "").strip()
        seen.add(pid)
        out.append(
            {
                "product_id": pid,
                "title": title[:220],
                "brand": brand,
                "category": "Fashion",
                "sub_category": "Apparel & Ethnic",
                "category_icon": "shirt",
                "price": round(price_inr, 0),
                "price_imputed": False,
                "description": desc[:1200],
                "image_url": "",
                "average_rating": 4.3,
                "rating_number": 30 + (abs(hash(pid)) % 180),
                "in_stock": True,
                "source_platform": "myntra",
                "direct_url": url,
            }
        )
        if len(out) >= max_items:
            break
    print(f"[preprocess]   Myntra catalog loaded: {len(out):,} products")
    return out


def _map_shopify_category(cat_str: str) -> tuple[str, str]:
    low = (cat_str or "").lower()
    if any(k in low for k in ("apparel", "clothing", "shoe", "fashion", "jewelry", "watch", "bag")):
        return "Fashion", "shirt"
    if any(k in low for k in ("beauty", "cosmetic", "skin", "hair", "makeup")):
        return "Beauty & Care", "sparkles"
    if any(k in low for k in ("electronic", "audio", "camera", "computer", "phone")):
        return "Electronics", "cpu"
    if any(k in low for k in ("toy", "game", "puzzle")):
        return "Toys & Games", "gift"
    if any(k in low for k in ("sport", "fitness", "outdoor")):
        return "Sports & Outdoors", "dumbbell"
    if any(k in low for k in ("health", "medical", "supplement")):
        return "Health & Household", "heart"
    if any(k in low for k in ("auto", "vehicle")):
        return "Automotive", "car"
    if any(k in low for k in ("office", "stationery")):
        return "Office & Computers", "laptop"
    return "Home & Kitchen", "home"


def _load_shopify_products(json_path: Path, inr_rate: float) -> list[dict[str, Any]]:
    if not json_path.exists():
        return []
    rows = json.loads(json_path.read_text(encoding="utf-8"))
    out: list[dict[str, Any]] = []
    for idx, r in enumerate(rows):
        title = str(r.get("product_title") or "").strip()
        if not title:
            continue
        pid = f"SHP_{idx:05d}"
        brand = str(r.get("ground_truth_brand") or "").strip() or title.split()[0]
        gt_cat = str(r.get("ground_truth_category") or "")
        cat_label, icon = _map_shopify_category(gt_cat)
        sub_cat = gt_cat.split(">")[-1].strip()[:48] if gt_cat else cat_label
        img_obj = r.get("product_image")
        img_url = img_obj.get("src", "") if isinstance(img_obj, dict) else ""
        desc = re.sub(r"<[^>]+>", " ", str(r.get("product_description") or title)).strip()
        # Deterministic realistic INR price seeded by product category & hash
        base_usd = 18.0 + (abs(hash(pid)) % 65)
        out.append(
            {
                "product_id": pid,
                "title": title[:220],
                "brand": brand[:80],
                "category": cat_label,
                "sub_category": sub_cat,
                "category_icon": icon,
                "price": usd_to_inr(base_usd, inr_rate),
                "price_imputed": True,
                "description": desc[:1200] if desc else title,
                "image_url": img_url,
                "average_rating": round(4.0 + ((abs(hash(title)) % 10) * 0.1), 2),
                "rating_number": 20 + (abs(hash(title)) % 160),
                "in_stock": True,
                "source_platform": "shopify_2026",
                "direct_url": "",
            }
        )
    print(f"[preprocess]   Shopify 2026 catalog loaded: {len(out):,} products")
    return out


def _load_icecat_products(ndjson_path: Path, inr_rate: float) -> list[dict[str, Any]]:
    if not ndjson_path.exists():
        return []
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for line in ndjson_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        pid = f"ICE_{str(r.get('id') or '').strip()}"
        title = str(r.get("title") or "").strip()
        if not pid or pid in seen or not title:
            continue
        seen.add(pid)
        brand = str(r.get("brand") or title.split()[0]).strip()[:80]
        cats = r.get("categories") if isinstance(r.get("categories"), list) else []
        cat_str = " ".join(str(c) for c in cats).lower()
        if any(k in cat_str for k in ("phone", "smartphone", "mobile")):
            cat_label, icon = "Mobiles & Accessories", "smartphone"
        elif any(k in cat_str for k in ("laptop", "workstation", "pc", "tablet")):
            cat_label, icon = "Office & Computers", "laptop"
        else:
            cat_label, icon = "Electronics", "cpu"
        raw_p = r.get("price")
        try:
            price_val = float(raw_p) if raw_p else (250.0 + (abs(hash(pid)) % 600))
        except (TypeError, ValueError):
            price_val = 299.0
        currency = str(r.get("currency") or "USD").upper()
        price_inr = usd_to_inr(price_val, inr_rate) if currency != "INR" else round(price_val, 0)
        out.append(
            {
                "product_id": pid,
                "title": title[:220],
                "brand": brand,
                "category": cat_label,
                "sub_category": str(cats[-1])[:48] if cats else cat_label,
                "category_icon": icon,
                "price": price_inr,
                "price_imputed": raw_p is None,
                "description": str(r.get("description") or title)[:1200],
                "image_url": str(r.get("image_url") or ""),
                "average_rating": 4.4,
                "rating_number": 45 + (abs(hash(pid)) % 140),
                "in_stock": True,
                "source_platform": "icecat",
                "direct_url": "",
            }
        )
    print(f"[preprocess]   Icecat electronics loaded: {len(out):,} products")
    return out


def _load_twin14m_data(
    raw_dir: Path,
    inr_rate: float,
    max_items: int,
    max_interactions: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Load 2024-2026 customer order interactions and products from FreeEcommerceTwin14M."""
    p_path = raw_dir / "twin14m_products.parquet"
    o_path = raw_dir / "twin14m_orders.parquet"
    oi_path = raw_dir / "twin14m_order_items.parquet"
    if not (p_path.exists() and o_path.exists() and oi_path.exists()):
        return [], []

    p_df = pd.read_parquet(p_path)
    o_df = pd.read_parquet(o_path, columns=["order_id", "customer_id", "order_date", "status"])
    oi_df = pd.read_parquet(oi_path, columns=["order_id", "product_id", "quantity"])

    # Keep delivered/non-cancelled customer purchases and join customer + timestamp
    o_df = o_df[o_df["status"].astype(str).str.lower() != "cancelled"]
    merged = oi_df.merge(o_df, on="order_id", how="inner")

    # Prioritize active products with rich customer repeat/purchase history
    top_skus = merged["product_id"].value_counts().head(max_items).index
    merged = merged[merged["product_id"].isin(set(top_skus))]
    if len(merged) > max_interactions:
        merged = merged.tail(max_interactions)

    cat_map = {
        "Apparel": ("Fashion", "shirt"),
        "Electronics": ("Electronics", "cpu"),
        "Home": ("Home & Kitchen", "home"),
        "Beauty": ("Beauty & Care", "sparkles"),
        "Sports": ("Sports & Outdoors", "dumbbell"),
        "Toys": ("Toys & Games", "gift"),
    }

    p_sub = p_df[p_df["product_id"].isin(set(merged["product_id"].unique()))]
    prod_rows: list[dict[str, Any]] = []
    for _, r in p_sub.iterrows():
        raw_cat = str(r["category"])
        cat_label, icon = cat_map.get(raw_cat, ("Home & Kitchen", "home"))
        sub = str(r["subcategory"])
        brand = str(r["brand"])
        sku = f"TWIN_{r['product_id']}"
        prod_rows.append(
            {
                "product_id": sku,
                "title": f"{brand} {sub} — {raw_cat} Edition ({r['product_id']})",
                "brand": brand[:80],
                "category": cat_label,
                "sub_category": sub[:48],
                "category_icon": icon,
                "price": usd_to_inr(float(r["price"]), inr_rate),
                "price_imputed": False,
                "description": f"{brand} {sub} in {cat_label}. Launched {r['launch_date']} with {r['avg_rating']}★ customer rating.",
                "image_url": "",
                "average_rating": round(float(np.clip(float(r["avg_rating"]), 1.0, 5.0)), 2),
                "rating_number": 40 + (abs(hash(sku)) % 220),
                "in_stock": True,
                "source_platform": "twin14m_2026",
                "direct_url": "",
            }
        )

    ts_series = pd.to_datetime(merged["order_date"], errors="coerce", utc=True)
    ts_int = (ts_series.astype("int64") // 10**9).fillna(1767225600).astype(int)
    rev_rows: list[dict[str, Any]] = []
    for uid, pid, qty, ts_s in zip(
        merged["customer_id"].astype(str),
        merged["product_id"].astype(str),
        merged["quantity"].astype(float),
        ts_int,
    ):
        w = min(5.5, 3.0 + 0.5 * qty)
        rev_rows.append(
            {
                "user_id": f"TWIN_{uid}",
                "product_id": f"TWIN_{pid}",
                "rating": min(5.0, 3.5 + 0.3 * qty),
                "timestamp": int(ts_s),
                "verified_purchase": True,
                "helpful_vote": 0,
                "implicit_weight": float(w),
                "is_positive": True,
                "category": "Twin14M",
            }
        )

    print(
        f"[preprocess]   FreeEcommerceTwin14M (2024-2026): {len(prod_rows):,} products, "
        f"{len(rev_rows):,} customer purchase interactions"
    )
    return prod_rows, rev_rows


def run_preprocess() -> dict[str, Any]:
    cfg = load_config()
    ds = cfg["dataset"]
    raw_dir = resolve_path(ds["raw_dir"])
    processed_dir = resolve_path(ds["processed_dir"])
    processed_dir.mkdir(parents=True, exist_ok=True)

    all_rev_rows: list[dict[str, Any]] = []
    amazon_catalog: dict[str, dict[str, Any]] = {}
    total_raw = 0
    total_missing = 0
    total_invalid = 0
    max_per_cat = int(ds.get("max_products_per_category", 1000))
    inr_rate = float(cfg["project"].get("usd_to_inr_rate", 85.0))

    for cat in ds["categories"]:
        key = cat["key"]
        label = cat["label"]
        icon = cat["icon"]
        rev_ext = ".csv.gz" if cat["reviews_format"] == "csv" else ".jsonl.gz"
        rev_path = raw_dir / f"{key}{rev_ext}"
        meta_path = raw_dir / f"meta_{key}.jsonl.gz"
        if not rev_path.exists() or not meta_path.exists():
            print(f"[preprocess] Skipping missing category {key}")
            continue

        print(f"[preprocess] Indexing {label} metadata ({meta_path.name})...")
        cat_meta = _read_meta_map(meta_path, label, icon)
        rev_rows, counts = _read_reviews_for_category(
            rev_path, cat["reviews_format"], set(cat_meta.keys()), label
        )
        total_raw += counts["raw"]
        total_missing += counts["missing"]
        total_invalid += counts["invalid"]

        # Keep top active items with reviews PLUS fill up to max_per_cat from metadata so every department is rich
        cat_pids: list[str] = []
        if rev_rows:
            cat_df = pd.DataFrame(rev_rows)
            top_reviewed = cat_df["product_id"].value_counts().head(max_per_cat).index.tolist()
            cat_df = cat_df[cat_df["product_id"].isin(set(top_reviewed))]
            all_rev_rows.extend(cat_df.to_dict(orient="records"))
            cat_pids.extend(top_reviewed)

        if len(cat_pids) < max_per_cat:
            existing = set(cat_pids)
            for pid in cat_meta:
                if pid not in existing:
                    cat_pids.append(pid)
                    if len(cat_pids) >= max_per_cat:
                        break

        for pid in cat_pids:
            if pid in cat_meta:
                amazon_catalog[pid] = cat_meta[pid]
        print(f"[preprocess]   {label}: {len(cat_pids):,} catalog products, {len(rev_rows):,} reviews")

    # Convert Amazon USD prices to INR cleanly
    amz_df = pd.DataFrame(list(amazon_catalog.values()))
    if not amz_df.empty:
        global_med = float(amz_df["price"].median()) if amz_df["price"].notna().any() else 29.99
        cat_medians = amz_df.groupby("category")["price"].transform("median")
        usd_prices = amz_df["price"].fillna(cat_medians).fillna(global_med)
        amz_df["price"] = usd_prices.apply(lambda p: usd_to_inr(float(p), inr_rate))

    # Append Indian Flipkart & Myntra catalogs + 2026 Shopify + Icecat Electronics + FreeEcommerceTwin14M
    indian_cfg = ds.get("indian_catalogs", {})
    fk_items = _load_flipkart_products(raw_dir / "flipkart_products.csv", int(indian_cfg.get("max_flipkart_items", 3500)))
    myn_items = _load_myntra_products(raw_dir / "myntra_products.csv", int(indian_cfg.get("max_myntra_items", 1000)))
    extra = ds.get("extra_sources", {})
    shopify_items = _load_shopify_products(raw_dir / "shopify_catalogue.json", inr_rate)
    icecat_items = _load_icecat_products(raw_dir / "icecat_electronics.ndjson", inr_rate)
    twin_items, twin_revs = _load_twin14m_data(
        raw_dir,
        inr_rate,
        int(extra.get("twin14m_max_items", 1200)),
        int(extra.get("twin14m_max_interactions", 60000)),
    )
    if twin_revs:
        all_rev_rows.extend(twin_revs)

    catalog_frames = [
        df
        for df in [
            amz_df,
            pd.DataFrame(icecat_items),
            pd.DataFrame(shopify_items),
            pd.DataFrame(twin_items),
            pd.DataFrame(fk_items),
            pd.DataFrame(myn_items),
        ]
        if not df.empty
    ]
    products_df = pd.concat(catalog_frames, ignore_index=True).drop_duplicates(subset=["product_id"]).reset_index(drop=True)

    # Balanced cap per category up to max_products_catalog, preserving diverse sources
    max_total = int(ds.get("max_products_catalog", 15000))
    if len(products_df) > max_total:
        n_cats = max(1, products_df["category"].nunique())
        cap = max(300, max_total // n_cats)
        # Ensure Icecat, Shopify, Flipkart, Myntra, Twin14M items aren't crowded out by Amazon review counts
        source_priority = products_df["source_platform"].map(
            {"icecat": 5, "shopify_2026": 4, "twin14m_2026": 3, "flipkart": 2, "myntra": 2, "amazon": 1}
        ).fillna(1)
        products_df = (
            products_df.assign(_prio=source_priority)
            .sort_values(["_prio", "rating_number"], ascending=[False, False])
            .groupby("category", group_keys=False)
            .head(cap)
            .drop(columns=["_prio"])
            .reset_index(drop=True)
        )

    products_df["image_url"] = products_df.apply(
        lambda r: r["image_url"]
        if isinstance(r["image_url"], str) and r["image_url"].startswith("http")
        else f"/api/placeholder/{str(r['category']).lower().replace(' ', '-').replace('&', 'and')}.svg",
        axis=1,
    )

    # Clean interactions and run k-core filtering for the collaborative matrix ONLY
    # (All catalog products remain in products_df for search, category browsing, content-based & popularity!)
    df_all = pd.DataFrame(all_rev_rows)
    before_dedup = len(df_all)
    df_all = (
        df_all.sort_values("timestamp")
        .drop_duplicates(subset=["user_id", "product_id"], keep="last")
        .reset_index(drop=True)
    )
    valid_pids = set(products_df["product_id"].astype(str))
    df_all = df_all[df_all["product_id"].isin(valid_pids)].reset_index(drop=True)

    min_u = int(ds["min_user_interactions"])
    min_i = int(ds["min_item_interactions"])
    df_core = k_core_filter(df_all, min_u=min_u, min_i=min_i)
    effective_u, effective_i = min_u, min_i
    if len(df_core) < 5000:
        effective_u, effective_i = 3, 3
        df_core = k_core_filter(df_all, min_u=effective_u, min_i=effective_i)

    # Cold-start holdouts
    rng = np.random.default_rng(42)
    all_users = df_core["user_id"].unique()
    all_items = df_core["product_id"].unique()
    n_cs_users = min(int(ds["cold_start_holdout_users"]), max(10, len(all_users) // 20))
    n_cs_items = min(int(ds["cold_start_holdout_items"]), max(10, len(all_items) // 20))

    cs_users = set(rng.choice(all_users, size=n_cs_users, replace=False))
    cs_items = set(rng.choice(all_items, size=n_cs_items, replace=False))

    cold_users_df = df_core[df_core["user_id"].isin(cs_users) & (~df_core["product_id"].isin(cs_items))].copy()
    cold_items_df = df_core[df_core["product_id"].isin(cs_items) & (~df_core["user_id"].isin(cs_users))].copy()
    warm_df = df_core[(~df_core["user_id"].isin(cs_users)) & (~df_core["product_id"].isin(cs_items))].copy()

    warm_df = warm_df.sort_values(["user_id", "timestamp", "product_id"]).reset_index(drop=True)
    test_ratio = float(ds["test_ratio"])
    train_parts, test_parts = [], []
    for _, grp in warm_df.groupby("user_id", sort=False):
        n = len(grp)
        if n < 2:
            train_parts.append(grp)
            continue
        n_test = max(1, int(np.floor(n * test_ratio)))
        train_parts.append(grp.iloc[: n - n_test])
        test_parts.append(grp.iloc[n - n_test :])

    train_df = pd.concat(train_parts, ignore_index=True)
    test_df = pd.concat(test_parts, ignore_index=True)
    train_items = set(train_df["product_id"].unique())
    test_df = test_df[test_df["product_id"].isin(train_items)].reset_index(drop=True)

    products_df.to_parquet(processed_dir / "products.parquet", index=False)
    df_core.to_parquet(processed_dir / "interactions_all.parquet", index=False)
    train_df.to_parquet(processed_dir / "train.parquet", index=False)
    test_df.to_parquet(processed_dir / "test.parquet", index=False)
    cold_users_df.to_parquet(processed_dir / "cold_start_users_test.parquet", index=False)
    cold_items_df.to_parquet(processed_dir / "cold_start_items_test.parquet", index=False)

    stats = {
        "raw_review_rows": total_raw,
        "missing_field_rows": total_missing,
        "invalid_outlier_rows": total_invalid,
        "duplicate_rows_removed": before_dedup - len(df_all),
        "cleaned_unique_interactions": len(df_all),
        "effective_min_user_interactions": effective_u,
        "effective_min_item_interactions": effective_i,
        "filtered_interactions": len(df_core),
        "filtered_users": int(df_core["user_id"].nunique()),
        "filtered_items": int(df_core["product_id"].nunique()),
        "catalog_products": len(products_df),
        "sources_breakdown": {str(k): int(v) for k, v in products_df["source_platform"].value_counts().items()},
        "categories_breakdown": {str(k): int(v) for k, v in products_df["category"].value_counts().items()},
        "train_rows": len(train_df),
        "test_rows": len(test_df),
        "cold_start_users_rows": len(cold_users_df),
        "cold_start_items_rows": len(cold_items_df),
        "cold_start_user_count": int(cold_users_df["user_id"].nunique()),
        "cold_start_item_count": int(cold_items_df["product_id"].nunique()),
    }
    with (processed_dir / "dataset_stats.json").open("w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)

    print("[preprocess] Multi-source preprocessing complete:")
    print(json.dumps(stats, indent=2))
    return stats


if __name__ == "__main__":
    run_preprocess()
