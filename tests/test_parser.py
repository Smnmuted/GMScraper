"""Tests for Google Maps text and URL parsing helpers."""

import pytest

from gmscraper.parser import (
    extract_coordinates_from_url,
    extract_place_id,
    parse_price,
    parse_rating,
    parse_reviews_count,
    slugify,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("4.7 (1,234)", 4.7),
        ("4,8 (512)", 4.8),
        ("5.0", 5.0),
        ("No reviews", None),
        ("6.5", None),
        ("", None),
    ],
)
def test_parse_rating(text: str, expected: float | None) -> None:
    assert parse_rating(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("4.7 (1,234)", 1234),
        ("4,8 (1\u00a0250)", 1250),
        ("4.6 (2.5K)", 2500),
        ("4,5 (1,2 тыс.)", 1200),
        ("4.9 (1.5M)", 1_500_000),
        ("540 отзывов", 540),
        ("Нет отзывов", None),
    ],
)
def test_parse_reviews_count(text: str, expected: int | None) -> None:
    assert parse_reviews_count(text) == expected


@pytest.mark.parametrize(
    ("text", "expected_level", "expected_raw"),
    [
        ("Кофейня · $$", 2, "$$"),
        ("Restaurant · €€€", 3, "€€€"),
        ("₴₴₴₴", 4, "₴₴₴₴"),
        ("50–100 zł", None, "50–100 zł"),
        ("Без цены", None, None),
    ],
)
def test_parse_price(text: str, expected_level: int | None, expected_raw: str | None) -> None:
    level, raw = parse_price(text)
    assert level == expected_level
    assert raw == expected_raw


def test_extract_coordinates_prefers_pin_over_viewport() -> None:
    url = (
        "https://www.google.com/maps/place/Test/@52.1000,21.0000,15z/"
        "data=!3m1!4b1!4m6!3m5!1s0x471ecc669a869f01:0x72f0be2a88ead3fc!8m2!3d52.2297!4d21.0122"
    )
    lat, lng = extract_coordinates_from_url(url)
    assert lat == pytest.approx(52.2297)
    assert lng == pytest.approx(21.0122)


def test_extract_coordinates_falls_back_to_at_pattern() -> None:
    url = "https://www.google.com/maps/place/Test/@50.4501,30.5234,17z"
    assert extract_coordinates_from_url(url) == (pytest.approx(50.4501), pytest.approx(30.5234))


def test_extract_place_id_hex_and_fallback() -> None:
    url = "https://www.google.com/maps/place/Test/data=!1s0x471ECC669A869F01:0x72F0BE2A88EAD3FC"
    assert extract_place_id(url, "Test", "Warsaw") == "0x471ecc669a869f01:0x72f0be2a88ead3fc"

    h1 = extract_place_id(None, "Cafe A", "Warsaw", "Main St 1")
    h2 = extract_place_id(None, "cafe a", "warsaw", "main st 1")
    assert h1.startswith("hash:")
    assert h1 == h2


def test_slugify() -> None:
    assert slugify("New York City!") == "new_york_city"
    assert slugify("Санкт-Петербург") == "санкт_петербург"
