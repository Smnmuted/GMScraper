"""Markdown, HTML, and JSON report generation for city statistics."""

from __future__ import annotations

import html
from pathlib import Path

from gmscraper.models import CityStatistics, RankedPlace


def _fmt_num(value: float | int | None, digits: int = 2) -> str:
    if value is None:
        return "—"
    if isinstance(value, int):
        return f"{value:,}".replace(",", " ")
    return f"{value:.{digits}f}"


def _ranked_table_md(items: list[RankedPlace]) -> list[str]:
    if not items:
        return ["_Недостаточно данных для формирования списка._"]
    lines = [
        "| # | Название | Категория | Рейтинг | Отзывы | Байесовский балл | Цена |",
        "|---:|---|---|---:|---:|---:|:---:|",
    ]
    for idx, p in enumerate(items, start=1):
        price = "$" * p.price_level if p.price_level else "—"
        cat = p.category or "—"
        name = f"[{p.name}]({p.url})" if p.url else p.name
        lines.append(
            f"| {idx} | {name} | {cat} | {p.rating:.2f} | {_fmt_num(p.reviews_count)} "
            f"| {p.bayesian_score:.3f} | {price} |"
        )
    return lines


def _ranked_table_html(items: list[RankedPlace]) -> str:
    if not items:
        return '<p class="muted">Недостаточно данных для формирования списка.</p>'
    rows = []
    for idx, p in enumerate(items, start=1):
        price = "$" * p.price_level if p.price_level else "—"
        cat = html.escape(p.category or "—")
        safe_name = html.escape(p.name)
        name_cell = (
            f'<a href="{html.escape(p.url)}" target="_blank" rel="noopener">{safe_name}</a>'
            if p.url
            else safe_name
        )
        rows.append(
            f"<tr><td>{idx}</td><td>{name_cell}</td><td>{cat}</td>"
            f"<td><strong>{p.rating:.2f}</strong></td>"
            f"<td>{_fmt_num(p.reviews_count)}</td>"
            f"<td>{p.bayesian_score:.3f}</td><td>{price}</td></tr>"
        )
    return (
        "<table><thead><tr>"
        "<th>#</th><th>Название</th><th>Категория</th><th>Рейтинг</th>"
        "<th>Отзывы</th><th>Байес</th><th>Цена</th>"
        "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>"
    )


