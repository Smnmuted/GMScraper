"""Tests for statistical analysis and Bayesian ranking."""

import pytest

from gmscraper.analytics import analyze_places, compute_bayesian_score
from gmscraper.config import AnalyticsSettings
from gmscraper.demo import generate_demo_places
from gmscraper.models import Place


def test_bayesian_score_penalizes_low_review_count() -> None:
    # A 5.0 place with 2 reviews should rank below a 4.85 place with 500 reviews (global mean 4.3)
    s_small = compute_bayesian_score(rating=5.0, reviews_count=2, global_mean=4.3, min_reviews=30)
    s_large = compute_bayesian_score(rating=4.85, reviews_count=500, global_mean=4.3, min_reviews=30)
    assert s_large > s_small
    assert 4.3 < s_small < 4.4


def test_analyze_empty_dataset() -> None:
    stats, df = analyze_places([], city="EmptyTown")
    assert stats.city == "EmptyTown"
    assert stats.total_places == 0
    assert stats.mean_rating is None
    assert df.empty


def test_analyze_demo_dataset() -> None:
    places = generate_demo_places(city="Warsaw", count=120, seed=7)
    stats, df = analyze_places(places, settings=AnalyticsSettings(bayesian_min_reviews=25, top_n=5))

    assert stats.city == "Warsaw"
    assert stats.total_places == 120
    assert stats.rated_places > 100
    assert 3.5 <= (stats.mean_rating or 0) <= 4.9
    assert len(stats.by_category) >= 4
    assert sum(c.count for c in stats.by_category) == 120
    assert len(stats.by_price) >= 3
    assert len(stats.top_bayesian) == 5
    assert len(stats.most_reviewed) == 5
    assert stats.completeness["rating"] > 80.0
    assert "bayesian_score" in df.columns


def test_top_bayesian_is_sorted_descending() -> None:
    places = [
        Place(place_id="1", name="LowVolPerfect", city="X", query="q", category="Cafe", rating=5.0, reviews_count=3),
        Place(place_id="2", name="HighVolGreat", city="X", query="q", category="Cafe", rating=4.9, reviews_count=800),
        Place(place_id="3", name="MidPlace", city="X", query="q", category="Cafe", rating=4.2, reviews_count=200),
    ]
    stats, _ = analyze_places(places, settings=AnalyticsSettings(bayesian_min_reviews=50))
    assert stats.top_bayesian[0].name == "HighVolGreat"
    assert stats.top_bayesian[0].bayesian_score == pytest.approx(
        max(p.bayesian_score for p in stats.top_bayesian)
    )
