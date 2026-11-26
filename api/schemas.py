"""Pydantic request and response schemas for the Buy Smart FastAPI backend."""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, EmailStr, Field


class SignUpRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)


class SignInRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class GoogleAuthRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    email: EmailStr
    google_sub: str = Field(default="", max_length=128)
    avatar_url: str = Field(default="", max_length=512)


class SignOutRequest(BaseModel):
    user_id: str


class AuthResponse(BaseModel):
    user_id: str
    name: str
    email: str
    token: str
    auth_provider: str = "local"
    avatar_url: str = ""
    is_new_user: bool = False
    message: str


class InteractionRequest(BaseModel):
    user_id: str = Field(..., min_length=1)
    product_id: str = Field(..., min_length=1)
    event_type: Literal[
        "view",
        "search",
        "click",
        "add-to-cart",
        "remove-from-cart",
        "wishlist",
        "purchase",
        "rating",
    ]
    value: float | None = None
    session_id: str = "web-session"
    from_recommendation: bool = False
    model_used: str = "hybrid"


class CheckoutItem(BaseModel):
    product_id: str
    quantity: int = Field(default=1, ge=1, le=99)
    price: float = Field(..., ge=0)


class CheckoutRequest(BaseModel):
    user_id: str
    items: list[CheckoutItem] = Field(..., min_length=1)
    session_id: str = "web-session"


class CartCompareRequest(BaseModel):
    items: list[CheckoutItem] = Field(..., min_length=1)


class RecommendationResponse(BaseModel):
    user_id: str
    model: str
    latency_ms: float
    is_cold_start: bool
    items: list[dict[str, Any]]
