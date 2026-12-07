"""Regresi sinkronisasi dua tab dan filter, memakai journal fiktif terisolasi."""
import json
import os
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
import runpy
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from browser_support import launch_browser, BROWSER_NAME

ROOT = Path(__file__).resolve().parent.parent
CHECKS = []
FIXTURE = {
    'version': 1,
    'accounts': [
        {'id': 'a', 'date': '2024-01-01', 'firm': 'Fictional Alpha Firm',
         'name': 'Alpha', 'sizeCents': 1000000, 'priceCents': 10000, 'status': 'funded'},
        {'id': 'b', 'date': '2024-01-02', 'firm': 'Fictional Beta Firm',
         'name': 'Beta', 'sizeCents': 1000000, 'priceCents': 20000, 'status': 'challenge'},
    ],
    'costs': [{'id': 'cost-a', 'accountId': 'a', 'date': '2024-01-03',
               'label': 'Fictional activation', 'amountCents': 1000}],
    'payouts': [],
}
SERVER_HANDLER = runpy.run_path(str(ROOT / 'serve.py'))['Handler']


class QuietHandler(SERVER_HANDLER):
    def log_message(self, *args):
        pass


def passed(label):
    CHECKS.append(label)
    print('PASS:', label, flush=True)


def navigate(page, target):
    page.locator(f'.sidebar [data-nav="{target}"]').click()
    expect(page.locator(f'#page-{target}')).to_be_visible()


def seed(page, data=None):
    page.evaluate('''async data => {
      const saved = await JournalStore.read();
      await JournalStore.save(data, saved.revision);
    }''', data or FIXTURE)
    page.reload()
    expect(page.locator('#app-content')).to_be_visible()


def remote_edit(other, name='Remote edit', broadcast=False):
    other.evaluate('''async ({name, broadcast}) => {
      const saved = await JournalStore.read();
      saved.data.accounts[0].name = name;
      saved.data.accounts[0].priceCents = 99900;
      await JournalStore.save(saved.data, saved.revision);
      if (broadcast) {
        const channel = new BroadcastChannel('propfolio-updates');
        channel.postMessage({}); channel.close();
      }
    }''', {'name': name, 'broadcast': broadcast})


def hold_refresh(page):
    # Barrier hanya menunda penyelesaian satu read; controller tetap kode aplikasi.
    page.evaluate('''() => {
      const original = JournalStore.read;
      window.syncProbe = {original, delayNext: true, ready: false, finished: 0};
      JournalStore.read = async (...args) => {
        const saved = await original(...args);
        if (syncProbe.delayNext) {
          syncProbe.delayNext = false; syncProbe.ready = true;
          await new Promise(resolve => { syncProbe.release = resolve; });
        }
        syncProbe.finished++;
        return saved;
      };
      window.dispatchEvent(new Event('focus'));
    }''')
    page.wait_for_function('() => window.syncProbe.ready')


def release_refresh(page):
    before = page.evaluate('syncProbe.finished')
    page.evaluate('() => { syncProbe.release(); }')
    page.wait_for_function('before => syncProbe.finished > before', arg=before)


def read(page):
    return page.evaluate('() => (window.syncProbe?.original || JournalStore.read)()')


def edit_race(page, other):
    navigate(page, 'activity')
    remote_edit(other)
    hold_refresh(page)
    page.locator('[data-action="edit-purchase"][data-id="a"]').click()
    expect(page.locator('#f-price')).to_have_value('100.00')
    release_refresh(page)
    expect(page.locator('#f-name')).to_have_value('Alpha')
    expect(page.locator('.toast')).to_have_count(0)
    page.locator('#f-note').fill('Local note from an old form')
    page.locator('#save-record').click()
    expect(page.locator('#form-error')).to_contain_text('Data berubah di tab lain')
    expect(page.locator('#editor')).to_be_visible()
    saved = read(page)
    assert saved['data']['accounts'][0]['name'] == 'Remote edit'
    assert saved['data']['accounts'][0]['priceCents'] == 99900
    assert not saved['data']['accounts'][0].get('note')
    page.keyboard.press('Escape')
    expect(page.locator('#editor')).not_to_be_visible()
    expect(page.locator('#page-activity')).to_contain_text('Remote edit')
    passed('Refresh terlambat tidak mengubah revisi formulir; konflik mempertahankan perubahan remote')


def cancel_refresh(page, other):
    navigate(page, 'activity')
    page.locator('[data-action="edit-purchase"][data-id="a"]').click()
    remote_edit(other, broadcast=True)
    page.get_by_role('button', name='Tutup formulir', exact=True).click()
    expect(page.locator('#page-activity')).to_contain_text('Remote edit')
    passed('Notifikasi saat formulir terbuka diproses setelah tombol tutup')


