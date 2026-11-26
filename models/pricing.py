"""Indian Rupee (INR) pricing and category-accurate marketplace comparison helpers."""

from __future__ import annotations

import hashlib
import re
from typing import Any
from urllib.parse import quote_plus

PLATFORMS: dict[str, dict[str, Any]] = {
    "amazon": {
        "id": "amazon",
        "name": "Amazon India",
        "badge": "Verified Store",
        "color": "#FF9900",
        "delivery": "1-2 days · Prime Eligible",
    },
    "flipkart": {
        "id": "flipkart",
        "name": "Flipkart",
        "badge": "Assured",
        "color": "#2874F0",
        "delivery": "2-3 days · Open Box Delivery",
    },
    "myntra": {
        "id": "myntra",
        "name": "Myntra",
        "badge": "Style Pick",
        "color": "#FF3F6C",
        "delivery": "2-4 days · Easy Returns",
    },
    "ajio": {
        "id": "ajio",
        "name": "AJIO",
        "badge": "Curated",
        "color": "#2C4152",
        "delivery": "3-5 days · Free Delivery",
    },
    "meesho": {
        "id": "meesho",
        "name": "Meesho",
        "badge": "Value Deal",
        "color": "#9F2089",
        "delivery": "4-6 days · Value Shipping",
    },
}

# Only list platforms that actually carry each product category
CATEGORY_PLATFORMS: dict[str, list[str]] = {
    "Electronics": ["amazon", "flipkart"],
    "Mobiles & Accessories": ["amazon", "flipkart"],
    "Office & Computers": ["amazon", "flipkart"],
    "Video Games": ["amazon", "flipkart"],
    "Appliances": ["amazon", "flipkart"],
    "Audio & Instruments": ["amazon", "flipkart"],
    "Automotive": ["amazon", "flipkart"],
    "Toys & Games": ["amazon", "flipkart", "meesho"],
    "Sports & Outdoors": ["amazon", "flipkart", "meesho"],
    "Home & Kitchen": ["amazon", "flipkart", "meesho"],
    "Health & Household": ["amazon", "flipkart", "meesho"],
    "Fashion": ["amazon", "flipkart", "myntra", "ajio", "meesho"],
    "Beauty & Care": ["amazon", "flipkart", "myntra", "ajio", "meesho"],
}


def eligible_platforms_for_category(category: str) -> list[str]:
    """Return platform IDs where this product category is genuinely available."""
    if category in CATEGORY_PLATFORMS:
        return CATEGORY_PLATFORMS[category]
    cat_low = (category or "").lower()
    if any(k in cat_low for k in ("fashion", "cloth", "shoe", "apparel", "beauty", "skin", "hair")):
        return ["amazon", "flipkart", "myntra", "ajio", "meesho"]
    if any(k in cat_low for k in ("home", "kitchen", "sport", "fitness")):
        return ["amazon", "flipkart", "meesho"]
    return ["amazon", "flipkart"]


def usd_to_inr(usd_price: float, rate: float = 85.0) -> float:
    """Convert USD catalog price into realistic Indian retail pricing (ending in 9 or 99)."""
    raw = max(1.0, float(usd_price)) * rate
    rounded = int(round(raw / 10.0) * 10)
    if rounded >= 100:
        rounded = max(99, rounded - 1)
    else:
        rounded = max(49, rounded - 1)
    return float(rounded)


def _deterministic_factor(seed_text: str, low: float, high: float) -> float:
    digest = hashlib.sha256(seed_text.encode("utf-8")).digest()
    val = int.from_bytes(digest[:4], "big") / float(0xFFFFFFFF)
    return low + val * (high - low)


