"""Playwright-based Google Maps scraper for city-level place collection."""

from __future__ import annotations

import logging
import random
import time
from typing import Callable
from urllib.parse import quote_plus

from gmscraper.config import AppConfig
from gmscraper.models import Place
from gmscraper.parser import (
    extract_coordinates_from_url,
    extract_place_id,
    parse_price,
    parse_rating,
    parse_reviews_count,
)

logger = logging.getLogger(__name__)

_END_OF_LIST_MARKERS = (
    "you've reached the end of the list",
    "вы просмотрели весь список",
    "вы достигли конца списка",
)

_CAPTCHA_MARKERS = (
    "unusual traffic from your computer network",
    "необычный трафик",
    "/sorry/index",
    "recaptcha",
)


class ScraperBlockedError(RuntimeError):
    """Raised when Google Maps presents an anti-bot or CAPTCHA challenge."""


class GoogleMapsScraper:
    """Collects place cards from Google Maps search results using Playwright Chromium."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def scrape_city(
        self,
        progress_cb: Callable[[str], None] | None = None,
    ) -> list[Place]:
        """Scrape all configured queries for the target city and deduplicate results."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise RuntimeError(
                "Playwright is not installed. Run `pip install playwright && playwright install chromium`."
            ) from exc

        deduped: dict[str, Place] = {}
        settings = self.config.scraper

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=settings.headless)
            context = browser.new_context(
                locale=self.config.language,
                viewport={"width": 1400, "height": 900},
                user_agent=(
                    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                ),
            )
            page = context.new_page()
            page.set_default_timeout(settings.page_timeout_ms)

            try:
                for query in self.config.queries:
                    msg = f"Scraping '{query}' in {self.config.city}..."
                    logger.info(msg)
                    if progress_cb:
                        progress_cb(msg)

                    places = self._scrape_query(page, query)
                    added = 0
                    for place in places:
                        if place.place_id not in deduped:
                            deduped[place.place_id] = place
                            added += 1

                    done_msg = (
                        f"Query '{query}': collected {len(places)} cards "
                        f"({added} new unique, total {len(deduped)})."
                    )
                    logger.info(done_msg)
                    if progress_cb:
                        progress_cb(done_msg)

                    self._polite_delay()
            finally:
                context.close()
                browser.close()

        return list(deduped.values())

    def _scrape_query(self, page, query: str) -> list[Place]:
        search_term = quote_plus(f"{query} {self.config.city}")
        url = f"https://www.google.com/maps/search/{search_term}/?hl={self.config.language}"
        page.goto(url, wait_until="domcontentloaded")
        self._handle_consent(page)
        self._check_for_block(page)

        feed_selector = 'div[role="feed"]'
        try:
            page.wait_for_selector(feed_selector, timeout=15000)
        except Exception:
            self._check_for_block(page)
            logger.warning("Results feed not found for query '%s'; skipping.", query)
            return []

        self._scroll_feed(page, feed_selector)
        cards = page.locator(f'{feed_selector} div[role="article"]')
        count = min(cards.count(), self.config.scraper.max_results_per_query)

        results: list[Place] = []
        for idx in range(count):
            card = cards.nth(idx)
            place = self._extract_card(card, query)
            if not place:
                continue

            if self.config.scraper.fetch_details and place.url:
                self._enrich_place_details(page, card, place)

            results.append(place)

        return results

    def _handle_consent(self, page) -> None:
        """Dismiss Google cookie consent prompt if shown."""
        button_labels = (
            "Accept all",
            "Reject all",
            "Принять все",
            "Отклонить все",
            "I agree",
        )
        for label in button_labels:
            locator = page.locator(f'button:has-text("{label}")').first
            try:
                if locator.is_visible(timeout=1500):
                    locator.click()
                    page.wait_for_timeout(800)
                    return
            except Exception:
                continue

    def _check_for_block(self, page) -> None:
        """Stop cleanly if Google displays a CAPTCHA or unusual traffic page."""
        current_url = (page.url or "").lower()
        body_text = ""
        try:
            body_text = (page.inner_text("body", timeout=2000) or "").lower()
        except Exception:
            pass
        combined = f"{current_url}\n{body_text}"
        if any(marker in combined for marker in _CAPTCHA_MARKERS):
            raise ScraperBlockedError(
                "Google Maps returned an anti-bot/CAPTCHA page. "
                "Stop scraping, wait before retrying, or increase request delays."
            )

    def _scroll_feed(self, page, feed_selector: str) -> None:
        settings = self.config.scraper
        stale_rounds = 0
        previous_count = 0

        while True:
            cards_count = page.locator(f'{feed_selector} div[role="article"]').count()
            if cards_count >= settings.max_results_per_query:
                break

            try:
                feed_text = page.locator(feed_selector).inner_text(timeout=2000).lower()
                if any(marker in feed_text for marker in _END_OF_LIST_MARKERS):
                    break
            except Exception:
                pass

            page.eval_on_selector(
                feed_selector,
                "(el) => { el.scrollTop = el.scrollHeight; }",
            )
            page.wait_for_timeout(settings.scroll_pause_ms)

            new_count = page.locator(f'{feed_selector} div[role="article"]').count()
            if new_count == previous_count:
                stale_rounds += 1
                if stale_rounds >= settings.max_stale_scrolls:
                    break
            else:
                stale_rounds = 0
                previous_count = new_count

    def _extract_card(self, card, query: str) -> Place | None:
        try:
            link = card.locator("a.hfpxzc").first
            href = link.get_attribute("href") if link.count() > 0 else None
            name = link.get_attribute("aria-label") if link.count() > 0 else None

            raw_text = card.inner_text(timeout=3000)
            lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
            if not name and lines:
                name = lines[0]
            if not name:
                return None

            rating = None
            reviews_count = None
            rating_line_idx = None
            for idx, line in enumerate(lines):
                if rating is None:
                    parsed_r = parse_rating(line)
                    if parsed_r is not None:
                        rating = parsed_r
                        reviews_count = parse_reviews_count(line)
                        rating_line_idx = idx
                        break

            price_level = None
            price_raw = None
            for line in lines:
                lvl, raw = parse_price(line)
                if lvl is not None or raw is not None:
                    price_level, price_raw = lvl, raw
                    break

            category = None
            address = None
            info_start = (rating_line_idx + 1) if rating_line_idx is not None else 1
            for line in lines[info_start:]:
                parts = [p.strip() for p in line.split("·") if p.strip()]
                if not parts:
                    continue
                if category is None and not parse_price(parts[0])[1]:
                    category = parts[0]
                    if len(parts) > 1 and not parse_price(parts[1])[1]:
                        address = parts[1]
                    break

            lat, lng = extract_coordinates_from_url(href)
            place_id = extract_place_id(href, name=name, city=self.config.city, address=address)

            return Place(
                place_id=place_id,
                name=name.strip(),
                city=self.config.city,
                query=query,
                category=category,
                rating=rating,
                reviews_count=reviews_count,
                price_level=price_level,
                price_raw=price_raw,
                address=address,
                latitude=lat,
                longitude=lng,
                url=href,
            )
        except Exception as exc:
            logger.debug("Failed to parse card: %s", exc)
            return None

    def _enrich_place_details(self, page, card, place: Place) -> None:
        """Optionally click a card to extract full address, phone, website, and coordinates."""
        try:
            card.locator("a.hfpxzc").first.click()
            page.wait_for_timeout(1200)
            self._check_for_block(page)

            lat, lng = extract_coordinates_from_url(page.url)
            if lat is not None and lng is not None:
                place.latitude, place.longitude = lat, lng

            addr_btn = page.locator('button[data-item-id="address"]').first
            if addr_btn.count() > 0:
                aria = addr_btn.get_attribute("aria-label") or ""
                place.address = aria.split(":", 1)[-1].strip() or place.address

            phone_btn = page.locator('button[data-item-id^="phone:"]').first
            if phone_btn.count() > 0:
                aria = phone_btn.get_attribute("aria-label") or ""
                place.phone = aria.split(":", 1)[-1].strip() or None

            web_link = page.locator('a[data-item-id="authority"]').first
            if web_link.count() > 0:
                place.website = web_link.get_attribute("href") or None

            self._polite_delay()
        except ScraperBlockedError:
            raise
        except Exception as exc:
            logger.debug("Could not enrich details for '%s': %s", place.name, exc)

    def _polite_delay(self) -> None:
        lo = self.config.scraper.request_delay_min_s
        hi = max(lo, self.config.scraper.request_delay_max_s)
        if hi > 0:
            time.sleep(random.uniform(lo, hi))
