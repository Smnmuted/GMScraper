"""Realistic synthetic city dataset generator for testing and demos."""

from __future__ import annotations

import random

from gmscraper.models import Place
from gmscraper.parser import extract_place_id

_CATEGORY_PROFILES = [
    ("Кофейня", "кофейня", 4.55, 0.28, (1, 2), ["Roasters", "Espresso Bar", "Coffee Lab", "Brew", "Bean"]),
    ("Ресторан", "ресторан", 4.35, 0.36, (2, 4), ["Bistro", "Kitchen", "Trattoria", "House", "Garden"]),
    ("Пекарня", "пекарня", 4.60, 0.25, (1, 2), ["Bakery", "Croissant", "Artisan Bread", "Patisserie", "Oven"]),
    ("Бар", "бар", 4.40, 0.34, (2, 3), ["Craft Bar", "Taproom", "Lounge", "Pub", "Cocktail Club"]),
    ("Пиццерия", "пиццерия", 4.30, 0.38, (1, 3), ["Pizzeria", "Napoli", "Forno", "Slice", "Roma"]),
    ("Фастфуд", "фастфуд", 3.95, 0.45, (1, 2), ["Burger", "Grill", "Express", "Street Food", "Kebab"]),
]

_PREFIXES = [
    "Urban", "Nordic", "Old Town", "Central", "Green", "Velvet", "Copper", "Sunny",
    "Royal", "Local", "Golden", "Modern", "Corner", "River", "Secret", "Grand",
]

_STREETS = [
    "Main St", "Central Ave", "Park Rd", "Market Sq", "Station St", "River Blvd",
    "Old Town Ln", "Garden St", "University Ave", "Harbor Rd",
]


def generate_demo_places(
    city: str = "Warsaw",
    count: int = 160,
    seed: int = 42,
) -> list[Place]:
    """Generate a reproducible synthetic Google Maps dataset for a given city."""
    rng = random.Random(seed)
    places: list[Place] = []

    base_lat, base_lng = 52.2297, 21.0122

    for idx in range(count):
        category, query, mean_r, std_r, (p_min, p_max), suffixes = rng.choice(_CATEGORY_PROFILES)
        name = f"{rng.choice(_PREFIXES)} {rng.choice(suffixes)} #{idx + 1}"

        # ~95% have ratings
        has_rating = rng.random() < 0.95
        rating = None
        reviews_count = None
        if has_rating:
            raw_r = rng.gauss(mean_r, std_r)
            rating = round(min(5.0, max(2.1, raw_r)), 1)
            # Heavy-tailed review count (log-normal)
            reviews_count = max(1, int(round(rng.lognormvariate(4.4, 1.35))))

        price_level = rng.randint(p_min, p_max) if rng.random() < 0.78 else None
        price_raw = "$" * price_level if price_level else None
        address = f"{rng.choice(_STREETS)}, {rng.randint(1, 140)}, {city}"
        lat = round(base_lat + rng.uniform(-0.06, 0.06), 6)
        lng = round(base_lng + rng.uniform(-0.08, 0.08), 6)
        url = f"https://www.google.com/maps/place/{name.replace(' ', '+')}/@{lat},{lng},16z"
        place_id = extract_place_id(url, name=name, city=city, address=address)

        places.append(
            Place(
                place_id=place_id,
                name=name,
                city=city,
                query=query,
                category=category,
                rating=rating,
                reviews_count=reviews_count,
                price_level=price_level,
                price_raw=price_raw,
                address=address,
                phone=f"+48 {rng.randint(500, 799)} {rng.randint(100, 999)} {rng.randint(100, 999)}"
                if rng.random() < 0.72
                else None,
                website=f"https://example-{idx + 1}.com" if rng.random() < 0.65 else None,
                latitude=lat,
                longitude=lng,
                url=url,
            )
        )

    return places
