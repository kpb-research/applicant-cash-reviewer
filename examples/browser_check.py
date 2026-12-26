"""Keyboard and out-of-order comparisons in isolated, sandboxed Chromium."""
from http.server import HTTPServer
import os
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from examples.reviewer import Handler


def exercise(browser, url, width):
    context = browser.new_context(viewport={'width': width, 'height': 900}, service_workers='block')
    page = context.new_page()
    errors, requests, held = [], [], []
    delay = False

    def route(r):
        if not r.request.url.startswith(url + '/'):
            errors.append('Non-loopback request')
            r.abort()
        elif r.request.url == url + '/review':
            requests.append(r.request.post_data_json)
            if delay:
                held.append((r, r.fetch()))
            else:
                r.continue_()
        else:
            r.continue_()

    context.route('**/*', route)
    page.on('pageerror', lambda exc: errors.append(str(exc)))
    page.goto(url + '/')
    before, current = page.locator('#original'), page.locator('#current')
    fee, other = page.locator('#fee'), page.locator('#obligations')
    button, error = page.locator('#apply'), page.locator('#error')

    def edit(field, text):
        field.focus()
        page.keyboard.press('ControlOrMeta+a')
        page.keyboard.press('Backspace')
        expect(current).to_contain_text('No current assessment')
        expect(current.locator('dd')).to_have_count(0)
        page.keyboard.type(text)

    def amount(label, value):
        term = current.get_by_text(label, exact=True)
        expect(term.locator('xpath=following-sibling::dd[1]')).to_have_text('Rp ' + format(value, ','))

    def refuse(field, raw):
        old = len(requests)
        edit(field, raw)
        button.click()
        expect(error).not_to_be_empty()
        expect(current.locator('dd')).to_have_count(0)
        assert len(requests) == old

    expect(before).to_contain_text('Rp 70,000')
    original = before.inner_text()
    amount('Funding shortfall', 100000)
    for raw, label, value in [('250002', 'Funding shortfall', 2), ('', None, None),
                              ('0', 'Funding surplus', 250000), ('250000', 'Exact funding match', 0)]:
        if label is None:
            refuse(fee, raw)
            continue
        edit(fee, raw)
        button.click()
        amount(label, value)
        amount('Monthly payment', 1000000)
        amount('Monthly cash remaining', 450000)
    for raw in ('1.5', '6000001', '-1', '1e'):
        refuse(fee, raw)

    for status in (200, 503):
        edit(fee, '250002')
        delay = True
        button.click()
        # Pump Playwright until the original response is buffered but not delivered.
        with page.expect_response(url + '/review'):
            edit(fee, '0')
            assert len(held) == 1
            delay = False
            button.click()
        amount('Funding surplus', 250000)
        newer = current.inner_text()
        pending, response = held.pop()
        with page.expect_response(url + '/review'):
            if status == 200:
                pending.fulfill(response=response)
            else:
                pending.fulfill(status=status, body='unavailable')
        page.evaluate('new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => done())))')
        assert current.inner_text() == newer
        expect(error).to_be_empty()

    edit(fee, '180000')
    button.click()
    amount('Monthly cash remaining', 450000)
    for raw, label, value in [('1650001', 'Monthly shortfall', 1), ('', None, None),
                              ('0', 'Monthly cash remaining', 1650000)]:
        if label is None:
            refuse(other, raw)
            continue
        edit(other, raw)
        button.click()
        amount(label, value)
        amount('Funding after fees', 5820000)
        amount('Funding surplus', 70000)
        amount('Monthly payment', 1000000)
    edit(other, '1650001')
    edit(fee, '250002')
    other.press('Enter')
    amount('Funding shortfall', 2)
    amount('Monthly shortfall', 1)
    expect(other).to_have_value('1650001')
    expect(current).to_contain_text('statements')
    expect(current).to_contain_text('deduction')
    assert before.inner_text() == original
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1')
    assert not errors, errors
    context.close()
    print(f'Chromium {width}px passed keyboard, stale success/error, both axes, prior, traffic and width checks')


def main():
    with HTTPServer(('127.0.0.1', 0), Handler) as server, sync_playwright() as p:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with p.chromium.launch(
                executable_path=os.getenv('KPB_TEST_BROWSER'), chromium_sandbox=True, headless=True,
                args=['--enable-automation', '--disable-sync', '--disable-background-networking'],
                ignore_default_args=['--enable-unsafe-swiftshader', '--disable-infobars',
                                     '--unsafely-disable-devtools-self-xss-warnings'],
            ) as browser:
                session = browser.new_browser_cdp_session()
                flags = session.send('Browser.getBrowserCommandLine')['arguments']
                session.detach()
                assert '--remote-debugging-pipe' in flags and '--enable-automation' in flags
                assert sum(a.startswith('--user-data-dir=') for a in flags) == 1
                assert not any(a.startswith(('--no-sandbox', '--disable-web-security',
                                             '--ignore-certificate-errors', '--remote-debugging-port')) for a in flags)
                print('Sandbox requested, temporary profile, debug pipe verified', browser.version)
                for width in (1280, 390):
                    exercise(browser, f'http://127.0.0.1:{server.server_port}', width)
        finally:
            server.shutdown()
            worker.join()


if __name__ == '__main__':
    main()
