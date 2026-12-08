"""Data models for scraped Google Maps places and statistical summaries."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field


class Place(BaseModel):
    """Normalized representation of a Google Maps place."""

    place_id: str
    name: str
    city: str
    query: str
    category: str | None = None
    rating: float | None = Field(default=None, ge=1.0, le=5.0)
    reviews_count: int | None = Field(default=None, ge=0)
    price_level: int | None = Field(default=None, ge=1, le=4)
    price_raw: str | None = None
    address: str | None = None
    phone: str | None = None
    website: str | None = None
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    url: str | None = None
    scraped_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class CategoryStat(BaseModel):
    category: str
    count: int
    share_pct: float
    rated_count: int
    mean_rating: float | None
    median_rating: float | None
    total_reviews: int
    median_reviews: float | None
    mean_price_level: float | None


class PriceStat(BaseModel):
    price_level: int
    label: str
    count: int
    share_pct: float
    mean_rating: float | None
    median_rating: float | None
    median_reviews: float | None


class RankedPlace(BaseModel):
    name: str
    category: str | None
    rating: float
    reviews_count: int
    bayesian_score: float
    price_level: int | None = None
    address: str | None = None
    url: str | None = None


class CityStatistics(BaseModel):
    """Structured statistical summary for a scraped city dataset."""

    city: str
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    total_places: int
    unique_categories: int
    rated_places: int
    rated_share_pct: float
    mean_rating: float | None
    median_rating: float | None
    std_rating: float | None
    min_rating: float | None
    max_rating: float | None
    total_reviews: int
    mean_reviews: float | None
    median_reviews: float | None
    bayesian_global_mean: float | None
    bayesian_min_reviews: int
    rating_reviews_pearson: float | None
    rating_reviews_spearman: float | None
    completeness: dict[str, float] = Field(default_factory=dict)
    by_category: list[CategoryStat] = Field(default_factory=list)
    by_price: list[PriceStat] = Field(default_factory=list)
    top_bayesian: list[RankedPlace] = Field(default_factory=list)
    most_reviewed: list[RankedPlace] = Field(default_factory=list)
    hidden_gems: list[RankedPlace] = Field(default_factory=list)
    improvement_opportunities: list[RankedPlace] = Field(default_factory=list)
    extra: dict[str, Any] = Field(default_factory=dict)
