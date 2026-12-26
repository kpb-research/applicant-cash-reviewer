"""CI-only real Chromium checks; no non-loopback browser traffic permitted."""
import subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright, expect

URL='http://127.0.0.1:18766'
def main():
    server=subprocess.Popen([sys.executable,'-B','-m','examples.reviewer','--serve','--port','18766'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        for i in range(60):
            try:
                with urllib.request.urlopen(URL+'/',timeout=1) as r: assert r.status==200
                break
            except OSError: time.sleep(.1)
        else: raise RuntimeError('Server did not start')
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            for width in (1280,390):
                context=browser.new_context(viewport={'width':width,'height':900});page=context.new_page();external=[];errors=[]
                def route(r):
                    if r.request.url.startswith(URL+'/'):r.continue_()
                    else:external.append(r.request.url);r.abort()
                context.route('**/*',route);page.on('pageerror',lambda e:errors.append(str(e)))
                page.goto(URL+'/');results=page.locator('#results section');expect(results).to_have_count(2)
                expect(results.nth(0)).to_contain_text('STATED COSTS FIT');expect(results.nth(1)).to_contain_text('FUNDING SHORTFALL')
                expect(results.nth(0)).to_contain_text('Rp -70,000');expect(results.nth(1)).to_contain_text('Rp 100,000');expect(results.nth(1)).to_contain_text('Rp 450,000')
                page.locator('#fee').fill('250000');page.locator('#apply').click();expect(results.nth(1)).to_contain_text('STATED COSTS FIT');expect(results.nth(1)).to_contain_text('Rp 0');expect(results.nth(0)).to_contain_text('Rp -70,000')
                page.locator('#fee').fill('-1');page.locator('#apply').click();expect(page.locator('#error')).to_contain_text('Invalid fee');expect(results.nth(1)).to_contain_text('STATED COSTS FIT')
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1'),f'Overflow at {width}'
                assert not external and not errors,(external,errors);context.close();print(f'Chromium {width}px: initial, exact boundary, rejected input, no external requests, no overflow')
            browser.close()
    finally:
        server.terminate();server.wait(timeout=10)
if __name__=='__main__':main()
