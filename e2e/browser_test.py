"""
End-to-end test in a real browser, against the three running services (website on :3000).
    python e2e/browser_test.py [--shots folder]
Needs: pip install playwright, and Chrome (or `playwright install chromium`).
"""
import argparse
import re
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = "http://localhost:3000"


def main(shots: Path) -> None:
    shots.mkdir(parents=True, exist_ok=True)
    email = f"rayen{int(time.time())}@example.com"
    errors: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/usr/bin/google-chrome") if Path("/usr/bin/google-chrome").exists() \
            else p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.on("pageerror", lambda e: errors.append(str(e)))

        # 1. Home page, logged out
        page.goto(BASE)
        expect(page.get_by_role("heading", level=1)).to_have_text("Cook something Tunisian tonight.")
        page.screenshot(path=shots / "1_home.png", full_page=True)
        print("ok  home page")

        # 2. Recipes are protected
        page.goto(f"{BASE}/recipes")
        expect(page).to_have_url(f"{BASE}/login")
        print("ok  /recipes redirects to /login when logged out")

        # 3. Sign up (wrong password length first)
        page.goto(f"{BASE}/signup")
        page.get_by_label("Name").fill("Rayen")
        page.get_by_label("Email").fill(email)
        page.get_by_label("Password").fill("secret123")
        page.get_by_role("button", name="Sign up").click()
        expect(page).to_have_url(f"{BASE}/recipes")
        print("ok  sign up lands on /recipes")

        # 4. Top 10 cards
        cards = page.locator("main ul").first.locator("li a")
        expect(cards).to_have_count(10)
        expect(page.get_by_text("Hello, Rayen")).to_be_visible()
        page.screenshot(path=shots / "2_top10.png", full_page=True)
        print("ok  10 recipe cards + greeting")

        # 5. Open a card -> how to cook it
        title = cards.nth(3).locator("h3").inner_text()
        cards.nth(3).click()
        expect(page).to_have_url(re.compile(r"/recipes/.+"))
        expect(page.get_by_role("heading", level=1)).to_have_text(title)
        steps = page.locator("ol li")
        assert steps.count() >= 2, "recipe should show its steps"
        expect(page.get_by_role("heading", name="Ingredients")).to_be_visible()
        page.screenshot(path=shots / "3_recipe.png", full_page=True)
        print(f"ok  recipe page '{title}' with {steps.count()} steps")

        # 6. Opening counted a view: that recipe now leads the top 10
        page.get_by_role("link", name="Back to recipes").click()
        expect(cards.first.locator("h3")).to_have_text(title)
        expect(cards.first).to_contain_text(re.compile(r"opened \d+ times?"))
        print("ok  opened recipe moves to the top with its view count")

        # 7. Search by name, with a typo
        page.get_by_label("Recipe name").fill("makroud")
        page.get_by_role("button", name="Search", exact=True).click()
        expect(page.get_by_role("heading", name="Recipes this answer is based on")).to_be_visible(timeout=20000)
        expect(page.get_by_text("Date-Filled Semolina Diamonds").first).to_be_visible()
        expect(page.get_by_role("button", name=re.compile(r"Quality \d\.\d"))).to_be_visible(timeout=20000)
        sources = page.get_by_role("region", name="Sources")
        expect(sources).to_contain_text("Tunisian Home Kitchen")              # book of the cited recipe
        page.get_by_role("link", name="Source 1").first.click()               # [1] in the answer -> its source
        expect(page).to_have_url(re.compile(r"#source-.+-1$"))
        page.get_by_role("button", name=re.compile(r"Quality")).click()
        expect(page.get_by_text("Sticks to the cookbooks")).to_be_visible()
        page.locator("#search-title").scroll_into_view_if_needed()
        page.screenshot(path=shots / "4_search_name.png", full_page=True)
        print("ok  name search 'makroud' -> Makroudh, [1] citation linked to its book, quality score")

        # 8. Search by ingredients
        page.get_by_role("tab", name="By ingredients").click()
        box = page.get_by_label("Add an ingredient")
        for item in ["lentils", "onion", "harissa", "cumin"]:
            box.fill(item)
            box.press("Enter")
        expect(page.get_by_role("button", name="Remove cumin")).to_be_visible()
        page.get_by_label("Type of dish").select_option(value="soup")  # metadata filter
        page.get_by_role("button", name="Search", exact=True).click()
        source = page.get_by_role("link", name=re.compile(r"^Spicy Lentil Soup .*lentil"))  # the card, with its chips
        expect(source.first).to_be_visible(timeout=20000)
        expect(source.first.get_by_text("brown lentil")).to_be_visible()  # matched ingredient, in olive
        expect(source.first.get_by_text("carrot")).to_be_visible()        # missing ingredient, in red
        page.screenshot(path=shots / "5_search_ingredients.png", full_page=True)
        print("ok  ingredient search filtered on soups -> Spicy Lentil Soup with matched/missing ingredients")

        # 9. Empty search can't be sent
        page.get_by_role("button", name="Remove cumin").click()
        for name in ["harissa", "onion", "lentils"]:
            page.get_by_role("button", name=f"Remove {name}").click()
        expect(page.get_by_role("button", name="Search", exact=True)).to_be_disabled()
        print("ok  search disabled with no ingredient")

        # 10. Ask the chef: LangGraph agent -> MCP tools over HTTP -> answer citing recipes
        page.get_by_role("link", name="Ask the chef").click()
        expect(page).to_have_url(f"{BASE}/chef")
        page.get_by_role("button", name=re.compile(r"^What is makroudh")).click()
        answer = page.get_by_role("article", name="Chef's answer")
        expect(answer).to_be_visible(timeout=20000)
        expect(answer.get_by_role("link", name=re.compile(r"^Recipe 1: "))).to_be_visible()      # [1] in the text
        expect(answer.get_by_role("list", name="Recipes the chef cited").get_by_role("link")).to_have_count(1)
        answer.get_by_text("2 tool calls to the recipe MCP server").click()
        expect(answer.get_by_text("search_recipes_by_name", exact=True)).to_be_visible()
        expect(answer.get_by_text("get_recipe", exact=True)).to_be_visible()
        page.get_by_label("Your question").fill("lentil soup")
        page.get_by_role("button", name="Ask").click()
        expect(page.get_by_role("article", name="Chef's answer")).to_have_count(2, timeout=20000)
        page.screenshot(path=shots / "7_chef.png", full_page=True)
        print("ok  chef assistant: 2 turns, MCP tool calls shown, cited recipes linked")

        # 11. Log out, then log in again
        page.get_by_role("button", name="Log out").click()
        expect(page).to_have_url(f"{BASE}/")
        expect(page.get_by_role("link", name="Log in")).to_be_visible()
        page.goto(f"{BASE}/login")
        page.get_by_label("Email").fill(email)
        page.get_by_label("Password").fill("wrong-password")
        page.get_by_role("button", name="Log in").click()
        expect(page.get_by_text("Wrong email or password")).to_be_visible()
        page.get_by_label("Password").fill("secret123")
        page.get_by_role("button", name="Log in").click()
        expect(page).to_have_url(f"{BASE}/recipes")
        print("ok  log out, wrong password refused, log in again")

        # 12. Mobile layout
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(f"{BASE}/recipes")
        expect(cards).to_have_count(10)
        page.screenshot(path=shots / "6_mobile.png", full_page=False)
        print("ok  mobile layout")

        browser.close()
    assert not errors, f"JavaScript errors: {errors}"
    print("\nAll browser checks passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--shots", type=Path, default=Path("e2e_screenshots"))
    main(parser.parse_args().shots)
