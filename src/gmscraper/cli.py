"""Command-line interface for GMScraper."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from gmscraper.analytics import analyze_places
from gmscraper.charts import generate_charts
from gmscraper.config import AppConfig
from gmscraper.demo import generate_demo_places
from gmscraper.parser import slugify
from gmscraper.report import generate_reports
from gmscraper.scraper import GoogleMapsScraper, ScraperBlockedError
from gmscraper.storage import load_places, save_csv, save_json, save_sqlite


def _setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )


def _save_all_formats(places, data_dir: Path, city_slug: str) -> dict[str, Path]:
    return {
        "csv": save_csv(places, data_dir / f"{city_slug}.csv"),
        "json": save_json(places, data_dir / f"{city_slug}.json"),
        "sqlite": save_sqlite(places, data_dir / f"{city_slug}.db"),
    }


def _cmd_scrape(args: argparse.Namespace) -> int:
    cfg = AppConfig.from_yaml(args.config) if args.config else AppConfig()
    if args.city:
        cfg.city = args.city
    if args.queries:
        cfg.queries = [q.strip() for q in args.queries.split(",") if q.strip()]
    if args.language:
        cfg.language = args.language
    if args.max_results is not None:
        cfg.scraper.max_results_per_query = args.max_results
    if args.headed:
        cfg.scraper.headless = False
    if args.details:
        cfg.scraper.fetch_details = True

    scraper = GoogleMapsScraper(cfg)
    try:
        places = scraper.scrape_city(progress_cb=print)
    except ScraperBlockedError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    city_slug = slugify(cfg.city)
    data_dir = Path(args.output_dir) if args.output_dir else cfg.paths.data_dir
    saved = _save_all_formats(places, data_dir, city_slug)
    print(f"Collected {len(places)} unique places for {cfg.city}.")
    for fmt, path in saved.items():
        print(f"  {fmt.upper()}: {path}")
    return 0


def _cmd_analyze(args: argparse.Namespace) -> int:
    cfg = AppConfig.from_yaml(args.config) if args.config else AppConfig()
    places = load_places(args.input)
    city_name = args.city or (places[0].city if places else cfg.city)
    stats, df = analyze_places(places, city=city_name, settings=cfg.analytics)

    city_slug = slugify(stats.city)
    out_dir = Path(args.output_dir) if args.output_dir else cfg.paths.reports_dir / city_slug
    charts = generate_charts(stats, df, out_dir)
    reports = generate_reports(stats, charts, out_dir)

    print(f"Analysis complete for {stats.city} ({stats.total_places} places):")
    print(f"  Mean rating:   {stats.mean_rating} (median {stats.median_rating})")
    print(f"  Total reviews: {stats.total_reviews}")
    print(f"  Charts:        {len(charts)} generated in {out_dir / 'charts'}")
    print(f"  Markdown:      {reports['markdown']}")
    print(f"  HTML:          {reports['html']}")
    print(f"  JSON:          {reports['json']}")
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    cfg = AppConfig.from_yaml(args.config) if args.config else AppConfig()
    if args.city:
        cfg.city = args.city
    if args.queries:
        cfg.queries = [q.strip() for q in args.queries.split(",") if q.strip()]
    if args.max_results is not None:
        cfg.scraper.max_results_per_query = args.max_results
    if args.headed:
        cfg.scraper.headless = False
    if args.details:
        cfg.scraper.fetch_details = True

    scraper = GoogleMapsScraper(cfg)
    try:
        places = scraper.scrape_city(progress_cb=print)
    except ScraperBlockedError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    city_slug = slugify(cfg.city)
    saved = _save_all_formats(places, cfg.paths.data_dir, city_slug)
    stats, df = analyze_places(places, city=cfg.city, settings=cfg.analytics)
    report_dir = cfg.paths.reports_dir / city_slug
    charts = generate_charts(stats, df, report_dir)
    reports = generate_reports(stats, charts, report_dir)

    print(f"\nDone! {len(places)} unique places for {cfg.city}.")
    print(f"  Data CSV:   {saved['csv']}")
    print(f"  HTML report:{reports['html']}")
    print(f"  MD report:  {reports['markdown']}")
    return 0


def _cmd_demo(args: argparse.Namespace) -> int:
    cfg = AppConfig()
    places = generate_demo_places(city=args.city, count=args.count, seed=args.seed)
    city_slug = f"{slugify(args.city)}_demo"

    data_dir = Path(args.data_dir) if args.data_dir else cfg.paths.data_dir
    report_dir = Path(args.output_dir) if args.output_dir else cfg.paths.reports_dir / city_slug

    saved = _save_all_formats(places, data_dir, city_slug)
    stats, df = analyze_places(places, city=args.city, settings=cfg.analytics)
    charts = generate_charts(stats, df, report_dir)
    reports = generate_reports(stats, charts, report_dir)

    print(f"Demo pipeline completed for {args.city} ({len(places)} places):")
    print(f"  CSV:      {saved['csv']}")
    print(f"  SQLite:   {saved['sqlite']}")
    print(f"  HTML:     {reports['html']}")
    print(f"  Markdown: {reports['markdown']}")
    print(f"  Charts:   {len(charts)} files in {report_dir / 'charts'}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gmscraper",
        description="Google Maps city data scraper (Playwright) & statistical analyzer.",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable debug logging")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # scrape
    p_scrape = subparsers.add_parser("scrape", help="Scrape places for a city from Google Maps")
    p_scrape.add_argument("--config", help="Path to YAML config file")
    p_scrape.add_argument("--city", help="Target city name (overrides config)")
    p_scrape.add_argument("--queries", help="Comma-separated search queries (overrides config)")
    p_scrape.add_argument("--language", help="Google Maps language, e.g. 'ru' or 'en'")
    p_scrape.add_argument("--max-results", type=int, help="Max results per query")
    p_scrape.add_argument("--headed", action="store_true", help="Run Chromium in visible mode")
    p_scrape.add_argument(
        "--details",
        action="store_true",
        help="Click into each card to fetch phone, website, and full address",
    )
    p_scrape.add_argument("--output-dir", help="Directory for CSV/JSON/SQLite output")
    p_scrape.set_defaults(func=_cmd_scrape)

    # analyze
    p_analyze = subparsers.add_parser("analyze", help="Analyze a scraped CSV/JSON/SQLite dataset")
    p_analyze.add_argument("--input", required=True, help="Path to .csv, .json, or .db file")
    p_analyze.add_argument("--config", help="Optional YAML config for analytics thresholds")
    p_analyze.add_argument("--city", help="Override city name in report")
    p_analyze.add_argument("--output-dir", help="Directory for charts and reports")
    p_analyze.set_defaults(func=_cmd_analyze)

    # run
    p_run = subparsers.add_parser("run", help="Scrape city data and immediately generate reports")
    p_run.add_argument("--config", help="Path to YAML config file")
    p_run.add_argument("--city", help="Target city name")
    p_run.add_argument("--queries", help="Comma-separated search queries")
    p_run.add_argument("--max-results", type=int, help="Max results per query")
    p_run.add_argument("--headed", action="store_true", help="Run Chromium in visible mode")
    p_run.add_argument("--details", action="store_true", help="Fetch detailed card info")
    p_run.set_defaults(func=_cmd_run)

    # demo
    p_demo = subparsers.add_parser(
        "demo",
        help="Generate synthetic city data and run the full analytics + report pipeline",
    )
    p_demo.add_argument("--city", default="Warsaw", help="City name for demo dataset")
    p_demo.add_argument("--count", type=int, default=160, help="Number of synthetic places")
    p_demo.add_argument("--seed", type=int, default=42, help="Random seed")
    p_demo.add_argument("--data-dir", help="Directory for demo CSV/JSON/SQLite")
    p_demo.add_argument("--output-dir", help="Directory for demo reports and charts")
    p_demo.set_defaults(func=_cmd_demo)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _setup_logging(args.verbose)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
