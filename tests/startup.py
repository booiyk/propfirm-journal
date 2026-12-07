"""Regresi koneksi aset saat membuka dan memuat ulang profil browser terisolasi."""
import json
from pathlib import Path
from time import monotonic
from playwright.sync_api import sync_playwright, expect
from browser_support import launch_browser

OUT = Path(__file__).resolve().parent / 'output'
OUT.mkdir(parents=True, exist_ok=True)
checks, failures = [], []
with sync_playwright() as playwright:
    browser = launch_browser(playwright)
    try:
        for cycle in range(24):
            context = browser.new_context()
            page = context.new_page()
            network, errors = [], []
            page.on('requestfailed', lambda request: network.append({'url':request.url,'failure':request.failure}))
            page.on('pageerror', lambda error: errors.append(str(error)))
            try:
                started = monotonic()
                response = page.goto('http://127.0.0.1:8787/')
                assert response.status == 200
                expect(page.locator('#app-content')).to_be_visible()
                page.evaluate('''async () => {
                  const saved = await JournalStore.read(), data = Ledger.emptyData();
                  data.accounts.push({id:'startup-fixture',firm:'Fictional Startup',name:'Fixture',sizeCents:1000000,priceCents:10000,date:'2024-01-01',status:'funded'});
                  await JournalStore.save(data,saved.revision);
                }''')
                page.reload()
                expect(page.locator('#app-content')).to_be_visible()
                expect(page.locator('[data-metric="cost"]')).to_have_text('$100.00')
                assert not network, network
                assert not errors, errors
                checks.append({'cycle':cycle,'elapsedMs':round((monotonic()-started)*1000)})
            except Exception as error:
                diagnostic=page.evaluate('''() => ({ready:document.readyState,core:typeof Ledger,storage:typeof JournalStore,view:typeof JournalView,today:document.getElementById('today-label')?.textContent})''')
                failures.append({'cycle':cycle,'error':str(error),'diagnostic':diagnostic,'network':network,'errors':errors})
                break
            finally:
                context.close()
    finally:
        browser.close()
report={'status':'failed' if failures else 'passed','count':len(checks),'checks':checks,'failures':failures}
(OUT/'startup-result.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2),flush=True)
raise SystemExit(bool(failures))
