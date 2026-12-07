"""Real-browser regression tests on fictional data in isolated browser contexts."""
import base64
from datetime import date
import json
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect
from browser_support import BROWSER_NAME, launch_browser

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'tests' / 'output'
OUT.mkdir(parents=True, exist_ok=True)
TODAY = date.today().isoformat()
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/R1sAAAAASUVORK5CYII=')
checks = []
errors = []
external = []


def passed(label):
    checks.append(label)
    print('PASS:', label, flush=True)


def fill(page, values):
    for key, value in values.items():
        field = page.locator('#f-' + key)
        if field.evaluate('(el) => el.tagName') == 'SELECT':
            field.select_option(value)
        else:
            field.fill(value)


def save(page):
    page.locator('#save-record').click()
    expect(page.locator('#editor')).not_to_be_visible()


def metric(page, key, value):
    expect(page.locator(f'[data-metric="{key}"]')).to_have_text(value)


def go(page, target):
    if page.viewport_size['width'] < 590:
        page.locator(f'#mobile-nav [data-nav="{target}"]').click()
    else:
        page.locator(f'.sidebar [data-nav="{target}"]').click()
    expect(page.locator(f'#page-{target}')).to_be_visible()


def chart_month_keyboard(page):
    if BROWSER_NAME not in ('chromium', 'firefox'):
        return
    month = page.locator('#chart-month')
    original = month.element_handle()
    month.focus()
    if BROWSER_NAME == 'chromium':
        month.press('ArrowLeft')
        month.press('ArrowRight')
        characters = '2026'
    else:
        assert month.evaluate('(el) => el.type') == 'text'
        month.fill('')
        characters = '2026-12'
    for character in characters:
        page.keyboard.type(character)
        assert original.evaluate('(el) => el.isConnected && el === document.getElementById("chart-month")')
    month.dispatch_event('change')
    assert original.evaluate('(el) => el.isConnected && el === document.getElementById("chart-month")')
    expect(month).to_be_focused()
    expect(month).to_have_value('2026-12')
    rows = page.locator('#page-analytics table tbody tr')
    expect(rows).to_have_count(12)
    data = page.evaluate('() => JournalStore.read()')['data']
    cost = sum(row['priceCents'] for row in data['accounts'] if row['date'].startswith('2026-12'))
    cost += sum(row['amountCents'] for row in data['costs'] if row['date'].startswith('2026-12'))
    received = sum(row['amountCents'] for row in data['payouts'] if row['date'].startswith('2026-12') and row['status'] == 'received')
    amounts = page.evaluate('values => values.map(JournalView.money)', [cost, received, received - cost])
    expect(rows.first.locator('td')).to_have_text(['Desember 2026', *amounts])
    original.dispose()
    passed(f'{BROWSER_NAME}: month keyboard editing preserves its input and updates the exact monthly table')


