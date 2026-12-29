"""Exercise the travel planner against a running test database and web app."""

import os

from playwright.sync_api import expect, sync_playwright


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        for width in (1280, 390):
            page = browser.new_page(viewport={"width": width, "height": 950})
            page.goto(os.getenv("WAYMARK_BROWSER_URL", "http://127.0.0.1:3000"))
            page.get_by_role("button", name="Search worldwide").click()
            page.locator("dialog.planner").get_by_role(
                "button", name="Jaipur", exact=True
            ).click()
            page.get_by_text("already there", exact=False).click()
            page.get_by_label("First day").fill("2030-02-01")
            page.get_by_label("Visit budget").fill("1800")
            page.get_by_role("button", name="Build itinerary").click()
            expect(page.get_by_text("ITINERARY / REVISION 1")).to_be_visible(
                timeout=45000
            )
            page.get_by_role("button", name="Edit or refresh trip").click()
            page.get_by_text("Trip preferences", exact=False).first.click()
            page.get_by_label("Available from").select_option("14")
            page.get_by_label("Visit budget").fill("300")
            page.get_by_role("button", name="Refresh itinerary").click()
            expect(page.get_by_text("ITINERARY / REVISION 2")).to_be_visible(
                timeout=45000
            )
            expect(page.get_by_role("heading", name="What changed")).to_be_visible()
            expect(page.locator(".dayhead").first).to_be_visible()
            page.reload()
            expect(page.locator(".result")).to_have_count(0)
            page.locator("#plans").get_by_role(
                "button", name="Jaipur", exact=False
            ).click()
            expect(page.get_by_text("ITINERARY / REVISION 2")).to_be_visible(
                timeout=45000
            )
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.close()
            print(f"Travel revision and reload passed at {width}px", flush=True)
        browser.close()


if __name__ == "__main__":
    main()
