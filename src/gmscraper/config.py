"""Configuration loading and validation using Pydantic."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


class ScraperSettings(BaseModel):
    max_results_per_query: int = Field(default=40, ge=1, le=500)
    headless: bool = True
    fetch_details: bool = False
    scroll_pause_ms: int = Field(default=1500, ge=200, le=15000)
    request_delay_min_s: float = Field(default=0.8, ge=0.0, le=30.0)
    request_delay_max_s: float = Field(default=2.0, ge=0.0, le=60.0)
    page_timeout_ms: int = Field(default=30000, ge=5000, le=120000)
    max_stale_scrolls: int = Field(default=5, ge=1, le=20)


class AnalyticsSettings(BaseModel):
    bayesian_min_reviews: int = Field(default=30, ge=1)
    top_n: int = Field(default=10, ge=1, le=100)
    hidden_gem_min_rating: float = Field(default=4.7, ge=1.0, le=5.0)
    hidden_gem_min_reviews: int = Field(default=20, ge=1)


class PathsSettings(BaseModel):
    data_dir: Path = Path("data")
    reports_dir: Path = Path("reports")


class AppConfig(BaseModel):
    city: str = "Warsaw"
    language: str = Field(default="en", pattern=r"^[a-z]{2}(-[A-Z]{2})?$")
    queries: list[str] = Field(
        default_factory=lambda: ["coffee shop", "restaurant", "bakery", "bar"]
    )
    scraper: ScraperSettings = Field(default_factory=ScraperSettings)
    analytics: AnalyticsSettings = Field(default_factory=AnalyticsSettings)
    paths: PathsSettings = Field(default_factory=PathsSettings)

    @classmethod
    def from_yaml(cls, path: str | Path) -> "AppConfig":
        config_path = Path(path)
        if not config_path.exists():
            raise FileNotFoundError(f"Config file not found: {config_path}")
        raw: dict[str, Any] = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        return cls.model_validate(raw)