with sync_playwright() as p:
    browser = launch_browser(p)
    context = browser.new_context(viewport={'width': 1440, 'height': 1000}, accept_downloads=True)
    page = context.new_page()
    page.on('pageerror', lambda err: errors.append(str(err)))
    page.on('request', lambda req: external.append(req.url) if urlparse(req.url).hostname not in ['127.0.0.1', None] else None)
    try:
        response = page.goto('http://127.0.0.1:8787/')
        assert response.status == 200
        expect(page.locator('#app-content')).to_be_visible()
        metric(page, 'cost', '$0.00')
        metric(page, 'roi', '—')
        page.screenshot(path=str(OUT / 'desktop-empty.png'), full_page=True)
        passed('Initial journal empty; zero-cost ROI undefined')

        page.locator('[data-action="demo"]').click()
        expect(page.locator('#demo-banner')).to_be_visible()
        page.screenshot(path=str(OUT / 'desktop-demo.png'), full_page=True)
        stored = page.evaluate('() => JournalStore.read()')
        assert stored['data']['accounts'] == []
        page.reload()
        expect(page.locator('#app-content')).to_be_visible()
        metric(page, 'cost', '$0.00')
        passed('Demo preview does not persist or overwrite private journal')

        page.locator('.topbar [data-action="account"]').click()
        fill(page, {'firm': 'QA Fictional Firm', 'name': 'Account Alpha', 'size': '10000', 'price': '100', 'date': TODAY, 'status': 'funded', 'order': 'QA-001', 'note': '<img src=x onerror=alert(1)> literal note'})
        page.locator('#f-receipt').set_input_files({'name': 'receipt.png', 'mimeType': 'image/png', 'buffer': PNG})
        save(page)
        metric(page, 'cost', '$100.00')
        metric(page, 'roi', '-100.0%')
        passed('Create account with receipt and negative ROI before payouts')

        page.locator('.topbar [data-action="payout"]').click()
        fill(page, {'amount':'60','status':'received'})
        save(page)
        metric(page,'received','$60.00')
        page.locator('.topbar [data-action="payout"]').click()
        fill(page,{'amount':'50','status':'pending'})
        save(page)
        metric(page,'received','$60.00')
        metric(page,'roi','-40.0%')
        passed('Multiple payouts; pending is excluded from received totals and ROI')

        go(page,'accounts')
        page.locator('#page-accounts [data-action="cost"]').click()
        fill(page,{'label':'Activation','amount':'20'})
        save(page)
        go(page,'overview')
        metric(page,'cost','$120.00')
        metric(page,'roi','-50.0%')
        passed('Additional activation cost changes cost basis and ROI')

        go(page,'activity')
        page.locator('#activity-type').select_option('pending')
        page.locator('[data-action="edit-payout"]').click()
        fill(page,{'amount':'100','status':'received'})
        save(page)
        go(page,'overview')
        metric(page,'received','$160.00')
        metric(page,'net','$40.00')
        metric(page,'roi','+33.3%')
        passed('Edit payout status and amount recalculates ROI')

        page.locator('.topbar [data-action="account"]').click()
        fill(page, {'firm':'QA Failed Firm','name':'Lost challenge','size':'25000','price':'250','status':'failed'})
        save(page)
        metric(page,'cost','$370.00')
        metric(page,'net','-$210.00')
        expected_roi=(160-370)/370*100
        metric(page,'roi',f'{expected_roi:.1f}%')
        page.locator('#scope').select_option(label='QA Fictional Firm · Account Alpha')
        metric(page,'cost','$120.00')
        metric(page,'roi','+33.3%')
        page.locator('#scope').select_option('')
        passed('Failed account costs included; overall ROI weighted; account filter scoped')

        go(page,'accounts')
        page.locator('#account-search').fill('alpha')
        expect(page.locator('.account-card')).to_have_count(1)
        page.locator('[data-action="detail"]').click()
        expect(page.locator('.detail-note')).to_have_text('<img src=x onerror=alert(1)> literal note')
        assert page.locator('.detail-note img').count() == 0
        page.locator('#editor [data-action="edit-purchase"]').first.click()
        expect(page.locator('#f-price')).to_have_value('100.00')
        fill(page,{'name':'Account Alpha edited'})
        save(page)
        passed('Search, detail, edit prefill; untrusted note rendered as text')

        page.reload()
        expect(page.locator('#app-content')).to_be_visible()
        metric(page,'cost','$370.00')
        snapshot = page.evaluate('() => JournalStore.read()')
        assert len(snapshot['data']['accounts']) == 2
        assert snapshot['data']['accounts'][0]['receipt']['data'].startswith('data:image/png;base64,')
        passed('Data and receipt survive browser reload')

        stale = page.evaluate('() => JournalStore.read()')
        conflict = page.evaluate('''async ({snapshot}) => {
          await JournalStore.save(snapshot.data, snapshot.revision);
          try { await JournalStore.save(snapshot.data, snapshot.revision); return false; }
          catch (err) { return err.message.includes('tab lain'); }
        }''', {'snapshot':stale})
        assert conflict
        page.reload()
        expect(page.locator('#app-content')).to_be_visible()
        passed('Stale revision cannot overwrite a newer IndexedDB write')

        go(page,'settings')
        with page.expect_download() as result:
            page.locator('#page-settings [data-action="export"]').click()
        backup_path=OUT/'roundtrip-backup.json'
        result.value.save_as(str(backup_path))
        backup=json.loads(backup_path.read_text())
        assert backup['currency']=='USD'
        assert len(backup['accounts'])==2 and len(backup['payouts'])==2 and len(backup['costs'])==1
        assert base64.b64decode(backup['accounts'][0]['receipt']['data'].split(',')[1])==PNG
        passed('Export JSON includes accounts, costs, payouts, and exact receipt bytes')

        before = page.evaluate('() => JournalStore.read()')
        bad=dict(backup);bad['payouts']=[dict(backup['payouts'][0],accountId='missing')]
        page.locator('#import-file').set_input_files({'name':'invalid.json','mimeType':'application/json','buffer':json.dumps(bad).encode()})
        expect(page.locator('.toast.error').last).to_contain_text('tidak memiliki akun')
        after=page.evaluate('() => JournalStore.read()')
        assert before['revision']==after['revision']
        passed('Invalid backup rejected without changing saved data')

        go(page,'accounts')
        page.locator('#account-search').fill('Failed')
        page.locator('[data-action="detail"]').click()
        page.locator('[data-action="delete-account"]').click()
        page.locator('#confirm-cancel').click()
        expect(page.locator('#editor')).to_be_visible()
        page.locator('[data-action="delete-account"]').click()
        page.locator('#confirm-ok').click()
        expect(page.locator('#confirmation')).not_to_be_visible()
        assert len(page.evaluate('() => JournalStore.read()')['data']['accounts'])==1
        passed('Delete confirmation cancel preserves account; confirm deletes target')

        go(page,'settings')
        page.locator('#import-file').set_input_files(str(backup_path))
        expect(page.locator('#confirmation')).to_be_visible()
        page.locator('#confirm-cancel').click()
        assert len(page.evaluate('() => JournalStore.read()')['data']['accounts'])==1
        page.locator('#import-file').set_input_files(str(backup_path))
        page.locator('#confirm-ok').click()
        expect(page.locator('#confirmation')).not_to_be_visible()
        restored=page.evaluate('() => JournalStore.read()')
        assert restored['data']=={k:backup[k] for k in ['version','accounts','costs','payouts']}
        passed('Import cancel safe; confirmed backup restores exact ledger and attachments')

        go(page,'activity')
        with page.expect_download() as result:
            page.locator('[data-action="receipt"]').first.click()
        attachment=OUT/'downloaded-receipt.png'
        result.value.save_as(str(attachment))
        assert attachment.read_bytes()==PNG
        passed('Receipt download preserves original content')

        page.locator('#activity-type').select_option('received')
        page.locator('[data-action="delete-payout"]').first.click()
        page.locator('#confirm-ok').click()
        expect(page.locator('#confirmation')).not_to_be_visible()
        assert len(page.evaluate('() => JournalStore.read()')['data']['payouts'])==1
        page.locator('#activity-type').select_option('cost')
        page.locator('[data-action="edit-cost"]').click()
        fill(page,{'amount':'25','label':'Updated activation'})
        save(page)
        assert page.evaluate('() => JournalStore.read()')['data']['costs'][0]['amountCents']==2500
        page.locator('[data-action="delete-cost"]').click()
        page.locator('#confirm-ok').click()
        expect(page.locator('#confirmation')).not_to_be_visible()
        assert page.evaluate('() => JournalStore.read()')['data']['costs']==[]
        passed('Edit/delete cost and delete payout change persisted records')

        go(page,'analytics')
        page.locator('#month-count').select_option('12')
        expect(page.locator('#page-analytics table tbody tr')).to_have_count(12)
        page.locator('#chart-month').fill('2025-12')
        expect(page.locator('#page-analytics table tbody tr').first).to_contain_text('Desember 2025')
        passed('Analytics supports 12 months and historical end month')
        chart_month_keyboard(page)

        for width in [390, 768, 1440]:
            page.set_viewport_size({'width':width,'height':900})
            for target in ['overview','accounts','activity','analytics','settings']:
                go(page,target)
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), (width,target,'horizontal overflow')
            if width==390:
                go(page,'overview')
                page.locator('.topbar [data-action="account"]').click()
                fill(page,{'firm':'Mobile QA','name':'Mobile account','size':'5000','price':'50'})
                save(page)
                passed('Mobile navigation and account form work at 390px')
                page.screenshot(path=str(OUT/'mobile-real.png'),full_page=True)
        passed('All pages fit 390px, 768px, and 1440px without document overflow')

        go(page,'settings')
        page.locator('#page-settings [data-action="demo"]').click()
        expect(page.locator('#demo-banner')).to_be_visible()
        page.screenshot(path=str(OUT/'desktop-demo-final.png'),full_page=True)
        page.set_viewport_size({'width':390,'height':844})
        page.screenshot(path=str(OUT/'mobile-demo-final.png'),full_page=True)
        page.locator('[data-action="demo-exit"]').click()
        assert len(page.evaluate('() => JournalStore.read()')['data']['accounts'])==3
        passed('Demo exit preserves populated private journal')

        assert not errors, errors
        assert not external, external
        passed('No browser JavaScript errors; no external network requests')
        report={'status':'passed','checks':checks,'count':len(checks),'browser':BROWSER_NAME,'console_errors':errors,'external_requests':external}
        (OUT/'e2e-result.json').write_text(json.dumps(report,indent=2))
        print(json.dumps(report,indent=2))
    except Exception:
        page.screenshot(path=str(OUT/'failure.png'),full_page=True)
        (OUT/'failure-state.txt').write_text(page.locator('body').inner_text())
        raise
    finally:
        context.close()
        browser.close()