def _platform_url(platform_id: str, product_id: str, title: str, brand: str = "") -> str:
    clean_title = re.sub(r"[^a-zA-Z0-9\s\-\.]", " ", title).strip()
    words = clean_title.split()
    if brand and brand.lower() not in {"auraselect", "generic", "other"} and brand.lower() not in clean_title.lower():
        query_words = [brand] + words[:8]
    else:
        query_words = words[:9]
    exact_query = " ".join(query_words).strip() or product_id
    q = quote_plus(exact_query)

    if platform_id == "amazon":
        return f"https://www.amazon.in/s?k={q}"
    if platform_id == "flipkart":
        return f"https://www.flipkart.com/search?q={q}"
    if platform_id == "myntra":
        slug = "-".join(re.sub(r"[^a-zA-Z0-9\s]", " ", exact_query).lower().split()[:6])
        return f"https://www.myntra.com/{slug or q}"
    if platform_id == "ajio":
        return f"https://www.ajio.com/search/?text={q}"
    if platform_id == "meesho":
        return f"https://www.meesho.com/search?q={q}"
    return f"https://www.amazon.in/s?k={q}"


def get_platform_comparison(
    product_id: str,
    title: str,
    base_price_inr: float,
    brand: str = "",
    category: str = "",
    source_platform: str = "",
    direct_url: str = "",
) -> dict[str, Any]:
    """Build price comparison & price gap summary only across platforms that sell this category."""
    offers: list[dict[str, Any]] = []
    base = max(49.0, float(base_price_inr))
    platform_ids = eligible_platforms_for_category(category)

    for pid in platform_ids:
        p = PLATFORMS[pid]
        if pid == source_platform and direct_url and pid in ("flipkart", "myntra"):
            price = round(base, 0)
            url = direct_url
        else:
            url = _platform_url(pid, product_id, title, brand)
            if pid == "amazon":
                price = round(base, 0) if source_platform in ("", "amazon") else max(49.0, round((base * _deterministic_factor(f"{product_id}:amazon", 0.96, 1.08)) / 10.0) * 10 - 1)
            elif pid == "flipkart":
                factor = _deterministic_factor(f"{product_id}:flipkart", 0.92, 1.08)
                price = max(49.0, round((base * factor) / 10.0) * 10 - 1)
            elif pid == "myntra":
                factor = _deterministic_factor(f"{product_id}:myntra", 0.94, 1.12)
                price = max(49.0, round((base * factor) / 10.0) * 10 - 1)
            elif pid == "ajio":
                factor = _deterministic_factor(f"{product_id}:ajio", 0.93, 1.14)
                price = max(49.0, round((base * factor) / 10.0) * 10 - 1)
            else:  # meesho
                factor = _deterministic_factor(f"{product_id}:meesho", 0.86, 1.04)
                price = max(49.0, round((base * factor) / 10.0) * 10 - 1)

        offers.append(
            {
                "platform_id": pid,
                "platform_name": p["name"],
                "badge": "Original Listing" if (pid == source_platform and direct_url) else p["badge"],
                "color": p["color"],
                "delivery": p["delivery"],
                "price": float(price),
                "url": url,
            }
        )

    lowest = min(o["price"] for o in offers)
    highest = max(o["price"] for o in offers)
    max_gap = round(highest - lowest, 2)
    max_gap_pct = round((max_gap / highest) * 100.0, 1) if highest > 0 else 0.0

    for o in offers:
        gap_from_best = round(o["price"] - lowest, 2)
        savings_vs_max = round(highest - o["price"], 2)
        o["is_best_price"] = o["price"] == lowest
        o["gap_from_best"] = gap_from_best
        o["gap_from_best_pct"] = round((gap_from_best / lowest) * 100.0, 1) if lowest > 0 else 0.0
        o["savings_vs_highest"] = savings_vs_max

    offers.sort(key=lambda x: x["price"])
    best = offers[0]
    orig_asin_url = (
        direct_url
        if direct_url and source_platform in ("flipkart", "myntra")
        else f"https://www.amazon.com/dp/{product_id}"
    )
    return {
        "currency": "INR",
        "symbol": "₹",
        "best_platform": best["platform_name"],
        "best_price": best["price"],
        "best_url": best["url"],
        "original_amazon_asin_url": orig_asin_url,
        "highest_price": highest,
        "max_price_gap": max_gap,
        "max_price_gap_pct": max_gap_pct,
        "offers": offers,
    }
