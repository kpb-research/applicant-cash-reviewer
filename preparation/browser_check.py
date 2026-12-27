"""Repeatable public interaction checks. Requires sandboxed Chromium and Playwright."""
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import signal
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright


@contextmanager
def session(playwright, width):
    """A new server process, browser, temporary profile and network boundary."""
    server = subprocess.Popen([sys.executable, "-B", "-m", "preparation", "serve", "--port", "0"],
                              stdout=subprocess.PIPE, text=True)
    try:
        origin = server.stdout.readline().strip()
        assert origin.startswith("http://127.0.0.1:") and origin.split(":")[-1].isdecimal()
        with playwright.chromium.launch(
                headless=True, chromium_sandbox=True, executable_path=os.getenv("KPB_TEST_BROWSER"),
                args=["--enable-automation", "--disable-sync", "--disable-background-networking"],
                ignore_default_args=["--enable-unsafe-swiftshader", "--disable-infobars",
                                     "--unsafely-disable-devtools-self-xss-warnings"]) as browser:
            cdp = browser.new_browser_cdp_session()
            args = cdp.send("Browser.getBrowserCommandLine")["arguments"]
            cdp.detach()
            assert "--remote-debugging-pipe" in args and "--enable-automation" in args
            assert not any(arg.startswith(("--no-sandbox", "--disable-web-security", "--ignore-certificate-errors",
                                           "--remote-debugging-port", "--disable-setuid-sandbox")) for arg in args)
            dirs = [Path(arg.split("=", 1)[1]) for arg in args if arg.startswith("--user-data-dir=")]
            assert len(dirs) == 1 and dirs[0].stat().st_mode & 0o077 == 0
            context = browser.new_context(viewport={"width": width, "height": 930}, service_workers="block")
            errors = []

            def guard(route):
                if not route.request.url.startswith(origin + "/"):
                    errors.append("Non-loopback request")
                    route.abort()
                else:
                    route.continue_()

            context.route("**/*", guard)
            page = context.new_page()
            page.set_default_timeout(6000)
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(origin + "/")
            expect(page.locator("#workspace")).to_be_visible()
            expect(page.locator("#saveTools")).to_be_hidden()
            assert page.evaluate("!localStorage.length && !sessionStorage.length")
            print(f"{browser.version} Chromium sandbox requested, private profile verified, {width}px.")
            yield page, origin
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors, errors
            context.close()
    finally:
        if server.poll() is None:
            server.send_signal(signal.SIGINT)
            server.wait(timeout=5)
        server.stdout.close()


def save(page, path):
    with page.expect_download() as event:
        page.locator("#saveTop").click()
    event.value.save_as(path)
    return json.loads(path.read_bytes())


def expect_state(page, state):
    expect(page.locator("#output")).to_have_attribute("data-state", state)


def exercise_race(page, origin, previous):
    cash = page.locator("#budget-cash")
    page.locator('[data-step="budget"]').click()
    held = []

    def hold(route):
        held.append((route, route.fetch()))

    for endpoint, status in (("/prepare", 200), ("/prepare", 503), ("/open", 200)):
        url = origin + endpoint
        page.route(url, hold, times=1)
        if endpoint == "/open":
            # Simulate opening a previous valid file before a later local edit.
            with page.expect_request(url):
                page.locator("#file").set_input_files(str(previous))
        else:
            cash.fill("2111111")
            with page.expect_request(url):
                page.locator("#review").click()
        cash.fill("900123")
        expect(page.locator("#output .pair")).to_have_count(0)
        expect(page.locator("#saveTop")).to_be_hidden()
        page.locator("#review").click()
        expect_state(page, "WAIT_IMPROVE")
        expect(page.locator("#output .pair")).to_contain_text("−Rp299.877")
        assert len(held) == 1
        snapshot = page.locator("#output").inner_text()
        pending, response = held.pop()
        with page.expect_response(url):
            if status == 200:
                pending.fulfill(response=response)
            else:
                pending.fulfill(status=503, body="unavailable")
        page.evaluate("new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => done())))")
        expect(cash).to_have_value("900123")
        assert page.locator("#output").inner_text() == snapshot
        expect(page.locator("#error")).to_be_empty()
    print("Delayed review, fault and reopen could not replace the newer review.")


