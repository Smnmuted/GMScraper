"""Matplotlib chart generation for city Google Maps statistics."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from gmscraper.models import CityStatistics

_PALETTE = {
    "bg": "#0f172a",
    "panel": "#1e293b",
    "text": "#f1f5f9",
    "muted": "#94a3b8",
    "grid": "#334155",
    "primary": "#38bdf8",
    "accent": "#f59e0b",
    "success": "#34d399",
    "danger": "#f87171",
    "purple": "#a78bfa",
}


def _apply_style() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": _PALETTE["bg"],
            "axes.facecolor": _PALETTE["panel"],
            "axes.edgecolor": _PALETTE["grid"],
            "axes.labelcolor": _PALETTE["text"],
            "text.color": _PALETTE["text"],
            "xtick.color": _PALETTE["muted"],
            "ytick.color": _PALETTE["muted"],
            "grid.color": _PALETTE["grid"],
            "grid.alpha": 0.45,
            "font.size": 10,
            "axes.titlesize": 13,
            "axes.titleweight": "bold",
            "text.parse_math": False,
        }
    )


def generate_charts(
    stats: CityStatistics,
    df: pd.DataFrame,
    output_dir: str | Path,
) -> dict[str, Path]:
    """Generate all available statistical charts and return a mapping of chart key -> path."""
    _apply_style()
    charts_dir = Path(output_dir) / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)
    generated: dict[str, Path] = {}

    if df.empty:
        return generated

    # 1. Rating distribution
    rated = df["rating"].dropna()
    if len(rated) >= 2:
        path = charts_dir / "rating_distribution.png"
        fig, ax = plt.subplots(figsize=(9, 5), dpi=150)
        bins = np.linspace(max(1.0, float(rated.min()) - 0.1), 5.0, 21)
        ax.hist(rated, bins=bins, color=_PALETTE["primary"], alpha=0.82, edgecolor=_PALETTE["bg"])
        if stats.mean_rating is not None:
            ax.axvline(
                stats.mean_rating,
                color=_PALETTE["accent"],
                linestyle="--",
                linewidth=2,
                label=f"Среднее: {stats.mean_rating:.2f}",
            )
        if stats.median_rating is not None:
            ax.axvline(
                stats.median_rating,
                color=_PALETTE["success"],
                linestyle="-",
                linewidth=2,
                label=f"Медиана: {stats.median_rating:.2f}",
            )
        ax.set_title(f"{stats.city}: распределение рейтингов (n={len(rated)})")
        ax.set_xlabel("Рейтинг Google Maps")
        ax.set_ylabel("Количество мест")
        ax.grid(axis="y")
        ax.legend(facecolor=_PALETTE["bg"], edgecolor=_PALETTE["grid"])
        fig.tight_layout()
        fig.savefig(path)
        plt.close(fig)
        generated["rating_distribution"] = path

    # 2. Category breakdown (top 12 categories)
    if stats.by_category:
        top_cats = stats.by_category[:12]
        path = charts_dir / "category_breakdown.png"
        fig, ax = plt.subplots(figsize=(10, max(4.5, len(top_cats) * 0.45)), dpi=150)
        labels = [c.category[:32] for c in top_cats][::-1]
        counts = [c.count for c in top_cats][::-1]
        ratings = [c.mean_rating for c in top_cats][::-1]

        bars = ax.barh(labels, counts, color=_PALETTE["primary"], alpha=0.85)
        max_count = max(counts) if counts else 1
        for bar, r in zip(bars, ratings):
            width = bar.get_width()
            rating_txt = f"★ {r:.2f}" if r is not None else "n/a"
            ax.text(
                width + max_count * 0.015,
                bar.get_y() + bar.get_height() / 2,
                f"{int(width)}  ({rating_txt})",
                va="center",
                color=_PALETTE["text"],
                fontsize=9,
            )
        ax.set_xlim(0, max_count * 1.24)
        ax.set_title(f"{stats.city}: топ категорий по количеству мест и среднему рейтингу")
        ax.set_xlabel("Количество мест")
        ax.grid(axis="x")
        fig.tight_layout()
        fig.savefig(path)
        plt.close(fig)
        generated["category_breakdown"] = path

    # 3. Rating vs Reviews scatter (log scale)
    scatter_df = df[df["rating"].notna() & df["reviews_count"].notna() & (df["reviews_count"] > 0)]
    if len(scatter_df) >= 3:
        path = charts_dir / "rating_vs_reviews.png"
        fig, ax = plt.subplots(figsize=(9.5, 5.5), dpi=150)
        x = scatter_df["reviews_count"].astype(float)
        y = scatter_df["rating"].astype(float)
        colors = scatter_df["price_level"].fillna(0).astype(int)

        sc = ax.scatter(
            x,
            y,
            c=colors,
            cmap="viridis",
            alpha=0.78,
            s=48,
            edgecolors=_PALETTE["bg"],
            linewidth=0.5,
        )
        ax.set_xscale("log")
        if stats.mean_rating is not None:
            ax.axhline(
                stats.mean_rating,
                color=_PALETTE["accent"],
                linestyle="--",
                linewidth=1.4,
                label=f"Средний рейтинг ({stats.mean_rating:.2f})",
            )
        if stats.median_reviews is not None and stats.median_reviews > 0:
            ax.axvline(
                stats.median_reviews,
                color=_PALETTE["purple"],
                linestyle=":",
                linewidth=1.5,
                label=f"Медиана отзывов ({stats.median_reviews:.0f})",
            )

        corr_info = ""
        if stats.rating_reviews_spearman is not None:
            corr_info = f" | Spearman r = {stats.rating_reviews_spearman:+.2f}"
        ax.set_title(f"{stats.city}: рейтинг vs количество отзывов{corr_info}")
        ax.set_xlabel("Количество отзывов (лог. шкала)")
        ax.set_ylabel("Рейтинг")
        ax.grid(True)
        ax.legend(facecolor=_PALETTE["bg"], edgecolor=_PALETTE["grid"], loc="lower right")
        if scatter_df["price_level"].notna().any():
            cbar = fig.colorbar(sc, ax=ax, pad=0.02)
            cbar.set_label("Ценовой уровень (0 = н/д, 1..4 = $..$$$$)")
        fig.tight_layout()
        fig.savefig(path)
        plt.close(fig)
        generated["rating_vs_reviews"] = path

    # 4. Price tier analysis
    if stats.by_price:
        path = charts_dir / "price_analysis.png"
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.8), dpi=150)

        p_labels = ["$" * p.price_level for p in stats.by_price]
        p_counts = [p.count for p in stats.by_price]
        ax1.bar(p_labels, p_counts, color=_PALETTE["accent"], alpha=0.85)
        for idx, count in enumerate(p_counts):
            ax1.text(idx, count + max(p_counts) * 0.02, str(count), ha="center", color=_PALETTE["text"])
        ax1.set_title("Распределение по ценовым сегментам")
        ax1.set_xlabel("Ценовой уровень")
        ax1.set_ylabel("Количество мест")
        ax1.grid(axis="y")

        box_data = []
        box_labels = []
        for p in stats.by_price:
            vals = df[(df["price_level"] == p.price_level) & df["rating"].notna()]["rating"].tolist()
            if vals:
                box_data.append(vals)
                box_labels.append("$" * p.price_level)

        if box_data:
            bp = ax2.boxplot(
                box_data,
                tick_labels=box_labels,
                patch_artist=True,
                medianprops={"color": _PALETTE["accent"], "linewidth": 2},
                whiskerprops={"color": _PALETTE["muted"]},
                capprops={"color": _PALETTE["muted"]},
                flierprops={"markeredgecolor": _PALETTE["danger"], "markersize": 4},
            )
            for patch in bp["boxes"]:
                patch.set_facecolor(_PALETTE["primary"])
                patch.set_alpha(0.65)
            ax2.set_title("Рейтинги по ценовым сегментам")
            ax2.set_xlabel("Ценовой уровень")
            ax2.set_ylabel("Рейтинг")
            ax2.grid(axis="y")
        else:
            ax2.set_visible(False)

        fig.suptitle(f"{stats.city}: анализ ценовых сегментов", fontsize=13, fontweight="bold")
        fig.tight_layout()
        fig.savefig(path)
        plt.close(fig)
        generated["price_analysis"] = path

    # 5. Top-10 places by Bayesian weighted score
    if stats.top_bayesian:
        top = stats.top_bayesian[:10][::-1]
        path = charts_dir / "top_places_bayesian.png"
        fig, ax = plt.subplots(figsize=(10, max(4.2, len(top) * 0.45)), dpi=150)
        names = [f"{p.name[:30]} ({p.reviews_count})" for p in top]
        scores = [p.bayesian_score for p in top]
        raw_ratings = [p.rating for p in top]

        y_pos = np.arange(len(names))
        ax.barh(y_pos, scores, color=_PALETTE["success"], alpha=0.85, label="Байесовский рейтинг")
        ax.scatter(
            raw_ratings,
            y_pos,
            color=_PALETTE["accent"],
            zorder=5,
            s=45,
            label="Исходный рейтинг",
        )
        min_x = max(1.0, min(scores + raw_ratings) - 0.25)
        ax.set_xlim(min_x, 5.08)
        ax.set_yticks(y_pos)
        ax.set_yticklabels(names)
        ax.set_xlabel("Оценка (из 5.0)")
        ax.set_title(
            f"{stats.city}: Топ-{len(top)} мест по байесовскому рейтингу (m={stats.bayesian_min_reviews})"
        )
        ax.grid(axis="x")
        ax.legend(facecolor=_PALETTE["bg"], edgecolor=_PALETTE["grid"], loc="lower right")
        fig.tight_layout()
        fig.savefig(path)
        plt.close(fig)
        generated["top_places_bayesian"] = path

    return generated
