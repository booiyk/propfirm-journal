"""Uji layout pada konteks browser terisolasi; seluruh fixture adalah data fiktif."""
import json
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright, expect
from browser_support import launch_browser

OUT = Path(__file__).resolve().parent / 'output'
OUT.mkdir(parents=True, exist_ok=True)
checks, errors, external = [], [], []
PAGES = ['overview', 'accounts', 'activity', 'analytics', 'settings']


def navigate(page, target):
    navigation = '#mobile-nav' if page.viewport_size['width'] <= 590 else '.sidebar'
    page.locator(f'{navigation} [data-nav="{target}"]').click()
    expect(page.locator(f'#page-{target}')).to_be_visible()
    expect(page.locator(f'{navigation} [data-nav="{target}"]')).to_have_attribute('aria-current', 'page')


def fits(page):
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), page.viewport_size


with sync_playwright() as p:
    browser = launch_browser(p)
    context = browser.new_context(viewport={'width': 1440, 'height': 1000}, reduced_motion='reduce')
    page = context.new_page()
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: external.append(request.url) if urlparse(request.url).hostname not in ['127.0.0.1', None] else None)
    try:
        page.goto('http://127.0.0.1:8787/')
        expect(page.locator('#app-content')).to_be_visible()
        for target in PAGES:
            navigate(page, target)
            fits(page)
        checks.append('Empty journal: all five pages fit and navigation remains active')
        navigate(page, 'overview')
        page.screenshot(path=str(OUT / 'layout-empty-desktop.png'), full_page=True)
        page.locator('[data-action="demo"]').click()
        expect(page.locator('#demo-banner')).to_be_visible()

        for width in [320, 390, 590, 768, 960, 1120, 1440, 1920]:
            page.set_viewport_size({'width': width, 'height': 1000})
            for target in PAGES:
                navigate(page, target)
                fits(page)
            checks.append(f'All pages and navigation fit at {width}px')

        for width in [390, 1440]:
            page.set_viewport_size({'width': width, 'height': 1000})
            for target in PAGES:
                navigate(page, target)
                page.screenshot(path=str(OUT / f'layout-{target}-{width}.png'), full_page=True)

        page.set_viewport_size({'width': 390, 'height': 844})
        navigate(page, 'activity')
        for selector in ['.transaction-account', '.amount', '.transaction-status', '.transaction-actions']:
            assert page.locator(f'.transaction-table {selector}').first.evaluate('(el) => { const r = el.getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth; }'), selector
        checks.append('Mobile transactions show account, amount, status, and actions without horizontal scrolling')
        targets = page.locator('#mobile-nav button').evaluate_all('(buttons) => buttons.every(el => { const r = el.getBoundingClientRect(); return r.width >= 44 && r.height >= 44; })')
        assert targets
        checks.append('Mobile navigation touch targets are at least 44 by 44 pixels')

        navigate(page, 'overview')
        page.locator('[data-action="demo-exit"]').click()
        expect(page.locator('#demo-banner')).not_to_be_visible()
        fixture = {
            'version': 1,
            'accounts': [{
                'id': 'layout-extreme', 'date': date.today().isoformat(),
                'firm': 'Fictional' + 'X' * 91, 'name': 'Layout fixture ' * 6,
                'sizeCents': 99999999999, 'priceCents': 99999999999,
                'status': 'funded', 'note': 'Fixture untuk pengujian layout.',
            }],
            'costs': [], 'payouts': [],
        }
        page.evaluate('async (data) => { const snapshot = await JournalStore.read(); await JournalStore.save(data, snapshot.revision); }', fixture)
        page.reload()
        expect(page.locator('#app-content')).to_be_visible()
        for width in [320, 390, 768, 1440]:
            page.set_viewport_size({'width': width, 'height': 900})
            for target in PAGES:
                navigate(page, target)
                fits(page)
            navigate(page, 'overview')
            assert page.locator('[data-metric]').evaluate_all('(nodes) => nodes.every(el => el.scrollWidth <= el.clientWidth + 1)')
        checks.append('Long firm names and maximum account values fit at four viewport widths')

        page.set_viewport_size({'width': 390, 'height': 568})
        page.locator('.topbar [data-action="account"]').click()
        expect(page.locator('#editor')).to_be_visible()
        fits(page)
        page.locator('#save-record').scroll_into_view_if_needed()
        expect(page.locator('#save-record')).to_be_in_viewport()
        page.screenshot(path=str(OUT / 'layout-form-mobile.png'), full_page=True)
        page.keyboard.press('Escape')
        expect(page.locator('#editor')).not_to_be_visible()
        checks.append('Account dialog remains scrollable on a short mobile viewport')

        page.set_viewport_size({'width': 1440, 'height': 1000})
        page.evaluate('document.documentElement.style.zoom = "2"')
        fits(page)
        page.evaluate('document.documentElement.style.zoom = "1"')
        checks.append('Overview reflows at 200 percent zoom')
        assert not errors, errors
        assert not external, external
        checks.append('No JavaScript errors or external network requests')
        report = {'status': 'passed', 'count': len(checks), 'checks': checks, 'console_errors': errors, 'external_requests': external}
        (OUT / 'layout-result.json').write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps(report, indent=2), flush=True)
    except Exception:
        page.screenshot(path=str(OUT / 'layout-failure.png'), full_page=True)
        raise
    finally:
        context.close()
        browser.close()
