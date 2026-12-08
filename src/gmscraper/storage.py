"""Persistence helpers for saving and loading scraped places (CSV, JSON, SQLite)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pandas as pd

from gmscraper.models import Place

_CSV_COLUMNS = [
    "place_id",
    "name",
    "city",
    "query",
    "category",
    "rating",
    "reviews_count",
    "price_level",
    "price_raw",
    "address",
    "phone",
    "website",
    "latitude",
    "longitude",
    "url",
    "scraped_at",
]


def places_to_dataframe(places: list[Place]) -> pd.DataFrame:
    """Convert a list of Place models to a normalized pandas DataFrame."""
    if not places:
        return pd.DataFrame(columns=_CSV_COLUMNS)
    rows = [p.model_dump(mode="json") for p in places]
    df = pd.DataFrame(rows)
    for col in _CSV_COLUMNS:
        if col not in df.columns:
            df[col] = None
    return df[_CSV_COLUMNS]


def save_csv(places: list[Place], path: str | Path) -> Path:
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df = places_to_dataframe(places)
    df.to_csv(out_path, index=False, encoding="utf-8")
    return out_path


def save_json(places: list[Place], path: str | Path) -> Path:
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = [p.model_dump(mode="json") for p in places]
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path


def save_sqlite(places: list[Place], db_path: str | Path) -> Path:
    out_path = Path(db_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(out_path)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS places (
                place_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                city TEXT NOT NULL,
                query TEXT NOT NULL,
                category TEXT,
                rating REAL,
                reviews_count INTEGER,
                price_level INTEGER,
                price_raw TEXT,
                address TEXT,
                phone TEXT,
                website TEXT,
                latitude REAL,
                longitude REAL,
                url TEXT,
                scraped_at TEXT NOT NULL
            )
            """
        )
        rows = [
            (
                p.place_id,
                p.name,
                p.city,
                p.query,
                p.category,
                p.rating,
                p.reviews_count,
                p.price_level,
                p.price_raw,
                p.address,
                p.phone,
                p.website,
                p.latitude,
                p.longitude,
                p.url,
                p.scraped_at.isoformat(),
            )
            for p in places
        ]
        conn.executemany(
            """
            INSERT OR REPLACE INTO places (
                place_id, name, city, query, category, rating, reviews_count,
                price_level, price_raw, address, phone, website, latitude,
                longitude, url, scraped_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        conn.commit()
    finally:
        conn.close()
    return out_path


def load_places(path: str | Path) -> list[Place]:
    """Load places from CSV, JSON, or SQLite based on file extension."""
    src = Path(path)
    if not src.exists():
        raise FileNotFoundError(f"Data file not found: {src}")

    suffix = src.suffix.lower()
    if suffix == ".json":
        raw = json.loads(src.read_text(encoding="utf-8"))
        return [Place.model_validate(item) for item in raw]

    if suffix in {".db", ".sqlite", ".sqlite3"}:
        conn = sqlite3.connect(src)
        try:
            df = pd.read_sql_query("SELECT * FROM places", conn)
        finally:
            conn.close()
    elif suffix == ".csv":
        df = pd.read_csv(src)
    else:
        raise ValueError(f"Unsupported file format: {suffix}. Use .csv, .json, or .db")

    places: list[Place] = []
    for record in df.to_dict(orient="records"):
        cleaned = {k: (None if pd.isna(v) else v) for k, v in record.items()}
        if cleaned.get("reviews_count") is not None:
            cleaned["reviews_count"] = int(cleaned["reviews_count"])
        if cleaned.get("price_level") is not None:
            cleaned["price_level"] = int(cleaned["price_level"])
        places.append(Place.model_validate(cleaned))
    return places
