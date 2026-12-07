"""Tes regresi pemulihan, validasi, pagination, dan fokus dengan data fiktif."""
import base64
from datetime import date, timedelta
import json
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright, expect
from browser_support import KEYBOARD_TAB, launch_browser

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'tests' / 'output'
OUT.mkdir(parents=True, exist_ok=True)
BASE_URL = 'http://127.0.0.1:8787/'
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/R1sAAAAASUVORK5CYII=')
CHECKS = []
CASES = []
ERRORS = []
EXTERNAL = []


def passed(label):
    CHECKS.append(label)
    print('PASS:', label, flush=True)


def ledger():
    return {
        'version': 1,
        'accounts': [{
            'id': 'reliability-account', 'date': '2024-01-05',
            'firm': 'Fictional Reliability Firm', 'name': 'Fixture Alpha',
            'sizeCents': 1000000, 'priceCents': 9900, 'status': 'funded',
        }],
        'costs': [{
            'id': 'reliability-cost', 'accountId': 'reliability-account',
            'date': '2024-01-06', 'label': 'Fixture activation', 'amountCents': 1500,
        }],
        'payouts': [{
            'id': 'reliability-payout', 'accountId': 'reliability-account',
            'date': '2024-01-07', 'amountCents': 12345, 'status': 'received',
        }],
    }


def navigate(page, target):
    navigation = '#mobile-nav' if page.viewport_size['width'] <= 590 else '.sidebar'
    page.locator(f'{navigation} [data-nav="{target}"]').click()
    expect(page.locator(f'#page-{target}')).to_be_visible()


def store_fixture(page, data):
    page.evaluate('''async data => {
      const current = await JournalStore.read();
      await JournalStore.save(data, current.revision);
    }''', data)
    page.reload()
    expect(page.locator('#app-content')).to_be_visible()


def import_json(page, data, name='reliability-backup.json'):
    page.locator('#import-file').set_input_files({
        'name': name, 'mimeType': 'application/json',
        'buffer': json.dumps(data).encode('utf-8'),
    })


def corrupt_recovery(page):
    fixture = ledger()
    # Korupsi sengaja dibuat langsung pada DB profil tes, melewati validator aplikasi.
    page.evaluate('''() => new Promise((resolve, reject) => {
      const request = indexedDB.open('propfolio-local-v1', 1);
      request.onerror = () => reject(request.error);
      request.onsuccess = () => {
        const db = request.result;
        const transaction = db.transaction('workspace', 'readwrite');
        transaction.objectStore('workspace').put({
          data: { version: 1, accounts: 'corrupt fixture', costs: [], payouts: [] },
          revision: 7, savedAt: '2024-01-01T00:00:00.000Z'
        }, 'journal');
        transaction.oncomplete = () => { db.close(); resolve(); };
        transaction.onabort = () => { db.close(); reject(transaction.error); };
      };
    })''')
    page.reload()
    expect(page.locator('#fatal-error')).to_be_visible()
    expect(page.locator('#app-content')).not_to_be_visible()
    expect(page.locator('#recovery-tools')).to_be_visible()
    expect(page.locator('#recovery-tools [data-action="import"]')).to_be_enabled()
    passed('Startup failure keeps backup recovery available outside the hidden application')
    # Pemulihan dilakukan melalui input UI; tidak menulis ulang DB lewat script tes.
    import_json(page, fixture)
    expect(page.locator('#confirmation')).to_be_visible()
    page.locator('#confirm-ok').click()
    expect(page.locator('#confirmation')).not_to_be_visible()
    expect(page.locator('#app-content')).to_be_visible()
    expect(page.locator('#recovery-tools')).not_to_be_visible()
    recovered = page.evaluate('() => JournalStore.read()')
    assert recovered['data'] == fixture
    assert recovered['revision'] > 7
    passed('A valid backup restores a corrupt journal through the recovery UI')


