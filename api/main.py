"""FastAPI application for the Smart Product Recommendation Engine."""

from __future__ import annotations

from contextlib import asynccontextmanager
import json
from pathlib import Path
import re
import time
from typing import Any
import uuid

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from api.auth import AuthStore
from api.excel_logger import RealTimeExcelLogger, utc_iso
from api.schemas import (
    AuthResponse,
    CartCompareRequest,
    CheckoutRequest,
    GoogleAuthRequest,
    InteractionRequest,
    RecommendationResponse,
    SignInRequest,
    SignOutRequest,
    SignUpRequest,
)
from config_loader import load_config, resolve_path
from models.pricing import get_platform_comparison
from models.recommender_engine import RecommenderEngine

cfg = load_config()
engine = RecommenderEngine()
excel_logger = RealTimeExcelLogger()
auth_store = AuthStore(resolve_path("data/logs/auth_users.db"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    excel_logger.start()
    try:
        engine.load_or_train()
    except FileNotFoundError as exc:
        print(f"[api] Warning: {exc}")
    # Seed a demo storefront user if none exists so first-time evaluators can sign in cleanly
    demo_created = auth_store.ensure_demo_user(
        user_id="USR_DEMO01",
        name="Maya Sharma",
        email="maya@buysmart.in",
        password="Password123!",
    )
    if demo_created:
        excel_logger.log_user(
            demo_created["user_id"],
            demo_created["name"],
            demo_created["email"],
            demo_created["signup_timestamp"],
        )
        excel_logger.log_sign_event(
            event_id=f"SE_{uuid.uuid4().hex[:10].upper()}",
            user_id=demo_created["user_id"],
            event="sign-up",
            device_browser="SeedDemo",
            ip="127.0.0.1",
        )
        excel_logger.flush()
    yield
    excel_logger.stop()


app = FastAPI(
    title="Buy Smart — Smart Product Recommendation API",
    version="2.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cfg["api"]["cors_origins"] + ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

router = APIRouter()


@router.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "models_loaded": len(engine.models),
        "catalog_size": len(engine.product_lookup),
        "excel_path": str(excel_logger.excel_path),
    }


@router.post("/signup", response_model=AuthResponse)
def signup(payload: SignUpRequest, request: Request) -> AuthResponse:
    try:
        user = auth_store.register(payload.name, payload.email, payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    ua = request.headers.get("user-agent", "WebBrowser")
    client_ip = request.client.host if request.client else "127.0.0.1"
    excel_logger.log_user(user["user_id"], user["name"], user["email"], user["signup_timestamp"])
    excel_logger.log_sign_event(
        event_id=f"SE_{uuid.uuid4().hex[:10].upper()}",
        user_id=user["user_id"],
        event="sign-up",
        device_browser=ua,
        ip=client_ip,
    )
    return AuthResponse(
        user_id=user["user_id"],
        name=user["name"],
        email=user["email"],
        token=user["token"],
        auth_provider=user.get("auth_provider", "local"),
        avatar_url=user.get("avatar_url", ""),
        is_new_user=True,
        message="Account created and stored locally + logged to activity_log.xlsx",
    )


@router.post("/signin", response_model=AuthResponse)
def signin(payload: SignInRequest, request: Request) -> AuthResponse:
    try:
        user = auth_store.authenticate(payload.email, payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc))

    ua = request.headers.get("user-agent", "WebBrowser")
    client_ip = request.client.host if request.client else "127.0.0.1"
    excel_logger.log_sign_event(
        event_id=f"SE_{uuid.uuid4().hex[:10].upper()}",
        user_id=user["user_id"],
        event="sign-in",
        device_browser=ua,
        ip=client_ip,
    )
    return AuthResponse(
        user_id=user["user_id"],
        name=user["name"],
        email=user["email"],
        token=user["token"],
        auth_provider=user.get("auth_provider", "local"),
        avatar_url=user.get("avatar_url", ""),
        is_new_user=False,
        message="Signed in successfully",
    )


@router.post("/auth/google", response_model=AuthResponse)
def google_auth(payload: GoogleAuthRequest, request: Request) -> AuthResponse:
    user = auth_store.google_signin(
        name=payload.name,
        email=payload.email,
        google_sub=payload.google_sub,
        avatar_url=payload.avatar_url,
    )
    ua = request.headers.get("user-agent", "WebBrowser")
    client_ip = request.client.host if request.client else "127.0.0.1"
    if user["is_new_user"]:
        excel_logger.log_user(user["user_id"], user["name"], user["email"], user["signup_timestamp"])
        excel_logger.log_sign_event(
            event_id=f"SE_{uuid.uuid4().hex[:10].upper()}",
            user_id=user["user_id"],
            event="sign-up",
            device_browser=f"GoogleOAuth | {ua[:45]}",
            ip=client_ip,
        )
    excel_logger.log_sign_event(
        event_id=f"SE_{uuid.uuid4().hex[:10].upper()}",
        user_id=user["user_id"],
        event="sign-in",
        device_browser=f"GoogleOAuth | {ua[:45]}",
        ip=client_ip,
    )
    return AuthResponse(
        user_id=user["user_id"],
        name=user["name"],
        email=user["email"],
        token=user["token"],
        auth_provider="google",
        avatar_url=user.get("avatar_url", ""),
        is_new_user=user["is_new_user"],
        message="Signed in with Google and stored locally",
    )


@router.get("/auth/users")
def registered_users() -> dict[str, Any]:
    """Return locally stored registered user profiles (sanitized)."""
    users = auth_store.list_registered_users()
    return {
        "count": len(users),
        "sqlite_path": str(auth_store.db_path),
        "json_path": str(auth_store.json_backup_path),
        "users": users,
    }


@router.post("/signout")
def signout(payload: SignOutRequest, request: Request) -> dict[str, str]:
    ua = request.headers.get("user-agent", "WebBrowser")
    client_ip = request.client.host if request.client else "127.0.0.1"
    excel_logger.log_sign_event(
        event_id=f"SE_{uuid.uuid4().hex[:10].upper()}",
        user_id=payload.user_id,
        event="sign-out",
        device_browser=ua,
        ip=client_ip,
    )
    return {"status": "signed_out", "user_id": payload.user_id}


@router.get("/recommend", response_model=RecommendationResponse)
def recommend(
    user_id: str = Query(default="guest"),
    k: int = Query(default=10, ge=1, le=50),
    model: str = Query(default="hybrid"),
    category: str | None = Query(default=None),
    refresh_seed: int = Query(default=0, ge=0),
    exclude_ids: str = Query(default=""),
) -> RecommendationResponse:
    if engine.mappings is None:
        raise HTTPException(status_code=503, detail="Models are not loaded yet")

    excl_set = {x.strip() for x in exclude_ids.split(",") if x.strip()} if exclude_ids else None
    items, latency_ms = engine.recommend(
        user_id=user_id,
        k=k,
        model_name=model,
        category=category,
        refresh_seed=refresh_seed,
        exclude_ids=excl_set,
    )
    is_cold = (user_id not in engine.mappings.user2idx) and (user_id not in engine.live_user_weights)

    if items:
        excel_logger.log_recommendation(
            user_id=user_id,
            model_used=model.lower(),
            recommended_product_ids=[str(it["product_id"]) for it in items],
            scores=[float(it["score"]) for it in items],
            clicked="no",
        )

    return RecommendationResponse(
        user_id=user_id,
        model=model.lower(),
        latency_ms=latency_ms,
        is_cold_start=is_cold,
        items=items,
    )


@router.get("/similar/{product_id}")
def similar(product_id: str, k: int = Query(default=8, ge=1, le=24)) -> dict[str, Any]:
    if engine.mappings is None:
        raise HTTPException(status_code=503, detail="Models are not loaded yet")
    product = engine.product_lookup.get(product_id)
    if not product:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found")
    sim_bundle = engine.similar_products(product_id, k=k)
    comparison = get_platform_comparison(
        product_id=str(product["product_id"]),
        title=str(product["title"]),
        base_price_inr=float(product["price"]),
        brand=str(product.get("brand", "")),
        category=str(product.get("category", "")),
        source_platform=str(product.get("source_platform", "")),
        direct_url=str(product.get("direct_url", "")),
    )
    return {"product": product, "platform_comparison": comparison, **sim_bundle}


@router.post("/interaction")
def log_interaction(payload: InteractionRequest) -> dict[str, Any]:
    weights_cfg = cfg["implicit_weights"]
    val = float(payload.value) if payload.value is not None else float(weights_cfg.get(payload.event_type, 1.0))
    event_id = f"INT_{uuid.uuid4().hex[:10].upper()}"

    if engine.mappings is not None:
        engine.record_live_interaction(
            user_id=payload.user_id,
            product_id=payload.product_id,
            event_type=payload.event_type,
            value=val,
        )

    excel_logger.log_interaction(
        event_id=event_id,
        user_id=payload.user_id,
        product_id=payload.product_id,
        event_type=payload.event_type,
        value=val,
        session_id=payload.session_id,
    )

    if payload.from_recommendation:
        excel_logger.log_recommendation(
            user_id=payload.user_id,
            model_used=payload.model_used,
            recommended_product_ids=[payload.product_id],
            scores=[1.0],
            clicked="yes",
        )

    return {
        "status": "logged",
        "event_id": event_id,
        "implicit_value": val,
        "timestamp": utc_iso(),
    }


@router.post("/checkout")
def checkout(payload: CheckoutRequest) -> dict[str, Any]:
    order_id = f"ORD_{uuid.uuid4().hex[:8].upper()}"
    total = round(sum(it.price * it.quantity for it in payload.items), 2)
    pids = [it.product_id for it in payload.items]

    excel_logger.log_order(
        order_id=order_id,
        user_id=payload.user_id,
        product_ids=pids,
        total=total,
    )

    purchase_val = float(cfg["implicit_weights"]["purchase"])
    for item in payload.items:
        if engine.mappings is not None:
            engine.record_live_interaction(
                user_id=payload.user_id,
                product_id=item.product_id,
                event_type="purchase",
                value=purchase_val,
            )
        excel_logger.log_interaction(
            event_id=f"INT_{uuid.uuid4().hex[:10].upper()}",
            user_id=payload.user_id,
            product_id=item.product_id,
            event_type="purchase",
            value=purchase_val,
            session_id=payload.session_id,
        )

    return {
        "status": "completed",
        "order_id": order_id,
        "total": total,
        "items_count": sum(it.quantity for it in payload.items),
        "timestamp": utc_iso(),
    }


@router.post("/cart/compare")
def compare_cart_platforms(payload: CartCompareRequest) -> dict[str, Any]:
    """Compare total bag cost only across platforms that carry ALL items in the bag."""
    totals: dict[str, dict[str, Any]] = {}
    total_items_count = len(payload.items)
    for item in payload.items:
        prod = engine.product_lookup.get(item.product_id)
        title = str(prod["title"]) if prod else item.product_id
        brand = str(prod.get("brand", "")) if prod else ""
        cat = str(prod.get("category", "")) if prod else ""
        base_price = float(prod["price"]) if prod else float(item.price)
        cmp = get_platform_comparison(
            item.product_id,
            title,
            base_price,
            brand,
            cat,
            str(prod.get("source_platform", "")) if prod else "",
            str(prod.get("direct_url", "")) if prod else "",
        )
        for offer in cmp["offers"]:
            pid = offer["platform_id"]
            entry = totals.setdefault(
                pid,
                {
                    "platform_id": pid,
                    "platform_name": offer["platform_name"],
                    "color": offer["color"],
                    "delivery": offer["delivery"],
                    "total": 0.0,
                    "checkout_url": offer["url"],
                    "matched_items": 0,
                    "item_links": [],
                },
            )
            entry["total"] = round(entry["total"] + offer["price"] * item.quantity, 2)
            entry["matched_items"] += 1
            entry["item_links"].append(
                {
                    "product_id": item.product_id,
                    "title": title,
                    "price": offer["price"],
                    "quantity": item.quantity,
                    "url": offer["url"],
                }
            )

    # Keep only platforms where every item in the bag is available
    eligible = [p for p in totals.values() if p["matched_items"] == total_items_count]
    if not eligible:
        eligible = sorted(totals.values(), key=lambda x: (-x["matched_items"], x["total"]))
    platforms = sorted(eligible, key=lambda x: (-x["matched_items"], x["total"]))
    if platforms:
        lo = platforms[0]["total"]
        hi = platforms[-1]["total"]
        for p in platforms:
            p["is_best"] = p["total"] == lo
            p["savings_vs_highest"] = round(hi - p["total"], 2)
            p["gap_from_best"] = round(p["total"] - lo, 2)
    return {"platforms": platforms}


@router.get("/export/product-links")
def export_product_links() -> dict[str, Any]:
    """Export all catalog product links across original Amazon ASIN and eligible Indian marketplaces."""
    df = engine.products_df
    if df.empty:
        return {"count": 0, "products": []}
    rows: list[dict[str, Any]] = []
    for r in df.to_dict(orient="records"):
        cmp = get_platform_comparison(
            str(r["product_id"]),
            str(r["title"]),
            float(r["price"]),
            str(r.get("brand", "")),
            str(r.get("category", "")),
            str(r.get("source_platform", "")),
            str(r.get("direct_url", "")),
        )
        rows.append(
            {
                "product_id": r["product_id"],
                "title": r["title"],
                "brand": r["brand"],
                "category": r["category"],
                "price_inr": r["price"],
                "original_amazon_asin_url": cmp["original_amazon_asin_url"],
                "best_platform": cmp["best_platform"],
                "best_price_inr": cmp["best_price"],
                "platform_links": {o["platform_id"]: {"price_inr": o["price"], "url": o["url"]} for o in cmp["offers"]},
            }
        )
    return {"count": len(rows), "products": rows}


def _normalize_token(tok: str) -> str:
    if len(tok) > 4 and tok.endswith("es"):
        return tok[:-2]
    if len(tok) > 3 and tok.endswith("s"):
        return tok[:-1]
    return tok


def _strip_apostrophes(series_or_str: Any) -> Any:
    if isinstance(series_or_str, str):
        return re.sub(r"['’`]", "", series_or_str.lower())
    return series_or_str.fillna("").str.lower().str.replace(r"['’`]", "", regex=True)


def _multi_token_mask(df: Any, query: str) -> Any:
    """Strict search matching tokens across product title, brand, and category."""
    clean_q = _strip_apostrophes(query)
    raw_tokens = re.findall(r"[a-z0-9]+", clean_q)
    tokens = [_normalize_token(t) for t in raw_tokens]
    if not tokens:
        return df["product_id"].notna()
    haystack = (
        _strip_apostrophes(df["title"])
        + " "
        + _strip_apostrophes(df["brand"])
        + " "
        + _strip_apostrophes(df["category"])
        + " "
        + _strip_apostrophes(df.get("sub_category", df["category"]))
    )
    mask = haystack.notna()
    for tok in tokens:
        mask &= haystack.str.contains(tok, regex=False)
    return mask


@router.get("/products")
def list_products(
    q: str = Query(default=""),
    category: str = Query(default="All"),
    brands: str = Query(default=""),
    brand_q: str = Query(default=""),
    min_price: float = Query(default=0.0, ge=0.0),
    max_price: float = Query(default=1000000.0, ge=0.0),
    min_rating: float = Query(default=0.0, ge=0.0, le=5.0),
    in_stock_only: bool = Query(default=False),
    best_platform: str = Query(default="All"),
    sort: str = Query(default="relevance"),
    refresh_seed: int = Query(default=0, ge=0),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=24, ge=1, le=100),
) -> dict[str, Any]:
    df = engine.products_df
    if df.empty:
        return {
            "items": [],
            "total": 0,
            "page": page,
            "page_size": page_size,
            "total_pages": 0,
            "facets": {"brands": [], "categories": [], "price_bounds": {"min": 0, "max": 50000}},
        }

    # Base mask (search + rating + price + stock) before category/brand facets
    base_mask = (df["price"] >= min_price) & (df["price"] <= max_price) & (df["average_rating"] >= min_rating)
    if in_stock_only:
        base_mask &= df["in_stock"]
    if q.strip():
        base_mask &= _multi_token_mask(df, q)

    base_df = df[base_mask]
    cat_facets = (
        base_df["category"].value_counts().reset_index().rename(columns={"count": "count"})
    )
    categories_facet = [
        {"category": str(r["category"]), "count": int(r["count"])}
        for r in cat_facets.to_dict(orient="records")
    ]

    cat_mask = base_mask.copy()
    if category and category.lower() != "all":
        cat_mask &= df["category"].str.lower() == category.lower()

    cat_df = df[cat_mask]
    brand_vc = cat_df["brand"].value_counts()
    if brand_q.strip():
        bq_clean = _strip_apostrophes(brand_q.strip())
        brand_vc = brand_vc[[bq_clean in _strip_apostrophes(str(b)) for b in brand_vc.index]]
    brands_facet = [{"brand": str(b), "count": int(c)} for b, c in brand_vc.head(30).items()]
    price_bounds = {
        "min": float(cat_df["price"].min()) if not cat_df.empty else 0.0,
        "max": float(cat_df["price"].max()) if not cat_df.empty else 50000.0,
    }

    filtered = cat_df
    selected_brands = [b.strip().lower() for b in brands.split(",") if b.strip()]
    if selected_brands:
        filtered = filtered[filtered["brand"].str.lower().isin(selected_brands)]

    if best_platform and best_platform.lower() != "all":
        target_p = best_platform.strip().lower()
        keep_idx = [
            idx
            for idx, r in filtered.iterrows()
            if get_platform_comparison(
                str(r["product_id"]),
                str(r["title"]),
                float(r["price"]),
                str(r.get("brand", "")),
                str(r.get("category", "")),
                str(r.get("source_platform", "")),
                str(r.get("direct_url", "")),
            )["best_platform"].lower()
            == target_p
        ]
        filtered = filtered.loc[keep_idx]

    if sort == "price_asc":
        filtered = filtered.sort_values("price", ascending=True)
    elif sort == "price_desc":
        filtered = filtered.sort_values("price", ascending=False)
    elif sort == "rating":
        filtered = filtered.sort_values(["average_rating", "rating_number"], ascending=[False, False])
    elif sort == "relevance" and q.strip():
        needle = _strip_apostrophes(q.strip())
        brand_low = _strip_apostrophes(filtered["brand"])
        title_low = _strip_apostrophes(filtered["title"])
        rel_score = (
            (brand_low == needle).astype(int) * 10
            + brand_low.str.contains(needle, regex=False).astype(int) * 5
            + title_low.str.contains(needle, regex=False).astype(int) * 2
        )
        filtered = filtered.assign(_rel=rel_score).sort_values(
            ["_rel", "rating_number"], ascending=[False, False]
        ).drop(columns=["_rel"])
    elif sort == "relevance" and refresh_seed > 0 and len(filtered) > page_size:
        # Rotate featured catalog order on page refresh so users discover new products every visit
        filtered = filtered.sample(frac=1.0, random_state=refresh_seed % (2**31 - 1))
    else:
        filtered = filtered.sort_values("rating_number", ascending=False)

    total = len(filtered)
    total_pages = max(1, (total + page_size - 1) // page_size) if total > 0 else 0
    start = (page - 1) * page_size
    page_items = filtered.iloc[start : start + page_size].to_dict(orient="records")
    for item in page_items:
        cmp_summary = get_platform_comparison(
            str(item["product_id"]),
            str(item["title"]),
            float(item["price"]),
            str(item.get("brand", "")),
            str(item.get("category", "")),
            str(item.get("source_platform", "")),
            str(item.get("direct_url", "")),
        )
        item["best_platform"] = cmp_summary["best_platform"]
        item["best_price"] = cmp_summary["best_price"]
        item["max_price_gap"] = cmp_summary["max_price_gap"]
        item["original_url"] = cmp_summary["best_url"]
    return {
        "items": page_items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "facets": {
            "categories": categories_facet,
            "brands": brands_facet,
            "price_bounds": price_bounds,
        },
    }


@router.get("/autocomplete")
def autocomplete(q: str = Query(default="", min_length=1), limit: int = Query(default=8, ge=1, le=20)) -> dict[str, Any]:
    df = engine.products_df
    if df.empty or not q.strip():
        return {"suggestions": [], "brand_matches": []}

    needle = _strip_apostrophes(q.strip())
    brand_low = _strip_apostrophes(df["brand"])
    brand_hit_df = df[brand_low.str.contains(needle, regex=False)]
    brand_counts = brand_hit_df["brand"].value_counts()
    # Prioritize exact brand match first
    brand_order = sorted(
        brand_counts.items(),
        key=lambda kv: (0 if _strip_apostrophes(str(kv[0])) == needle else 1, -kv[1]),
    )[:4]
    brand_matches = [{"brand": str(b), "count": int(c)} for b, c in brand_order]

    mask = _multi_token_mask(df, q)
    matched = df[mask]
    m_brand = _strip_apostrophes(matched["brand"])
    rel = (m_brand == needle).astype(int) * 10 + m_brand.str.contains(needle, regex=False).astype(int) * 4
    matches = matched.assign(_rel=rel).sort_values(["_rel", "rating_number"], ascending=[False, False]).head(limit)

    return {
        "brand_matches": brand_matches,
        "suggestions": [
            {
                "product_id": r["product_id"],
                "title": r["title"],
                "brand": r["brand"],
                "category": r["category"],
                "price": r["price"],
                "image_url": r["image_url"],
            }
            for r in matches.to_dict(orient="records")
        ],
    }


@router.get("/categories")
def categories() -> dict[str, Any]:
    df = engine.products_df
    if df.empty:
        return {"categories": []}
    counts = df.groupby(["category", "category_icon"]).size().reset_index(name="count").sort_values("count", ascending=False)
    return {"categories": counts.to_dict(orient="records")}


@router.get("/users/sample")
def sample_users(limit: int = Query(default=12, ge=1, le=50)) -> dict[str, Any]:
    """Expose sample historical user IDs so reviewers can test personalization immediately."""
    if engine.mappings is None:
        return {"users": []}
    R = engine.mappings.user_item_csr
    row_nnz = [
        (engine.mappings.idx2user[i], int(R[i].nnz))
        for i in range(min(200, engine.mappings.n_users))
    ]
    row_nnz.sort(key=lambda x: x[1], reverse=True)
    return {
        "users": [{"user_id": u, "history_count": c} for u, c in row_nnz[:limit]],
        "demo_user": {"user_id": "USR_DEMO01", "email": "maya@buysmart.in", "password": "Password123!"},
    }


@router.get("/metrics")
def get_metrics() -> dict[str, Any]:
    eval_path = resolve_path("evaluation/metrics_results.json")
    eda_path = resolve_path("data/eda/eda_summary.json")
    ds_stats_path = resolve_path("data/processed/dataset_stats.json")

    eval_data = json.loads(eval_path.read_text()) if eval_path.exists() else {}
    eda_data = json.loads(eda_path.read_text()) if eda_path.exists() else {}
    ds_stats = json.loads(ds_stats_path.read_text()) if ds_stats_path.exists() else {}

    category_trends = []
    if not engine.products_df.empty:
        cat_agg = (
            engine.products_df.groupby("category")
            .agg(products=("product_id", "count"), avg_price=("price", "mean"), avg_rating=("average_rating", "mean"), reviews=("rating_number", "sum"))
            .reset_index()
            .sort_values("reviews", ascending=False)
        )
        cat_agg["avg_price"] = cat_agg["avg_price"].round(2)
        cat_agg["avg_rating"] = cat_agg["avg_rating"].round(2)
        category_trends = cat_agg.to_dict(orient="records")

    return {
        "evaluation": eval_data,
        "eda": eda_data,
        "dataset_stats": ds_stats,
        "live_excel": excel_logger.get_summary_counts(),
        "recent_activity": excel_logger.get_recent_activity(25),
        "category_trends": category_trends,
    }


@router.get("/activity/feed")
def activity_feed(limit: int = Query(default=30, ge=1, le=100)) -> dict[str, Any]:
    return {
        "feed": excel_logger.get_recent_activity(limit),
        "summary": excel_logger.get_summary_counts(),
    }


@router.post("/retrain/excel")
def retrain_from_excel() -> dict[str, Any]:
    excel_logger.flush()
    t0 = time.perf_counter()
    res = engine.reload_from_excel(excel_logger.excel_path)
    res["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
    return res


@router.get("/export/excel")
def export_excel() -> FileResponse:
    excel_logger.flush()
    if not excel_logger.excel_path.exists():
        raise HTTPException(status_code=404, detail="Excel log file not generated yet")
    return FileResponse(
        path=excel_logger.excel_path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename="activity_log.xlsx",
    )


@app.get("/api/placeholder/{slug}")
def placeholder_svg(slug: str) -> Response:
    label = slug.replace(".svg", "").replace("-", " ").title()[:24]
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="400" height="400" viewBox="0 0 400 400">
  <defs>
    <linearGradient id="g" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#6366f1" stop-opacity="0.18"/>
      <stop offset="100%" stop-color="#ec4899" stop-opacity="0.22"/>
    </linearGradient>
  </defs>
  <rect width="400" height="400" rx="24" fill="url(#g)"/>
  <circle cx="200" cy="165" r="56" fill="#6366f1" fill-opacity="0.2"/>
  <path d="M175 165a25 25 0 1 1 50 0a25 25 0 1 1-50 0" fill="#4f46e5" fill-opacity="0.45"/>
  <text x="200" y="265" text-anchor="middle" font-family="Inter,system-ui,sans-serif" font-size="20" font-weight="600" fill="#312e81">{label}</text>
  <text x="200" y="295" text-anchor="middle" font-family="Inter,system-ui,sans-serif" font-size="13" fill="#6366f1">Buy Smart India</text>
</svg>"""
    return Response(content=svg, media_type="image/svg+xml")


# Mount API routes both at root (for tests/CLI) and under /api (for SPA & Cloudflare Tunnel)
app.include_router(router)
app.include_router(router, prefix="/api")

FRONTEND_DIST = resolve_path("frontend/dist")
if (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="frontend-assets")


@app.get("/{full_path:path}", include_in_schema=False)
def serve_spa(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API endpoint not found")
    index_file = FRONTEND_DIST / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return {"app": "Buy Smart", "status": "backend running", "docs": "/docs"}
