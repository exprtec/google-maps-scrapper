from __future__ import annotations

import contextlib
import time
from decimal import Decimal
from typing import Any

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from gmbscraper.parsing import normalize_text, parse_decimal, parse_review_count_label

BLOCKED_URLS = (
    "*/maps/vt*",
    "*/vt/icon*",
    "*fonts.gstatic.com/*",
    "*googleusercontent.com/*",
    "*streetviewpixels-pa.googleapis.com/*",
    "*maps.gstatic.com/*",
    "*/images/branding/*",
)


def open_page(context: Any) -> Any:
    """Open a Chromium page that skips downloading map tiles, photos and fonts."""
    page = context.new_page()
    session = context.new_cdp_session(page)
    session.send("Network.enable")
    session.send("Network.setBlockedURLs", {"urls": list(BLOCKED_URLS)})
    return page


def wait_for_content(page: Any, selectors: tuple[str, ...], *, max_wait_ms: int) -> None:
    """Wait until each selector renders, sharing one `max_wait_ms` budget across them all."""
    deadline = time.monotonic() + max_wait_ms / 1000
    for selector in selectors:
        remaining_ms = (deadline - time.monotonic()) * 1000
        if remaining_ms <= 0:
            return
        try:
            page.wait_for_selector(selector, timeout=remaining_ms)
        except PlaywrightTimeoutError:
            return


def accept_consent(page: Any) -> None:
    for selector in (
        "button:has-text('Accept all')",
        "button:has-text('I agree')",
        "button[aria-label='Accept all']",
        'button[aria-label*="Accept" i]',
        'button[jsname="hZCF7e"]',
    ):
        try:
            button = page.locator(selector).first
            if button.count() > 0:
                button.click(timeout=1500)
                page.wait_for_timeout(1000)
                return
        except Exception:
            continue


def first_text(page: Any, selectors: tuple[str, ...]) -> str:
    for selector in selectors:
        try:
            locator = page.locator(selector).first
            if locator.count() > 0:
                value = normalize_text(locator.inner_text(timeout=2000))
                if value:
                    return value
        except Exception:
            continue
    return ""


def first_attr(page: Any, selectors: tuple[str, ...], attr: str) -> str:
    for selector in selectors:
        try:
            locator = page.locator(selector).first
            if locator.count() > 0:
                value = normalize_text(locator.get_attribute(attr, timeout=2000))
                if value:
                    return value
        except Exception:
            continue
    return ""


def read_rating(page: Any) -> tuple[Decimal | None, int | None]:
    """The place's own rating and review count; the page also lists other places' ratings."""
    try:
        labels = page.evaluate(
            """() => [...(document.querySelector('div.F7nice')?.querySelectorAll('[aria-label]') || [])]
                .map((el) => el.getAttribute('aria-label'))"""
        )
    except Exception:
        return None, None
    rating = next((parse_decimal(label) for label in labels if "star" in label.lower()), None)
    count = next(filter(None, map(parse_review_count_label, labels)), None)
    return rating, count


def resolve_maps_place_url(page: Any, maps_url: str) -> str:
    current_url = page.url or maps_url
    if "/maps/place/" in current_url:
        return current_url
    if "/maps/search/" not in current_url:
        return current_url
    try:
        title = page.locator("h1.DUwDvf, h1").first
        if title.count() > 0:
            title.click(timeout=3000)
            page.wait_for_timeout(2000)
            page.wait_for_url("**/maps/place/**", timeout=10000)
    except Exception:
        pass
    return page.url or current_url


def scroll_search_results(page: Any) -> dict[str, bool]:
    state: Any = {"scrolled": False, "at_end": False}
    with contextlib.suppress(Exception):
        state = page.evaluate(
            """() => {
                const feed = document.querySelector('div[role="feed"]');
                if (!feed) return {scrolled: false, at_end: false};
                let scroller = feed;
                let current = feed;
                while (current && current !== document.body) {
                    if (current.scrollHeight > current.clientHeight + 20) {
                        scroller = current;
                        break;
                    }
                    current = current.parentElement;
                }
                const endPhrases = [
                    "you've reached the end of the list",
                    "you have reached the end of the list",
                    "end of the list"
                ];
                const beforeTop = scroller.scrollTop;
                const beforeHeight = scroller.scrollHeight;
                const cards = Array.from(feed.querySelectorAll('div[role="article"]'));
                const lastCard = cards[cards.length - 1];
                if (lastCard) {
                    lastCard.scrollIntoView({block: "end"});
                }
                scroller.scrollBy({
                    top: Math.max(scroller.clientHeight * 1.5, 900),
                    behavior: "auto"
                });
                const text = (feed.innerText || "").toLowerCase();
                const atEndByText = endPhrases.some((phrase) => text.includes(phrase));
                const moved = scroller.scrollTop > beforeTop
                    || scroller.scrollHeight > beforeHeight;
                return {
                    scrolled: moved,
                    at_end: atEndByText
                };
            }"""
        )
    with contextlib.suppress(Exception):
        feed = page.locator('div[role="feed"]').first
        if feed.count() > 0:
            feed.hover(timeout=1000)
            page.mouse.wheel(0, 1800)
    page.wait_for_timeout(900)
    if not isinstance(state, dict):
        return {"scrolled": False, "at_end": False}
    return {
        "scrolled": bool(state.get("scrolled")),
        "at_end": bool(state.get("at_end")),
    }