def future_imports(page):
    today = page.evaluate('''() => {
      const d = new Date();
      return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
    }''')
    tomorrow = (date.fromisoformat(today) + timedelta(days=1)).isoformat()
    navigate(page, 'settings')
    before = page.evaluate('() => JournalStore.read()')
    for collection in ['accounts', 'costs', 'payouts']:
        fixture = ledger()
        fixture[collection][0]['date'] = tomorrow
        import_json(page, fixture, f'future-{collection}.json')
        expect(page.locator('.toast.error').last).to_be_visible()
        expect(page.locator('#confirmation')).not_to_be_visible()
        assert page.evaluate('() => JournalStore.read()') == before
        passed(f'Backup import rejects future dates in {collection} without changing the journal')


def edit_focus_and_confirmation(page):
    fixture = ledger()
    store_fixture(page, fixture)
    navigate(page, 'accounts')
    page.locator('[data-action="detail"]').first.click()
    page.locator('#editor [data-action="edit-purchase"]').first.click()
    expect(page.locator('#f-firm')).to_be_focused()
    expect(page.locator('#f-firm')).to_have_value(fixture['accounts'][0]['firm'])
    page.keyboard.press('Escape')
    passed('Detail to edit moves focus directly into the account form')

    navigate(page, 'activity')
    for kind, collection, label in [
        ('payout', 'payouts', 'Payout diterima'),
        ('cost', 'costs', 'Fixture activation'),
    ]:
        row = fixture[collection][0]
        page.locator(f'[data-action="delete-{kind}"]').first.click()
        expect(page.locator('#confirmation')).to_be_visible()
        confirmation = page.locator('#confirmation')
        for text in [fixture['accounts'][0]['firm'], fixture['accounts'][0]['name'], label]:
            expect(confirmation).to_contain_text(text)
        expect(confirmation).to_contain_text(f'${row["amountCents"] / 100:,.2f}')
        expected_date = page.evaluate('value => JournalView.date(value)', row['date'])
        expect(confirmation).to_contain_text(expected_date)
        page.locator('#confirm-cancel').click()
        expect(page.locator('#confirmation')).not_to_be_visible()
        assert page.evaluate('() => JournalStore.read()')['data'] == fixture
        passed(f'{kind.capitalize()} deletion confirmation identifies account, amount, date, and transaction')


def receipt_validation_and_download(page):
    page.locator('.topbar [data-action="account"]').click()
    for name, value in [('firm', 'Fictional Receipt Firm'), ('name', 'Receipt fixture'), ('size', '10000'), ('price', '99')]:
        page.locator('#f-' + name).fill(value)
    page.locator('#f-receipt').set_input_files({
        'name': 'fake.png', 'mimeType': 'image/png',
        'buffer': b'<html><body>Fictional invalid PNG fixture</body></html>',
    })
    page.locator('#save-record').click()
    expect(page.locator('#editor')).to_be_visible()
    expect(page.locator('#form-error')).to_be_visible()
    assert page.evaluate('() => JournalStore.read()')['data']['accounts'] == []
    passed('An attachment with a false PNG MIME type is rejected without a partial save')
    page.locator('#f-receipt').set_input_files({
        'name': 'proof.html', 'mimeType': 'image/png', 'buffer': PNG,
    })
    page.locator('#save-record').click()
    expect(page.locator('#editor')).not_to_be_visible()
    navigate(page, 'activity')
    with page.expect_download() as result:
        page.locator('[data-action="receipt"]').first.click()
    download = result.value
    assert download.suggested_filename == 'proof.png'
    target = OUT / 'reliability-receipt.png'
    download.save_as(str(target))
    assert target.read_bytes() == PNG
    passed('A genuine PNG downloads with a safe matching extension and unchanged bytes')