def main():
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        first, second = Path(tmp) / "first.json", Path(tmp) / "second.json"
        with session(pw, 1280) as (page, _):
            page.locator("#example").click()
            expect_state(page, "REVIEW_REQUIRED")
            expect(page.locator("#output .pair")).to_contain_text("−Rp125.000")
            expect(page.locator("#output .pair")).to_contain_text("+Rp1.040.000")
            original = save(page, first)
            prompts = []

            def keep_work(dialog):
                prompts.append(dialog.message)
                dialog.dismiss()

            page.once("dialog", keep_work)
            page.locator("#new").click()
            assert len(prompts) == 1 and "unduhan" in prompts[0]
            expect_state(page, "REVIEW_REQUIRED")
            expect(page.locator("#income-submitted")).to_have_value("7280000")
            page.locator('[data-check="SUBMITTED_DIFFERS"] button').click()
            field = page.locator("#income-submitted")
            expect(field).to_be_focused()
            field.press("ControlOrMeta+a")
            page.keyboard.type("7820000")
            expect(page.locator("#output .pair")).to_have_count(0)
            expect(page.locator("#saveTools")).to_be_hidden()
            field.press("Enter")
            expect_state(page, "WAIT_IMPROVE")
            expect(page.locator('[data-reading="income.issuer"] button')).to_have_text("UNKNOWN")
            expect(page.locator('[data-reading="obligations.issuer"] button')).to_have_text("Rp980.000")
            corrected = save(page, second)
            assert corrected["versions"][:-1] == original["versions"]
            assert corrected["changes"] == [{"field": "income.submitted", "before": 7280000, "after": 7820000}]
            assert corrected["result"]["cash"] == original["result"]["cash"]
        with session(pw, 390) as (page, origin):
            page.locator("#file").set_input_files(second)
            expect_state(page, "WAIT_IMPROVE")
            expect(page.locator("#income-submitted")).to_have_value("7820000")
            assert save(page, Path(tmp) / "reopened.json") == corrected
            page.on("dialog", lambda dialog: dialog.accept())
            exercise_race(page, origin, first)
            cash = page.locator("#budget-cash")
            cash.fill("")
            page.locator("#review").click()
            expect_state(page, "REVIEW_REQUIRED")
            expect(page.locator("#output .pair")).to_contain_text("Belum diketahui")
            expect(page.locator("#output .pair")).to_contain_text("+Rp1.040.000")
            for bad in ("-1", "1.5", "1e5", "1000000000000000"):
                cash.fill(bad)
                page.locator("#review").click()
                expect(page.locator("#error")).not_to_be_empty()
                expect(page.locator("#saveTop")).to_be_hidden()
                expect(page.locator("#output .pair")).to_have_count(0)
            page.locator("#restore").click()
            page.get_by_role("button", name="Coba co-brand lewat mitra").click()
            expect(page.locator("#plan-first")).to_have_value("partner")
            page.locator("#review").click()
            expect(page.locator("#output .eyebrow")).to_contain_text("R1")
            expect(page.locator('[data-reading="obligations.issuer"] button')).to_have_text("UNKNOWN")
            expect(page.locator('[data-check="OTHER_FILE"]')).to_be_visible()
            raw = b'{"format":"fake",' + second.read_bytes()[1:]
            page.locator("#file").set_input_files({"name": "bad.json", "mimeType": "application/json", "buffer": raw})
            expect(page.locator("#error")).to_contain_text("File tidak dibuka")
            expect(page.locator("#saveTop")).to_be_hidden()
            expect(page.locator("#output .pair")).to_have_count(0)
            expect(page.locator("#plan-first")).to_have_value("partner")
            expect(page.locator("#income-submitted")).to_have_value("7820000")
            expect(page.locator('[aria-invalid="true"]')).to_have_count(0)
            page.locator("#restore").click()
            expect(page.locator("#output .eyebrow")).to_contain_text("R1")
    print("Passed cancellation, synthetic correction, restart, missing and malformed inputs, R1 comparison and recovery.")


if __name__ == "__main__":
    main()
