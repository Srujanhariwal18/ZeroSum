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
            FRONTEND_ORIGIN="http://localhost:18721",
        )
        os.environ["BACKUP_DIR"] = str(Path(tmp) / "backups")
        if os.getenv("ZEROSUM_STAGING_SHEET"):
            target = os.environ["ZEROSUM_STAGING_SHEET"]
            if target == os.getenv("SHEET_ID"):
                raise RuntimeError("Use a different blank staging spreadsheet")
            os.environ["SHEET_ID"] = target
            del os.environ["LOCAL_FILE"]
            from urllib.parse import quote

            from storage import FIELDS, Sheets

            test_store = Sheets()
            sheets = test_store.call(params={"fields": "sheets(properties(title))"})[
                "sheets"
            ]
            if len(sheets) != 1 or sheets[0]["properties"]["title"] in FIELDS:
                raise RuntimeError("Staging requires a new unused workbook")
            title = sheets[0]["properties"]["title"].replace("'", "''")
            if test_store.call("/values/" + quote("'" + title + "'", safe="")).get(
                "values"
            ):
                raise RuntimeError("Staging sheet must be blank")
            expect.set_options(timeout=30000)
        import main as api

        api.app.mount("/", StaticFiles(directory="../frontend/dist", html=True))
        servers = [launch(api.app, 18721)]
        browser = p.chromium.launch(
            channel=os.getenv("TEST_BROWSER", "chrome"), headless=True
        )

        def click(page, name):
            page.get_by_role("button", name=name, exact=True).first.click(
                timeout=30000 if os.getenv("ZEROSUM_STAGING_SHEET") else 6000
            )

        errors = []

        def shot(page, name):
            if os.getenv("SHOTS"):
                page.evaluate("document.fonts.ready")
                page.evaluate(
                    "Promise.all(document.getAnimations().map(a=>a.finished))"
                )
                page.screenshot(path=os.path.join(os.environ["SHOTS"], name + ".png"))

        def start(name, code=None):
            page = browser.new_page(viewport={"width": 375, "height": 810})
            page.set_default_timeout(
                30000 if os.getenv("ZEROSUM_STAGING_SHEET") else 6000
            )
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto("http://localhost:18721")
            expect(page.get_by_role("button", name="Join group")).to_be_visible()
            if not code:
                page.set_viewport_size({"width": 1280, "height": 820})
                shot(page, "login")
                page.set_viewport_size({"width": 375, "height": 810})
                click(page, "Owner setup")
            else:
                click(page, "Recover access")
            page.get_by_label("Your name").fill(name)
            page.get_by_label("Recovery code" if code else "Owner setup key").fill(
                code or setup
            )
            page.get_by_text("Add a PIN (optional)").click()
            page.get_by_label("Optional PIN").fill("123456")
            click(page, "Restore device" if code else "Create group")
            expect(page.get_by_text("Group spending")).to_be_visible()
            return page

        a = start("Ann")
        code = a.locator("aside code").inner_text()
        click(a, "Dismiss")
        click(a, "Friends")
        click(a, "Show group code")
        expect(a.locator("section code").first).to_have_text(code)
        click(a, "Hide code")
        click(a, "Home")
        ctx = browser.new_context(viewport={"width": 375, "height": 810})

        def open_friend():
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto("http://localhost:18721")
            return page

        b = open_friend()
        expect(b.locator("form input")).to_have_count(2)
        b.get_by_label("Your name").fill("Bob")
        b.get_by_label("Group code").fill("ZS-INVALID-GROUP")
        click(b, "Join group")
        expect(b.get_by_role("alert")).to_contain_text("Invalid group code")
        b.get_by_label("Group code").fill(code)
        click(b, "Join group")
        expect(b.get_by_text("Waiting for approval")).to_be_visible()
        b.reload()
        expect(b.get_by_text("Waiting for approval")).to_be_visible()
        expect(b.get_by_text("Group spending")).to_have_count(0)
        click(a, "Refresh")
        click(a, "Review requests")
        expect(a.locator(".queue code")).to_have_text(
            b.locator(".waiting code").inner_text()
        )
        with a.expect_response(
            lambda r: r.url.endswith("/reject") and r.request.method == "PATCH"
        ) as rejected:
            click(a, "Reject")
        assert rejected.value.status == 200
        expect(a.locator(".queue")).to_have_count(0)
        b.bring_to_front()
        expect(b.get_by_role("alert")).to_contain_text(
            "Request declined", timeout=15000
        )
        b.get_by_label("Your name").fill("Bob")
        b.get_by_label("Group code").fill(code)
        click(b, "Join group")
        expect(b.get_by_text("Waiting for approval")).to_be_visible()
        click(a, "Refresh")
        with a.expect_response(
            lambda r: r.url.endswith("/approve") and r.request.method == "PATCH"
        ) as approved:
            click(a, "Approve")
        assert approved.value.status == 200
        expect(a.locator(".queue")).to_have_count(0)
        b.bring_to_front()
        expect(b.get_by_text("Bob (you)")).to_be_visible(timeout=15000)
        b.close()
        b = open_friend()
        expect(b.get_by_text("Bob (you)")).to_be_visible()
        click(b, "Friends")
        expect(b.get_by_text("Show group code")).to_have_count(0)
        click(b, "Home")
        click(a, "Home")
        expect(a.get_by_text("Bob", exact=True)).to_be_visible(timeout=18000)
        click(a, "Add expense")
        a.get_by_label("Description").fill("Weekly groceries")
        click(a, "Petrol")
        click(a, "Tea")
        click(a, "Food")
        assert a.evaluate("document.documentElement.scrollWidth<=innerWidth")
        a.get_by_label("Amount").fill("100.01")
        expect(a.get_by_text("₹50.01")).to_be_visible()
        shot(a, "expense")
        click(a, "Save expense")
        expect(a.get_by_text("You get back")).to_be_visible()
        expect(a.locator(".hero h2")).to_have_text("₹50.00")
        a.locator(".toast").wait_for(state="hidden")
        shot(a, "mobile")
        a.set_viewport_size({"width": 1320, "height": 920})
        shot(a, "dashboard")
        a.set_viewport_size({"width": 375, "height": 810})
        b.bring_to_front()
        expect(b.get_by_text("You owe")).to_be_visible(timeout=18000)
        click(b, "Settle")
        click(b, "Use amount")
        click(b, "Save repayment")
        expect(b.locator("article").get_by_text("pending", exact=False)).to_be_visible()
        expect(b.get_by_text("Awaiting confirmation · See below")).to_be_visible()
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
        expect(a.get_by_text("Your balance")).to_be_visible()
        click(a, "Add expense")
        click(a, "Others")
        a.get_by_label("Expense name").fill("Shared taxi")
        shot(a, "others")
        a.get_by_label("Amount").fill("500")
        a.get_by_role("combobox", name="Paid by").select_option(label="Bob")
        click(a, "Exact amounts")
        a.get_by_label("Ann (₹)", exact=True).fill("200")
        a.get_by_label("Bob (₹)", exact=True).fill("300")
        click(a, "Save expense")
        expect(a.get_by_text("Shared taxi")).to_be_visible()
        click(b, "Home")
        click(b, "Refresh")
        b.get_by_text("Shared taxi").click()
        click(b, "Approve bill")
        expect(b.locator(".hero h2")).to_have_text("₹200.00")
        click(a, "Refresh")
        expect(a.locator(".hero h2")).to_have_text("₹200.00")
        a.get_by_text("Shared taxi").click()
        click(a, "Edit")
        a.get_by_label("Notes (optional)").fill("Stale draft")
        b.get_by_text("Shared taxi").click()
        b.once("dialog", lambda dialog: dialog.accept("Incorrect fare"))
        click(b, "Dispute")
        expect(b.locator(".hero h2")).to_have_text("₹0.00")
        click(a, "Refresh")
        expect(a.get_by_label("Notes (optional)")).to_have_value("Stale draft")
        click(a, "Save expense")
        expect(a.get_by_role("alert")).to_contain_text("expense changed")
        click(a, "Home")
        a.get_by_text("Shared taxi").click()
        a.once("dialog", lambda dialog: dialog.accept("Remove duplicate"))
        click(a, "Reject bill")
        expect(a.get_by_text("Shared taxi")).to_have_count(0)
        click(a, "Reports")
        a.get_by_label("Breakdown").select_option("category")
        expect(a.get_by_role("progressbar", name="Food")).to_be_visible()
        click(a, "History")
        a.get_by_label("Find an expense").fill("nonexistent")
        expect(a.get_by_text("No matching bills.")).to_be_visible()
        a.get_by_text("Filters", exact=True).click()
        click(a, "Clear all")
        expect(a.get_by_text("Weekly groceries")).to_be_visible()
        with a.expect_download() as event:
            click(a, "Export filtered CSV")
        assert "Weekly groceries" in event.value.path().read_text(encoding="utf8")
        click(a, "Friends")
        a.get_by_text("Admin activity log").click()
        expect(a.locator(".audit article").first).to_be_visible()
        a.get_by_text("Manage member").last.click()
        a.once("dialog", lambda dialog: dialog.accept())
        click(a, "Replace device")
        replacement = a.locator("aside code").inner_text()
        c = start("Bob", replacement)
        expect(c.get_by_text("Bob (you)")).to_be_visible()
        if b.get_by_role("button", name="Refresh").count():
            click(b, "Refresh")
        expect(b.get_by_text("Unlock this device")).to_be_visible()
        assert not errors, errors
        browser.close()
        for server in servers:
            server.should_exit = True
        print("Mobile flow passed")


if __name__ == "__main__":
    main()