def demo_read_only(page):
    fixture = ledger()
    store_fixture(page, fixture)
    navigate(page, 'settings')
    page.locator('#page-settings [data-action="demo"]').click()
    expect(page.locator('#demo-banner')).to_be_visible()
    mutations = ['account', 'payout', 'cost', 'edit-purchase', 'edit-cost', 'edit-payout', 'delete-account', 'delete-cost', 'delete-payout', 'import']
    selector = ','.join(f'[data-action="{action}"]' for action in mutations)
    inspected = 0
    for target in ['overview', 'accounts', 'activity', 'settings']:
        navigate(page, target)
        controls = page.locator(selector).evaluate_all('''elements => elements.filter(el => el.getClientRects().length).map(el => ({
          action: el.dataset.action, disabled: el.disabled || el.getAttribute('aria-disabled') === 'true'
        }))''')
        assert controls and all(control['disabled'] for control in controls), controls
        inspected += len(controls)
    assert inspected >= 10
    passed('Demo mode marks visible write controls as disabled across its pages')
    navigate(page, 'accounts')
    detail = page.locator('[data-action="detail"]').first
    expect(detail).to_be_enabled()
    detail.click()
    expect(page.locator('#editor')).to_be_visible()
    for action in ['edit-purchase', 'cost', 'payout', 'delete-account']:
        expect(page.locator(f'#editor [data-action="{action}"]').first).to_be_disabled()
    page.keyboard.press('Escape')
    passed('Demo navigation and details stay available while detail mutation controls are disabled')
    page.locator('#demo-banner [data-action="demo-exit"]').click()
    expect(page.locator('.topbar [data-action="account"]')).to_be_enabled()
    assert page.evaluate('() => JournalStore.read()')['data'] == fixture
    passed('Leaving demo restores write controls and preserves the exact private journal')


def pagination(page):
    fixture = {'version': 1, 'accounts': [], 'costs': [], 'payouts': []}
    for index in range(300):
        fixture['accounts'].append({
            'id': f'pagination-{index:03d}', 'date': '2024-01-05',
            'firm': f'Fictional Reliability {index:03d}', 'name': f'Fixture {index:03d}',
            'sizeCents': 1000000, 'priceCents': 9900, 'status': 'funded',
        })
    store_fixture(page, fixture)
    navigate(page, 'accounts')
    expect(page.locator('[data-action="accounts-prev"]')).to_be_disabled()
    account_pages = []
    for number in range(6):
        cards = page.locator('#page-accounts .account-card')
        expect(cards).to_have_count(50)
        account_pages.append(cards.evaluate_all('elements => elements.map(el => el.dataset.account)'))
        if number < 5:
            page.locator('[data-action="accounts-next"]').click()
    expect(page.locator('[data-action="accounts-next"]')).to_be_disabled()
    assert len(set(item for items in account_pages for item in items)) == 300
    page.locator('[data-action="accounts-prev"]').click()
    assert page.locator('#page-accounts .account-card').evaluate_all('elements => elements.map(el => el.dataset.account)') == account_pages[-2]
    passed('Three hundred accounts render as six distinct pages of fifty with working next and previous controls')

    navigate(page, 'activity')
    expect(page.locator('[data-action="activity-prev"]')).to_be_disabled()
    transaction_pages = []
    for number in range(6):
        rows = page.locator('#page-activity .transaction-table tbody tr')
        expect(rows).to_have_count(50)
        transaction_pages.append(rows.locator('.account-name').all_text_contents())
        if number < 5:
            page.locator('[data-action="activity-next"]').click()
    expect(page.locator('[data-action="activity-next"]')).to_be_disabled()
    assert len(set(item for items in transaction_pages for item in items)) == 300
    page.locator('[data-action="activity-prev"]').click()
    assert page.locator('#page-activity .transaction-table .account-name').all_text_contents() == transaction_pages[-2]
    passed('Three hundred purchase transactions render as six distinct pages of fifty')
    navigate(page, 'accounts')
    page.locator('#account-search').fill('Fictional Reliability 299')
    expect(page.locator('#page-accounts .account-card')).to_have_count(1)
    expect(page.locator('#page-accounts .account-card h3')).to_have_text('Fictional Reliability 299')
    passed('Filtering accounts resets pagination so a matching result is not hidden on an old page')