def delete_race(page, other):
    navigate(page, 'activity')
    remote_edit(other)
    hold_refresh(page)
    page.locator('[data-action="delete-cost"][data-id="cost-a"]').click()
    release_refresh(page)
    expect(page.locator('.toast')).to_have_count(0)
    page.locator('#confirm-ok').click()
    expect(page.locator('#confirm-error')).to_contain_text('Data berubah di tab lain')
    assert len(read(page)['data']['costs']) == 1
    page.locator('#confirm-cancel').click()
    expect(page.locator('#page-activity')).to_contain_text('Remote edit')
    passed('Konfirmasi hapus memakai revisi asal dan refresh antrean berjalan setelah batal')


def nested_confirmation(page, other):
    navigate(page, 'accounts')
    page.locator('[data-action="detail"][data-id="a"]').click()
    page.locator('#editor [data-action="delete-account"]').click()
    remote_edit(other, broadcast=True)
    page.locator('#confirm-cancel').click()
    expect(page.locator('#editor')).to_be_visible()
    expect(page.locator('#modal-title')).to_contain_text('Alpha')
    expect(page.locator('#page-accounts')).not_to_contain_text('Remote edit')
    page.keyboard.press('Escape')
    expect(page.locator('#page-accounts')).to_contain_text('Remote edit')
    passed('Membatalkan konfirmasi bertumpuk menunggu dialog detail ditutup sebelum refresh')


def import_race(page, other):
    navigate(page, 'settings')
    remote_edit(other)
    hold_refresh(page)
    backup = {'version': 1, 'accounts': [], 'costs': [], 'payouts': []}
    page.locator('#import-file').set_input_files({
        'name': 'fictional-sync-backup.json', 'mimeType': 'application/json',
        'buffer': json.dumps(backup).encode(),
    })
    expect(page.locator('#confirmation')).to_be_visible()
    release_refresh(page)
    expect(page.locator('.toast')).to_have_count(0)
    page.locator('#confirm-ok').click()
    expect(page.locator('#confirm-error')).to_contain_text('Data berubah di tab lain')
    assert read(page)['data']['accounts'][0]['name'] == 'Remote edit'
    page.keyboard.press('Escape')
    navigate(page, 'accounts')
    expect(page.locator('#page-accounts')).to_contain_text('Remote edit')
    passed('Impor mempertahankan revisi konfirmasi dan tidak menimpa edit tab lain')


def stale_after_save(page, other):
    navigate(page, 'activity')
    hold_refresh(page)
    page.locator('[data-action="edit-purchase"][data-id="a"]').click()
    page.locator('#f-name').fill('Saved locally')
    page.locator('#save-record').click()
    expect(page.locator('#editor')).not_to_be_visible()
    expect(page.locator('#page-activity')).to_contain_text('Saved locally')
    release_refresh(page)
    expect(page.locator('#page-activity')).to_contain_text('Saved locally')
    assert read(page)['data']['accounts'][0]['name'] == 'Saved locally'
    passed('Read yang dimulai sebelum save lokal tidak menimpa snapshot hasil save')


def queued_reads(page, other):
    navigate(page, 'activity')
    remote_edit(other, 'Remote first')
    hold_refresh(page)
    remote_edit(other, 'Remote newest')
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    # Transaksi pembanding menyelesaikan request IndexedDB yang sudah lebih dahulu diantrekan.
    assert read(page)['data']['accounts'][0]['name'] == 'Remote newest'
    release_refresh(page)
    expect(page.locator('#page-activity')).to_contain_text('Remote newest')
    passed('Refresh berurutan mengakhiri antrean dengan snapshot terbaru')


def demo_race(page, other):
    navigate(page, 'settings')
    remote_edit(other)
    hold_refresh(page)
    page.locator('#page-settings [data-action="demo"]').click()
    expect(page.locator('#demo-banner')).to_be_visible()
    demo_count = page.locator('#account-count').text_content()
    demo_cost = page.locator('[data-metric="cost"]').text_content()
    release_refresh(page)
    expect(page.locator('#account-count')).to_have_text(demo_count)
    expect(page.locator('[data-metric="cost"]')).to_have_text(demo_cost)
    page.locator('#demo-banner [data-action="demo-exit"]').click()
    expect(page.locator('#demo-banner')).not_to_be_visible()
    expect(page.locator('[data-metric="cost"]')).to_have_text('$1,209.00')
    assert read(page)['data']['accounts'][0]['name'] == 'Remote edit'
    passed('Refresh yang terlambat tidak mengganti data contoh; keluar contoh memuat data pribadi terbaru')


