"""Tests for storage round-trips, chart generation, report output, and CLI."""

from pathlib import Path

from gmscraper.analytics import analyze_places
from gmscraper.charts import generate_charts
from gmscraper.cli import main as cli_main
from gmscraper.demo import generate_demo_places
from gmscraper.report import generate_reports
from gmscraper.storage import load_places, save_csv, save_json, save_sqlite


def test_storage_roundtrip_all_formats(tmp_path: Path) -> None:
    places = generate_demo_places(city="Krakow", count=25, seed=11)

    csv_path = save_csv(places, tmp_path / "krakow.csv")
    json_path = save_json(places, tmp_path / "krakow.json")
    db_path = save_sqlite(places, tmp_path / "krakow.db")

    for path in (csv_path, json_path, db_path):
        loaded = load_places(path)
        assert len(loaded) == 25
        assert {p.place_id for p in loaded} == {p.place_id for p in places}


def test_charts_and_reports_generation(tmp_path: Path) -> None:
    places = generate_demo_places(city="Gdansk", count=90, seed=99)
    stats, df = analyze_places(places)

    charts = generate_charts(stats, df, tmp_path)
    expected_keys = {
        "rating_distribution",
        "category_breakdown",
        "rating_vs_reviews",
        "price_analysis",
        "top_places_bayesian",
    }
    assert expected_keys.issubset(charts.keys())
    for chart_path in charts.values():
        assert chart_path.exists()
        assert chart_path.stat().st_size > 1000

    reports = generate_reports(stats, charts, tmp_path)
    assert reports["json"].exists()
    assert reports["markdown"].exists()
    assert reports["html"].exists()

    md_text = reports["markdown"].read_text(encoding="utf-8")
    html_text = reports["html"].read_text(encoding="utf-8")
    assert "Gdansk" in md_text
    assert "Gdansk" in html_text
    assert "charts/rating_distribution.png" in md_text
    assert "charts/rating_distribution.png" in html_text


def test_cli_demo_and_analyze(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    report_dir = tmp_path / "report_demo"

    rc = cli_main(
        [
            "demo",
            "--city",
            "Prague",
            "--count",
            "60",
            "--data-dir",
            str(data_dir),
            "--output-dir",
            str(report_dir),
        ]
    )
    assert rc == 0
    assert (report_dir / "report.html").exists()
    assert (report_dir / "report.md").exists()

    reanalyze_dir = tmp_path / "reanalyzed"
    rc2 = cli_main(
        [
            "analyze",
            "--input",
            str(data_dir / "prague_demo.csv"),
            "--output-dir",
            str(reanalyze_dir),
        ]
    )
    assert rc2 == 0
    assert (reanalyze_dir / "stats.json").exists()