def keyboard_visibility(page):
    fixture = ledger()
    fixture['costs'] = []
    fixture['payouts'] = [{
        'id': f'keyboard-payout-{index:02d}', 'accountId': fixture['accounts'][0]['id'],
        'date': '2024-01-07', 'amountCents': 1000 + index, 'status': 'received',
    } for index in range(18)]
    store_fixture(page, fixture)
    navigate(page, 'activity')
    page.evaluate('document.activeElement.blur(); window.scrollTo(0, 0)')
    inspected = 0
    failures = []
    for index in range(80):
        page.keyboard.press(KEYBOARD_TAB)
        page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
        focus = page.evaluate('''() => {
          const el = document.activeElement;
          if (!el.matches('button') || el.closest('#mobile-nav') || !el.getClientRects().length) return null;
          const rect = el.getBoundingClientRect();
          const navigation = document.querySelector('#mobile-nav').getBoundingClientRect();
          const x = Math.min(innerWidth - 1, Math.max(0, rect.left + rect.width / 2));
          const y = Math.min(innerHeight - 1, Math.max(0, rect.top + rect.height / 2));
          const hit = document.elementFromPoint(x, y);
          return {
            label: el.textContent.trim(), top: rect.top, bottom: rect.bottom,
            navTop: navigation.top,
            obscured: Boolean(hit?.closest('#mobile-nav')) || (rect.top >= navigation.top && rect.top < navigation.bottom)
          };
        }''')
        if focus:
            inspected += 1
            if focus['obscured']:
                failures.append({'tab': index, **focus})
    assert inspected >= 25, inspected
    assert not failures, failures
    passed('Keyboard Tab traversal keeps mobile action buttons visible above the fixed navigation')



def backup_and_storage_controls(page):
    expect(page.locator('#backup-reminder')).not_to_be_visible()
    navigate(page, 'settings')
    button = page.locator('[data-action="persist-storage"]')
    supported = page.evaluate('typeof navigator.storage?.persist === "function"')
    if supported and button.is_enabled():
        button.click()
        expect(page.locator('.toast').last).to_contain_text('backup JSON')
        granted = page.evaluate('() => navigator.storage.persisted()')
        expect(page.locator('.setting-fact').last).to_contain_text('Diizinkan browser' if granted else 'Belum diizinkan')
    else:
        expect(button).to_be_disabled()
    passed('Storage persistence control reflects the actual browser capability and permission result')
    fixture = ledger()
    store_fixture(page, fixture)
    expect(page.locator('#backup-reminder')).to_be_visible()
    with page.expect_download() as pending:
        page.locator('#backup-reminder [data-action="export"]').click()
    target = OUT / 'reliability-reminder-backup.json'
    pending.value.save_as(str(target))
    backup = json.loads(target.read_text())
    assert all(backup[key] == fixture[key] for key in ['accounts', 'costs', 'payouts'])
    expect(page.locator('#backup-reminder')).not_to_be_visible()
    passed('Backup reminder exports the exact journal and clears after the download starts')
    navigate(page, 'accounts')
    page.locator('[data-action="detail"]').first.click()
    page.locator('#editor [data-action="edit-purchase"]').first.click()
    page.locator('#f-name').fill('Fixture changed after backup')
    page.locator('#save-record').click()
    expect(page.locator('#editor')).not_to_be_visible()
    expect(page.locator('#backup-reminder')).to_be_visible()
    passed('A saved edit after backup makes the backup reminder visible again')


def detail_pagination(page):
    fixture = ledger()
    fixture['payouts'] = [{
        'id': f'detail-payout-{index:03d}', 'accountId': fixture['accounts'][0]['id'],
        'date': '2024-01-07', 'amountCents': 1000 + index, 'status': 'received',
    } for index in range(120)]
    store_fixture(page, fixture)
    navigate(page, 'accounts')
    page.locator('[data-action="detail"]').first.click()
    expect(page.locator('#editor .transaction-table tbody tr')).to_have_count(50)
    expect(page.locator('[data-action="detail-prev"]')).to_be_disabled()
    page.locator('[data-action="detail-next"]').click()
    expect(page.locator('#editor .transaction-table tbody tr')).to_have_count(50)
    page.locator('[data-action="detail-next"]').click()
    expect(page.locator('#editor .transaction-table tbody tr')).to_have_count(22)
    expect(page.locator('[data-action="detail-next"]')).to_be_disabled()
    expect(page.locator('#editor .detail-metrics').first).to_contain_text('$1,271.40')
    passed('Account details paginate all 122 transactions while keeping whole-account payout totals')