def generate_reports(
    stats: CityStatistics,
    charts: dict[str, Path],
    output_dir: str | Path,
) -> dict[str, Path]:
    """Write stats.json, report.md, and report.html into output_dir."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    json_path = out / "stats.json"
    json_path.write_text(stats.model_dump_json(indent=2), encoding="utf-8")

    md_path = out / "report.md"
    md_path.write_text(_build_markdown(stats, charts, out), encoding="utf-8")

    html_path = out / "report.html"
    html_path.write_text(_build_html(stats, charts, out), encoding="utf-8")

    return {"json": json_path, "markdown": md_path, "html": html_path}


def _rel_chart(chart_path: Path, base_dir: Path) -> str:
    try:
        return chart_path.relative_to(base_dir).as_posix()
    except ValueError:
        return chart_path.as_posix()


def _build_markdown(stats: CityStatistics, charts: dict[str, Path], base_dir: Path) -> str:
    lines: list[str] = [
        f"# Статистический отчёт Google Maps: {stats.city}",
        "",
        f"_Сформировано: {stats.generated_at.strftime('%Y-%m-%d %H:%M UTC')}_",
        "",
        "## Ключевые показатели",
        "",
        "| Метрика | Значение |",
        "|---|---:|",
        f"| Всего уникальных мест | {_fmt_num(stats.total_places)} |",
        f"| Уникальных категорий | {_fmt_num(stats.unique_categories)} |",
        f"| Мест с рейтингом | {_fmt_num(stats.rated_places)} ({stats.rated_share_pct:.1f}%) |",
        f"| Средний рейтинг | {_fmt_num(stats.mean_rating)} |",
        f"| Медианный рейтинг | {_fmt_num(stats.median_rating)} |",
        f"| Стандартное отклонение рейтинга | {_fmt_num(stats.std_rating)} |",
        f"| Всего отзывов | {_fmt_num(stats.total_reviews)} |",
        f"| Медиана отзывов на место | {_fmt_num(stats.median_reviews, 1)} |",
        f"| Корреляция рейтинг ↔ отзывы (Spearman) | {_fmt_num(stats.rating_reviews_spearman, 3)} |",
        f"| Корреляция рейтинг ↔ log(отзывы) (Pearson) | {_fmt_num(stats.rating_reviews_pearson, 3)} |",
        "",
    ]

    if "rating_distribution" in charts:
        lines.extend(
            [
                "## Распределение рейтингов",
                "",
                f"![Распределение рейтингов]({_rel_chart(charts['rating_distribution'], base_dir)})",
                "",
            ]
        )

    lines.extend(["## Статистика по категориям", ""])
    if stats.by_category:
        lines.extend(
            [
                "| Категория | Мест | Доля | Средний рейтинг | Медиана рейтинга | Всего отзывов | Медиана отзывов |",
                "|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for cat in stats.by_category[:20]:
            lines.append(
                f"| {cat.category} | {cat.count} | {cat.share_pct:.1f}% "
                f"| {_fmt_num(cat.mean_rating)} | {_fmt_num(cat.median_rating)} "
                f"| {_fmt_num(cat.total_reviews)} | {_fmt_num(cat.median_reviews, 1)} |"
            )
        lines.append("")
    if "category_breakdown" in charts:
        lines.extend(
            [
                f"![Топ категорий]({_rel_chart(charts['category_breakdown'], base_dir)})",
                "",
            ]
        )

    if stats.by_price:
        lines.extend(
            [
                "## Анализ ценовых сегментов",
                "",
                "| Сегмент | Мест | Доля | Средний рейтинг | Медиана рейтинга | Медиана отзывов |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
        for p in stats.by_price:
            lines.append(
                f"| {p.label} | {p.count} | {p.share_pct:.1f}% "
                f"| {_fmt_num(p.mean_rating)} | {_fmt_num(p.median_rating)} "
                f"| {_fmt_num(p.median_reviews, 1)} |"
            )
        lines.append("")
        if "price_analysis" in charts:
            lines.extend(
                [
                    f"![Анализ цен]({_rel_chart(charts['price_analysis'], base_dir)})",
                    "",
                ]
            )

    if "rating_vs_reviews" in charts:
        lines.extend(
            [
                "## Связь рейтинга и количества отзывов",
                "",
                f"![Рейтинг vs Отзывы]({_rel_chart(charts['rating_vs_reviews'], base_dir)})",
                "",
            ]
        )

    lines.extend(
        [
            f"## Топ мест по байесовскому рейтингу (m = {stats.bayesian_min_reviews})",
            "",
            *_ranked_table_md(stats.top_bayesian),
            "",
        ]
    )
    if "top_places_bayesian" in charts:
        lines.extend(
            [
                f"![Топ по байесовскому рейтингу]({_rel_chart(charts['top_places_bayesian'], base_dir)})",
                "",
            ]
        )

    lines.extend(
        [
            "## «Скрытые жемчужины» (высокий рейтинг, умеренное число отзывов)",
            "",
            *_ranked_table_md(stats.hidden_gems),
            "",
            "## Самые обсуждаемые места",
            "",
            *_ranked_table_md(stats.most_reviewed),
            "",
            "## Популярные места с рейтингом ниже среднего по городу",
            "",
            *_ranked_table_md(stats.improvement_opportunities),
            "",
            "## Полнота собранных данных",
            "",
            "| Поле | Заполнено |",
            "|---|---:|",
        ]
    )
    for field, pct in stats.completeness.items():
        lines.append(f"| `{field}` | {pct:.1f}% |")
    lines.append("")

    return "\n".join(lines)


def _build_html(stats: CityStatistics, charts: dict[str, Path], base_dir: Path) -> str:
    city_esc = html.escape(stats.city)

    def img_block(key: str, alt: str) -> str:
        if key not in charts:
            return ""
        src = html.escape(_rel_chart(charts[key], base_dir))
        return f'<div class="chart-card"><img src="{src}" alt="{html.escape(alt)}" loading="lazy" /></div>'

    cat_rows = "".join(
        f"<tr><td>{html.escape(c.category)}</td><td>{c.count}</td><td>{c.share_pct:.1f}%</td>"
        f"<td>{_fmt_num(c.mean_rating)}</td><td>{_fmt_num(c.median_rating)}</td>"
        f"<td>{_fmt_num(c.total_reviews)}</td><td>{_fmt_num(c.median_reviews, 1)}</td></tr>"
        for c in stats.by_category[:20]
    )

    price_rows = "".join(
        f"<tr><td>{html.escape(p.label)}</td><td>{p.count}</td><td>{p.share_pct:.1f}%</td>"
        f"<td>{_fmt_num(p.mean_rating)}</td><td>{_fmt_num(p.median_rating)}</td>"
        f"<td>{_fmt_num(p.median_reviews, 1)}</td></tr>"
        for p in stats.by_price
    )

    comp_bars = "".join(
        f'<div class="bar-row"><span>{html.escape(k)}</span>'
        f'<div class="bar-track"><div class="bar-fill" style="width:{pct:.1f}%"></div></div>'
        f"<strong>{pct:.1f}%</strong></div>"
        for k, pct in stats.completeness.items()
    )

    price_section = ""
    if stats.by_price:
        price_section = f"""
        <section>
          <h2>Анализ ценовых сегментов</h2>
          <table>
            <thead><tr><th>Сегмент</th><th>Мест</th><th>Доля</th><th>Средний рейтинг</th><th>Медиана</th><th>Медиана отзывов</th></tr></thead>
            <tbody>{price_rows}</tbody>
          </table>
          {img_block("price_analysis", "Анализ ценовых сегментов")}
        </section>
        """

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>GMScraper — Отчёт по городу {city_esc}</title>
  <style>
    :root {{
      --bg: #0f172a;
      --panel: #1e293b;
      --border: #334155;
      --text: #f1f5f9;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --gold: #f59e0b;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.55;
    }}
    main {{ max-width: 1120px; margin: 0 auto; padding: 2rem 1.25rem 4rem; }}
    header {{ margin-bottom: 2rem; border-bottom: 1px solid var(--border); padding-bottom: 1rem; }}
    h1 {{ margin: 0 0 0.35rem; font-size: 1.9rem; }}
    h2 {{ margin: 2.2rem 0 0.9rem; font-size: 1.35rem; color: var(--accent); }}
    .muted {{ color: var(--muted); }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(185px, 1fr));
      gap: 0.9rem;
    }}
    .kpi {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 1rem 1.1rem;
    }}
    .kpi .label {{ font-size: 0.82rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }}
    .kpi .value {{ font-size: 1.55rem; font-weight: 700; margin-top: 0.25rem; }}
    .chart-card {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 0.75rem;
      margin: 1rem 0;
      text-align: center;
    }}
    .chart-card img {{ max-width: 100%; height: auto; border-radius: 8px; }}
    table {{
      width: 100%;
      border-collapse: collapse;
      background: var(--panel);
      border-radius: 12px;
      overflow: hidden;
      margin: 0.75rem 0 1.2rem;
      font-size: 0.93rem;
    }}
    th, td {{ padding: 0.65rem 0.8rem; border-bottom: 1px solid var(--border); text-align: left; }}
    th {{ background: rgba(15, 23, 42, 0.55); color: var(--muted); font-weight: 600; }}
    tr:last-child td {{ border-bottom: none; }}
    a {{ color: var(--accent); text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    .bar-row {{
      display: grid;
      grid-template-columns: 140px 1fr 60px;
      align-items: center;
      gap: 0.75rem;
      margin: 0.45rem 0;
    }}
    .bar-track {{
      height: 10px;
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 999px;
      overflow: hidden;
    }}
    .bar-fill {{ height: 100%; background: var(--accent); }}
  </style>
</head>
<body>
  <main>
    <header>
      <h1>Статистика Google Maps: {city_esc}</h1>
      <p class="muted">Сформировано GMScraper · {stats.generated_at.strftime('%Y-%m-%d %H:%M UTC')}</p>
    </header>

    <section class="kpi-grid">
      <div class="kpi"><div class="label">Уникальных мест</div><div class="value">{_fmt_num(stats.total_places)}</div></div>
      <div class="kpi"><div class="label">Категорий</div><div class="value">{_fmt_num(stats.unique_categories)}</div></div>
      <div class="kpi"><div class="label">Средний рейтинг</div><div class="value">★ {_fmt_num(stats.mean_rating)}</div></div>
      <div class="kpi"><div class="label">Медианный рейтинг</div><div class="value">★ {_fmt_num(stats.median_rating)}</div></div>
      <div class="kpi"><div class="label">Всего отзывов</div><div class="value">{_fmt_num(stats.total_reviews)}</div></div>
      <div class="kpi"><div class="label">Spearman (рейтинг ↔ отзывы)</div><div class="value">{_fmt_num(stats.rating_reviews_spearman, 3)}</div></div>
    </section>

    <section>
      <h2>Распределение рейтингов</h2>
      {img_block("rating_distribution", "Распределение рейтингов")}
    </section>

    <section>
      <h2>Статистика по категориям</h2>
      <table>
        <thead><tr><th>Категория</th><th>Мест</th><th>Доля</th><th>Средний</th><th>Медиана</th><th>Отзывов</th><th>Медиана отзывов</th></tr></thead>
        <tbody>{cat_rows}</tbody>
      </table>
      {img_block("category_breakdown", "Категории")}
    </section>

    {price_section}

    <section>
      <h2>Рейтинг и популярность (отзывы)</h2>
      {img_block("rating_vs_reviews", "Рейтинг против отзывов")}
    </section>

    <section>
      <h2>Топ мест по байесовскому рейтингу (m = {stats.bayesian_min_reviews})</h2>
      {_ranked_table_html(stats.top_bayesian)}
      {img_block("top_places_bayesian", "Топ мест по байесовскому рейтингу")}
    </section>

    <section>
      <h2>«Скрытые жемчужины»</h2>
      {_ranked_table_html(stats.hidden_gems)}
    </section>

    <section>
      <h2>Самые обсуждаемые места</h2>
      {_ranked_table_html(stats.most_reviewed)}
    </section>

    <section>
      <h2>Популярные места с рейтингом ниже среднего</h2>
      {_ranked_table_html(stats.improvement_opportunities)}
    </section>

    <section>
      <h2>Полнота данных</h2>
      {comp_bars}
    </section>
  </main>
</body>
</html>
"""
