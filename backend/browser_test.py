"""Run against a production frontend build on an isolated, temporary ledger."""

import os
import secrets
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import expect, sync_playwright


def launch(app, port):
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    )
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):
        if server.started:
            return server
        time.sleep(0.05)
    raise RuntimeError("Could not bind test port")


def main():
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        setup = secrets.token_urlsafe(30)
        os.environ.update(
            LOCAL_FILE=str(Path(tmp) / "test.json"),
            SETUP_KEY=setup,
            APP_SECRET=secrets.token_urlsafe(40),
            FRONTEND_ORIGIN="http://localhost:5173",
        )
        import main as api

        servers = [
            launch(api.app, 8000),
            launch(StaticFiles(directory="../frontend/dist", html=True), 5173),
        ]
        browser = p.chromium.launch(
            channel=os.getenv("TEST_BROWSER", "chrome"), headless=True
        )

        def click(page, name):
            page.get_by_role("button", name=name, exact=True).first.click(timeout=5000)

        errors = []

        def start(name, code=None):
            page = browser.new_page(viewport={"width": 375, "height": 810})
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto("http://localhost:5173")
            if not code:
                click(page, "Create the first group")
            page.get_by_label("Your name").fill(name)
            page.get_by_label(
                "Invitation or personal activation code" if code else "Owner setup key"
            ).fill(code or setup)
            page.get_by_label("Optional PIN").fill("123456")
            click(page, "Join group" if code else "Create group")
            expect(page.get_by_text("Group spending")).to_be_visible()
            return page

        a = start("Ann")
        code = a.locator("aside").inner_text().split("•")[1].split()[0]
        b = start("Bob", code)
        click(a, "Refresh")
        expect(a.get_by_text("Bob", exact=False)).to_be_visible()
        click(a, "Add expense")
        a.get_by_label("Description").fill("Chai")
        a.get_by_label("Amount").fill("100.01")
        expect(a.get_by_text("₹50.01")).to_be_visible()
        click(a, "Save expense")
        expect(a.get_by_text("Ann, you get back ₹50.00")).to_be_visible()
        click(b, "Refresh")
        expect(b.get_by_text("Bob, you owe ₹50.00")).to_be_visible()
        click(b, "Settle")
        click(b, "Use amount")
        click(b, "Save repayment")
        expect(b.locator("article").get_by_text("pending", exact=False)).to_be_visible()
        click(a, "Refresh")
        click(a, "Settle")
        click(a, "Confirm received")
        expect(a.get_by_text("Everyone is settled.")).to_be_visible()
        for name in ("History", "Friends", "Reports", "Home"):
            click(a, name)
            assert a.evaluate("document.documentElement.scrollWidth<=innerWidth"), name
        click(a, "Lock")
        a.get_by_label("PIN", exact=True).fill("123456")
        click(a, "Unlock")
        expect(a.get_by_text("Ann, you’re settled")).to_be_visible()
        assert not errors, errors
        browser.close()
        for server in servers:
            server.should_exit = True
        print("Mobile flow passed")


if __name__ == "__main__":
    main()