def framed_loading(page):
    # srcdoc menguji guard aplikasi terpisah dari header anti-frame server lokal.
    page.evaluate('''() => { const frame = document.createElement('iframe'); frame.id = 'framed-fixture'; frame.srcdoc = '<!doctype html><body><script src="/app.js"></script></body>'; document.body.append(frame); }''')
    frame = page.frame_locator('#framed-fixture')
    expect(frame.locator('body')).to_contain_text('Buka journal langsung di tab tersendiri')
    expect(frame.locator('#app-content')).to_have_count(0)
    passed('The application refuses framed loading before it opens the local journal')


def run_case(browser, name, callback, viewport=None):
    context = browser.new_context(viewport=viewport or {'width': 1440, 'height': 1000}, reduced_motion='reduce', accept_downloads=True, timezone_id='Asia/Jakarta')
    page = context.new_page()
    resources = []
    page.on('response', lambda response: resources.append({'url': response.url, 'status': response.status}))
    page.on('requestfailed', lambda request: resources.append({'url': request.url, 'failure': request.failure}))
    page.on('pageerror', lambda error: ERRORS.append({'case': name, 'error': str(error)}))
    page.on('request', lambda request: EXTERNAL.append({'case': name, 'url': request.url}) if urlparse(request.url).hostname not in ['127.0.0.1', None] else None)
    try:
        response = page.goto(BASE_URL)
        assert response.status == 200
        expect(page.locator('#app-content')).to_be_visible()
        callback(page)
        CASES.append({'case': name, 'status': 'passed'})
    except Exception as error:
        diagnostic = page.evaluate('''() => ({ready:document.readyState, title:document.title, today:document.getElementById('today-label')?.textContent, core:typeof Ledger, storage:typeof JournalStore, view:typeof JournalView, loading:document.getElementById('loading')?.textContent, fatal:document.getElementById('fatal-error')?.textContent})''')
        CASES.append({'case': name, 'status': 'failed', 'error': str(error), 'diagnostic':diagnostic, 'resources':resources})
        try:
            page.screenshot(path=str(OUT / f'reliability-{name}-failure.png'), full_page=True)
        except Exception:
            pass
        print(f'FAIL: {name}: {error}', flush=True)
    finally:
        context.close()


with sync_playwright() as playwright:
    browser = launch_browser(playwright)
    try:
        for name, callback in [
            ('corrupt-recovery', corrupt_recovery),
            ('future-imports', future_imports),
            ('edit-focus-confirmation', edit_focus_and_confirmation),
            ('receipt-validation', receipt_validation_and_download),
            ('demo-read-only', demo_read_only),
            ('pagination', pagination),
            ('backup-storage-controls', backup_and_storage_controls),
            ('detail-pagination', detail_pagination),
            ('framed-loading', framed_loading),
        ]:
            run_case(browser, name, callback)
        run_case(browser, 'keyboard-visibility', keyboard_visibility, {'width': 390, 'height': 844})
    finally:
        browser.close()

if not ERRORS and not EXTERNAL:
    passed('Regression scenarios emit no browser JavaScript errors or external network requests')
failed = any(case['status'] != 'passed' for case in CASES) or bool(ERRORS or EXTERNAL)
report = {'status': 'failed' if failed else 'passed', 'count': len(CHECKS), 'checks': CHECKS, 'cases': CASES, 'console_errors': ERRORS, 'external_requests': EXTERNAL}
(OUT / 'reliability-result.json').write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps(report, indent=2), flush=True)
if failed:
    raise SystemExit(1)
