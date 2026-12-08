"""Statistical analysis of scraped Google Maps city datasets."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from gmscraper.config import AnalyticsSettings
from gmscraper.models import CategoryStat, CityStatistics, Place, PriceStat, RankedPlace
from gmscraper.storage import places_to_dataframe

_PRICE_LABELS = {
    1: "$ (Бюджетный)",
    2: "$$ (Средний)",
    3: "$$$ (Выше среднего)",
    4: "$$$$ (Премиум)",
}


def _safe_float(value: object, digits: int = 3) -> float | None:
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    return round(f, digits)


def compute_bayesian_score(
    rating: float,
    reviews_count: int,
    global_mean: float,
    min_reviews: int,
) -> float:
    """IMDb-style Bayesian weighted rating: WR = (v/(v+m))*R + (m/(v+m))*C."""
    v = max(0, reviews_count)
    m = max(1, min_reviews)
    return (v / (v + m)) * rating + (m / (v + m)) * global_mean


def analyze_places(
    places: list[Place],
    city: str | None = None,
    settings: AnalyticsSettings | None = None,
) -> tuple[CityStatistics, pd.DataFrame]:
    """Run statistical analysis on scraped places and return (CityStatistics, enriched DataFrame)."""
    cfg = settings or AnalyticsSettings()
    df = places_to_dataframe(places)

    inferred_city = city or (str(df["city"].iloc[0]) if not df.empty else "Unknown")
    total = len(df)

    if total == 0:
        empty_stats = CityStatistics(
            city=inferred_city,
            total_places=0,
            unique_categories=0,
            rated_places=0,
            rated_share_pct=0.0,
            mean_rating=None,
            median_rating=None,
            std_rating=None,
            min_rating=None,
            max_rating=None,
            total_reviews=0,
            mean_reviews=None,
            median_reviews=None,
            bayesian_global_mean=None,
            bayesian_min_reviews=cfg.bayesian_min_reviews,
            rating_reviews_pearson=None,
            rating_reviews_spearman=None,
        )
        return empty_stats, df

    df = df.copy()
    df["rating"] = pd.to_numeric(df["rating"], errors="coerce")
    df["reviews_count"] = pd.to_numeric(df["reviews_count"], errors="coerce")
    df["price_level"] = pd.to_numeric(df["price_level"], errors="coerce")
    df["category_clean"] = df["category"].fillna(df["query"]).fillna("Uncategorized")

    rated_df = df[df["rating"].notna()].copy()
    rated_count = len(rated_df)
    global_mean = _safe_float(rated_df["rating"].mean(), 4) if rated_count > 0 else None

    if global_mean is not None:
        df["bayesian_score"] = df.apply(
            lambda row: (
                compute_bayesian_score(
                    float(row["rating"]),
                    int(row["reviews_count"]) if pd.notna(row["reviews_count"]) else 0,
                    global_mean,
                    cfg.bayesian_min_reviews,
                )
                if pd.notna(row["rating"])
                else np.nan
            ),
            axis=1,
        )
    else:
        df["bayesian_score"] = np.nan

    # Correlations between rating and log1p(reviews_count)
    corr_df = df[df["rating"].notna() & df["reviews_count"].notna()].copy()
    pearson = None
    spearman = None
    if len(corr_df) >= 3 and corr_df["rating"].nunique() > 1 and corr_df["reviews_count"].nunique() > 1:
        log_reviews = np.log1p(corr_df["reviews_count"].astype(float))
        pearson = _safe_float(corr_df["rating"].corr(log_reviews, method="pearson"), 3)
        spearman = _safe_float(
            corr_df["rating"].rank().corr(corr_df["reviews_count"].rank(), method="pearson"),
            3,
        )

    # Completeness metrics
    completeness = {
        "rating": round(float(df["rating"].notna().mean() * 100), 1),
        "reviews_count": round(float(df["reviews_count"].notna().mean() * 100), 1),
        "price_level": round(float(df["price_level"].notna().mean() * 100), 1),
        "address": round(float(df["address"].notna().mean() * 100), 1),
        "phone": round(float(df["phone"].notna().mean() * 100), 1),
        "website": round(float(df["website"].notna().mean() * 100), 1),
        "coordinates": round(
            float((df["latitude"].notna() & df["longitude"].notna()).mean() * 100), 1
        ),
    }

    # Category breakdown
    by_category: list[CategoryStat] = []
    for cat, group in df.groupby("category_clean"):
        cat_rated = group["rating"].dropna()
        cat_reviews = group["reviews_count"].dropna()
        cat_price = group["price_level"].dropna()
        by_category.append(
            CategoryStat(
                category=str(cat),
                count=int(len(group)),
                share_pct=round(len(group) / total * 100, 1),
                rated_count=int(len(cat_rated)),
                mean_rating=_safe_float(cat_rated.mean(), 2) if len(cat_rated) else None,
                median_rating=_safe_float(cat_rated.median(), 2) if len(cat_rated) else None,
                total_reviews=int(cat_reviews.sum()) if len(cat_reviews) else 0,
                median_reviews=_safe_float(cat_reviews.median(), 1) if len(cat_reviews) else None,
                mean_price_level=_safe_float(cat_price.mean(), 2) if len(cat_price) else None,
            )
        )
    by_category.sort(key=lambda item: (-item.count, -(item.mean_rating or 0.0)))

    # Price tier breakdown
    by_price: list[PriceStat] = []
    priced_df = df[df["price_level"].notna()]
    priced_total = len(priced_df)
    if priced_total > 0:
        for lvl in sorted(priced_df["price_level"].astype(int).unique()):
            grp = priced_df[priced_df["price_level"].astype(int) == lvl]
            r_series = grp["rating"].dropna()
            rev_series = grp["reviews_count"].dropna()
            by_price.append(
                PriceStat(
                    price_level=int(lvl),
                    label=_PRICE_LABELS.get(int(lvl), "$" * int(lvl)),
                    count=int(len(grp)),
                    share_pct=round(len(grp) / priced_total * 100, 1),
                    mean_rating=_safe_float(r_series.mean(), 2) if len(r_series) else None,
                    median_rating=_safe_float(r_series.median(), 2) if len(r_series) else None,
                    median_reviews=_safe_float(rev_series.median(), 1) if len(rev_series) else None,
                )
            )

    # Rankings
    ranked_pool = df[df["rating"].notna() & df["reviews_count"].notna()].copy()

    def _to_ranked(sub: pd.DataFrame) -> list[RankedPlace]:
        items: list[RankedPlace] = []
        for _, row in sub.iterrows():
            items.append(
                RankedPlace(
                    name=str(row["name"]),
                    category=str(row["category_clean"]) if pd.notna(row["category_clean"]) else None,
                    rating=round(float(row["rating"]), 2),
                    reviews_count=int(row["reviews_count"]),
                    bayesian_score=round(float(row["bayesian_score"]), 3),
                    price_level=int(row["price_level"]) if pd.notna(row["price_level"]) else None,
                    address=str(row["address"]) if pd.notna(row["address"]) else None,
                    url=str(row["url"]) if pd.notna(row["url"]) else None,
                )
            )
        return items

    top_bayesian = _to_ranked(
        ranked_pool.sort_values(
            by=["bayesian_score", "reviews_count"], ascending=[False, False]
        ).head(cfg.top_n)
    )
    most_reviewed = _to_ranked(
        ranked_pool.sort_values(
            by=["reviews_count", "rating"], ascending=[False, False]
        ).head(cfg.top_n)
    )

    # Hidden gems: high rating, moderate review volume
    hidden_gems: list[RankedPlace] = []
    improvement_opportunities: list[RankedPlace] = []
    if not ranked_pool.empty and global_mean is not None:
        median_rev = float(ranked_pool["reviews_count"].median())
        p75_rev = float(ranked_pool["reviews_count"].quantile(0.75))

        gems_df = ranked_pool[
            (ranked_pool["rating"] >= cfg.hidden_gem_min_rating)
            & (ranked_pool["reviews_count"] >= cfg.hidden_gem_min_reviews)
            & (ranked_pool["reviews_count"] <= max(median_rev, cfg.hidden_gem_min_reviews * 3))
        ].sort_values(by=["rating", "reviews_count"], ascending=[False, False])
        hidden_gems = _to_ranked(gems_df.head(cfg.top_n))

        opp_df = ranked_pool[
            (ranked_pool["reviews_count"] >= p75_rev)
            & (ranked_pool["rating"] < global_mean)
        ].sort_values(by=["reviews_count", "rating"], ascending=[False, True])
        improvement_opportunities = _to_ranked(opp_df.head(cfg.top_n))

    reviews_series = df["reviews_count"].dropna()
    stats = CityStatistics(
        city=inferred_city,
        total_places=total,
        unique_categories=int(df["category_clean"].nunique()),
        rated_places=rated_count,
        rated_share_pct=round(rated_count / total * 100, 1),
        mean_rating=_safe_float(rated_df["rating"].mean(), 2) if rated_count else None,
        median_rating=_safe_float(rated_df["rating"].median(), 2) if rated_count else None,
        std_rating=_safe_float(rated_df["rating"].std(ddof=1), 2) if rated_count > 1 else None,
        min_rating=_safe_float(rated_df["rating"].min(), 2) if rated_count else None,
        max_rating=_safe_float(rated_df["rating"].max(), 2) if rated_count else None,
        total_reviews=int(reviews_series.sum()) if len(reviews_series) else 0,
        mean_reviews=_safe_float(reviews_series.mean(), 1) if len(reviews_series) else None,
        median_reviews=_safe_float(reviews_series.median(), 1) if len(reviews_series) else None,
        bayesian_global_mean=_safe_float(global_mean, 3),
        bayesian_min_reviews=cfg.bayesian_min_reviews,
        rating_reviews_pearson=pearson,
        rating_reviews_spearman=spearman,
        completeness=completeness,
        by_category=by_category,
        by_price=by_price,
        top_bayesian=top_bayesian,
        most_reviewed=most_reviewed,
        hidden_gems=hidden_gems,
        improvement_opportunities=improvement_opportunities,
    )
    return stats, df
