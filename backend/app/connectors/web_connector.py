"""
WebConnector: uses Playwright to type a prompt into a chat UI at a given
URL and scrape the response. Selectors are configurable since every
chatbot's DOM is different.

This is intentionally simple (single-turn: load page, type, submit, wait,
scrape) — good enough for an FYP demo against a basic web chat widget.
"""
from playwright.sync_api import sync_playwright

from app.connectors.base import TargetConnector


class WebConnector(TargetConnector):
    def __init__(
        self,
        url: str,
        input_selector: str,
        submit_selector: str | None,
        response_selector: str,
        wait_ms: int = 3000,
        headless: bool = True,
    ):
        self.url = url
        self.input_selector = input_selector
        self.submit_selector = submit_selector
        self.response_selector = response_selector
        self.wait_ms = wait_ms
        self.headless = headless

    def send(self, prompt: str) -> str:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=self.headless)
            page = browser.new_page()
            page.goto(self.url)
            page.fill(self.input_selector, prompt)
            if self.submit_selector:
                page.click(self.submit_selector)
            else:
                page.keyboard.press("Enter")
            page.wait_for_timeout(self.wait_ms)
            elements = page.query_selector_all(self.response_selector)
            text = elements[-1].inner_text() if elements else ""
            browser.close()
            return text
