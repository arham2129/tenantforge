import os
import re
import secrets
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from app.settings import url

os.environ["TF_TEST"] = "1"
assert url().endswith("/tenantforge_test")
import socket
import urllib.request

with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    os.environ["TF_PORT"] = str(sock.getsockname()[1])
origin = "http://127.0.0.1:" + os.environ["TF_PORT"]
server = subprocess.Popen([sys.executable, "-m", "app.run"], stdout=subprocess.DEVNULL)
errors = []


def code(email, kind):
    for _ in range(100):
        for f in sorted(
            Path(".local/test/mail").glob("*.txt"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        ):
            data = f.read_text(encoding="utf8")
            if email in data and kind in data:
                return data.splitlines()[-1]
        time.sleep(0.15)
    raise AssertionError("No " + kind + " email")


def btn(page, text):
    page.get_by_role("button", name=text, exact=True).click()
    page.wait_for_timeout(200)
    if page.locator("[role=alert]").count():
        print(page.locator("[role=alert]").all_text_contents(), flush=True)


def audit(page, view):
    page.evaluate("document.fonts.ready")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    if os.getenv("TF_PREVIEW"):
        page.screenshot(path="../../work/" + view + ".png", full_page=True)
    page.evaluate(Path("node_modules/axe-core/axe.min.js").read_text(encoding="utf8"))
    problems = page.evaluate(
        "async()=> (await axe.run()).violations.map(v=>[v.id,v.nodes.map(n=>n.target)])"
    )
    print(view, problems, flush=True)
    errors.extend(problems)


def refresh(page):
    with page.expect_response(lambda r: r.url.endswith("/workspace")):
        btn(page, "Refresh")


try:
    for _ in range(60):
        try:
            with urllib.request.urlopen(origin + "/api/ready", timeout=1) as response:
                if response.status == 200:
                    break
        except OSError:
            time.sleep(0.3)
    else:
        raise RuntimeError("API did not start")
    assert server.poll() is None
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", args=["--no-proxy-server"])

        def create(name, width):
            page = browser.new_page(
                reduced_motion="reduce", viewport={"width": width, "height": 850}
            )
            page.on("response", lambda r: print(r.status, r.url, flush=True))
            page.on(
                "pageerror", lambda e: (print(e, flush=True), errors.append(str(e)))
            )
            page.set_default_timeout(20000)
            page.goto(origin)
            if name == "Maya Chen":
                page.locator(".hero").wait_for()
                audit(page, "landing")
                btn(page, "Platform migration")
                btn(page, "Approve Platform migration")
                expect(page.get_by_role("status")).to_contain_text("approved")
                btn(page, "Reset demo")
                btn(page, "$2,400")
                expect(page.locator(".pathway ol li")).to_have_count(3)
                btn(page, "Platform migration")
                expect(page.locator(".drawer")).to_contain_text("Admin or owner review")
                btn(page, "Decline Platform migration")
                expect(page.locator(".pathway li").last).to_have_text(
                    "declined", ignore_case=True
                )
                btn(page, "$12,400")
                expect(page.locator(".pathway ol li")).to_have_count(4)
                btn(page, "Use dark theme")
                audit(page, "landing-dark")
                btn(page, "Use light theme")
                btn(page, "Sign in")
                audit(page, "login")
                btn(page, "Create account")
            else:
                audit(page, "landing-" + str(width))
                btn(page, "Get started")
            page.get_by_label("Full name").fill(name)
            email = secrets.token_hex(8) + "@example.com"
            page.get_by_label("Email").fill(email)
            page.get_by_label("Password").fill("local-test-12345")
            btn(page, "Register")
            page.get_by_label("Security code").fill(code(email, "verification"))
            btn(page, "Verify email")
            page.get_by_label("Organization name").wait_for()
            return page, email

        a, _ = create("Maya Chen", 1360)
        b, email = create("Leo Park", 375)
        c, other = create("Nora Hall", 1080)
        a.get_by_label("Organization name").fill("Northstar Studio")
        btn(a, "Create workspace")
        btn(a, "Team")
        for page, address, role in [(b, email, "member"), (c, other, "admin")]:
            a.get_by_label("Email").fill(address)
            a.locator("select[name=role]").select_option(role)
            btn(a, "Create invitation")
            invite = code(address, "invitation")
            expect(a.locator("code")).to_have_text(invite)
            page.get_by_label("Invitation code").fill(invite)
            with page.expect_response(
                lambda r: r.url.endswith("/invitations/accept")
            ) as response:
                btn(page, "Join workspace")
            assert response.value.ok, response.value.text()
            page.get_by_role("heading", name="Project requests").wait_for()
        btn(a, "Workflows")
        a.get_by_label("Two-step threshold").fill("5000")
        btn(a, "Publish policy")
        a.get_by_text("Policy published").wait_for()

        for author, title, budget, why in [
            (c, "Studio offsite", 1650, "Reserve a space for the annual planning day."),
            (b, "New hire equipment", 3200, "Equip two designers joining next week."),
            (
                c,
                "Research library",
                2150,
                "Organize customer interviews and usability notes.",
            ),
            (
                b,
                "Accessibility review",
                3800,
                "Test keyboard navigation across the checkout flow.",
            ),
            (
                b,
                "Analytics refresh",
                12400,
                "Replace manual weekly exports with a retention dashboard.",
            ),
        ]:
            btn(author, "New request")
            author.get_by_label("Project title").fill(title)
            author.get_by_label("Budget (USD)").fill(str(budget))
            author.get_by_label("Why is this needed?").fill(why)
            btn(author, "Submit request")
            author.get_by_role("heading", name=title).wait_for()
        refresh(c)
        c.get_by_label("Filter requests").select_option("Needs my review")

        def approve(page, title):
            btn(page, title)
            btn(page, "Approve " + title)
            btn(page, "Confirm approval")
            expect(page.get_by_role("status")).to_contain_text(title)

        approve(c, "Analytics refresh")
        btn(a, "Requests")
        refresh(a)
        a.get_by_text("Owner review", exact=True).wait_for()
        approve(a, "Research library")
        btn(a, "Studio offsite")
        btn(a, "Decline Studio offsite")
        btn(a, "Confirm decline")
        expect(a.get_by_role("status")).to_contain_text("Declined")
        refresh(a)
        a.mouse.move(0, 0)
        audit(a, "requests")
        btn(a, "Analytics refresh")
        expect(a.locator(".reviewer")).to_contain_text("Nora Hall")
        audit(a, "detail")
        a.keyboard.press("Escape")
        btn(a, "Use dark theme")
        a.reload()
        a.locator(".request").first.wait_for()
        expect(a.locator("html")).to_have_attribute("data-theme", "dark")
        audit(a, "dark")
        for width in [320, 768, 1024, 1440]:
            a.set_viewport_size({"width": width, "height": 850})
            audit(a, "queue-" + str(width))
        btn(a, "Use light theme")
        approve(a, "Analytics refresh")
        btn(a, "Billing")
        a.get_by_text("Free plan").wait_for()
        audit(a, "billing")
        btn(a, "Operations")
        a.get_by_label("Keep notifications for").select_option("30")
        btn(a, "Save settings")
        a.get_by_text("Workspace settings saved").wait_for()
        audit(a, "operations")
        with a.expect_download() as download:
            a.get_by_text("Download audit CSV").click()
        assert "submitted" in Path(download.value.path()).read_text()
        a.set_viewport_size({"width": 375, "height": 830})
        audit(a, "operations-mobile")
        refresh(b)
        expect(b.locator(".approved")).to_have_count(2)

        audit(b, "mobile-c")
        btn(b, "Menu")
        b.get_by_role("button", name=re.compile("Notifications")).click()
        btn(b, "Mark all read")
        b.get_by_text("Notifications marked as read").wait_for()
        b.get_by_label("Email updates and reminders").uncheck()
        b.get_by_text("Email preference saved").wait_for()
        expect(b.get_by_label("Email updates and reminders")).not_to_be_checked()
        audit(b, "notices-c")
        btn(b, "Menu")
        btn(b, "Sign out")
        btn(b, "Forgot password?")
        b.get_by_label("Email").fill(email)
        btn(b, "Send reset code")
        b.get_by_label("Security code").fill(code(email, "reset"))
        b.get_by_label("Password").fill("new-password-example")
        btn(b, "Reset password")
        b.get_by_label("Email").fill(email)
        b.get_by_label("Password").fill("new-password-example")
        with b.expect_response(lambda r: r.url.endswith("/auth/login")) as login:
            btn(b, "Sign in")
        assert login.value.ok, login.value.text()
        b.locator(".approved").first.wait_for()
        browser.close()
        assert not errors, errors
        print("Browser workflow passed")
finally:
    server.terminate()
    server.wait()