def delete_active_filters(page, other):
    navigate(page, 'activity')
    page.locator('#activity-account').select_option('a')
    navigate(page, 'overview')
    page.locator('#scope').select_option('a')
    expect(page.locator('[data-metric="cost"]')).to_have_text('$110.00')
    other.evaluate('''async () => {
      const saved = await JournalStore.read();
      saved.data.accounts = saved.data.accounts.filter(a => a.id !== 'a');
      saved.data.costs = [];
      await JournalStore.save(saved.data, saved.revision);
      const channel = new BroadcastChannel('propfolio-updates');
      channel.postMessage({}); channel.close();
    }''')
    expect(page.locator('#scope')).to_have_value('')
    expect(page.locator('[data-metric="cost"]')).to_have_text('$200.00')
    navigate(page, 'activity')
    expect(page.locator('#activity-account')).to_have_value('')
    expect(page.locator('.transaction-table tbody tr')).to_have_count(1)
    expect(page.locator('#page-activity')).to_contain_text('Beta')
    passed('Penghapusan remote membersihkan scope dan filter akun yang sudah tidak tersedia')


def rename_active_firm(page, other):
    navigate(page, 'accounts')
    page.locator('#firm-filter').select_option('Fictional Alpha Firm')
    expect(page.locator('.account-card')).to_have_count(1)
    page.locator('[data-action="detail"][data-id="a"]').click()
    page.get_by_role('button', name='Edit akun', exact=True).click()
    page.locator('#f-firm').fill('Fictional Renamed Firm')
    page.locator('#save-record').click()
    expect(page.locator('#editor')).not_to_be_visible()
    expect(page.locator('#firm-filter')).to_have_value('')
    expect(page.locator('.account-card')).to_have_count(2)
    expect(page.locator('.section-heading')).to_contain_text('2 dari 2 akun')
    passed('Mengganti nama firm aktif menyelaraskan pilihan filter dengan kedua hasil akun')


def refresh_pagination(page, other):
    fixture = json.loads(json.dumps(FIXTURE))
    fixture['costs'] = []
    fixture['accounts'] = [dict(FIXTURE['accounts'][0], id=f'a-{index}', name=f'Fixture {index}')
                           for index in range(51)]
    seed(page, fixture)
    navigate(page, 'accounts')
    page.locator('[data-action="accounts-next"]').click()
    expect(page.locator('.account-card')).to_have_count(1)
    other.evaluate('''async () => {
      const saved = await JournalStore.read();
      saved.data.accounts = saved.data.accounts.slice(0, 2);
      await JournalStore.save(saved.data, saved.revision);
      const channel = new BroadcastChannel('propfolio-updates');
      channel.postMessage({}); channel.close();
    }''')
    expect(page.locator('.account-card')).to_have_count(2)
    expect(page.locator('[data-action="accounts-next"]')).to_have_count(0)
    passed('Snapshot yang mengecil mengembalikan halaman akun ke rentang hasil yang tersedia')


def run():
    os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(ROOT / '.cache/ms-playwright'))
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=str(ROOT)))
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    errors = []
    external = []
    cases = [edit_race, cancel_refresh, delete_race, nested_confirmation, import_race,
             stale_after_save, queued_reads, demo_race, delete_active_filters,
             rename_active_firm, refresh_pagination]
    try:
        with sync_playwright() as playwright:
            browser = launch_browser(playwright)
            try:
                for case in cases:
                    context = browser.new_context(viewport={'width': 1440, 'height': 1000})
                    try:
                        context.on('page', lambda page: page.on('pageerror', lambda error: errors.append(str(error))))
                        context.on('request', lambda request: external.append(request.url)
                                   if not request.url.startswith(f'http://127.0.0.1:{server.server_port}/') else None)
                        page = context.new_page()
                        page.goto(f'http://127.0.0.1:{server.server_port}/')
                        expect(page.locator('#app-content')).to_be_visible()
                        seed(page)
                        other = context.new_page()
                        other.goto(page.url)
                        expect(other.locator('#app-content')).to_be_visible()
                        case(page, other)
                    finally:
                        context.close()
                assert not errors, errors
                assert not external, external
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=5)
        assert not worker.is_alive(), 'Server tes belum berhenti'
    print(json.dumps({'status': 'passed', 'checks': CHECKS, 'page_errors': errors,
                      'external_requests': external}, indent=2), flush=True)


if __name__ == '__main__':
    run()
