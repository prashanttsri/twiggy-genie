"""Optional browser smoke. Set TWIGGY_BROWSER to a Chromium executable."""

import os
import secrets
from playwright.sync_api import sync_playwright, expect


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.getenv("TWIGGY_BROWSER"), headless=True
        )
        page = browser.new_page()
        page.goto(os.getenv("TWIGGY_INTERNAL_URL", "http://127.0.0.1:8000"))
        page.get_by_label("Email").fill(secrets.token_hex(10) + "@example.test")
        page.get_by_label("Password").fill(secrets.token_urlsafe(18))
        page.get_by_role("button", name="Create account").click()
        expect(page.locator("#desk")).to_be_visible()

        def send(message, expected):
            page.get_by_label("Message Genie").fill(message)
            page.get_by_role("button", name="Send", exact=True).click()
            expect(page.locator("#thread article").last).to_contain_text(expected)

        send("something nice", "Which dish")
        send("spicy vegetarian food under 300 within 30 minutes", "Place this order?")
        expect(page.locator("#cart")).to_contain_text("Total")
        send("yes", "PLACED")
        expect(page.locator("#cart")).to_contain_text("empty")
        send("track", "PLACED")
        send("cancel", "CANCELLED")
        browser.close()
        print(
            "Browser signup, clarification, preview, approval, tracking and cancellation passed."
        )


if __name__ == "__main__":
    main()
