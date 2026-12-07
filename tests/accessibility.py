"""Pemeriksaan semantik, keyboard, dan sentuhan emulasi; bukan sertifikasi screen reader."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from browser_support import launch_browser, BROWSER_NAME, KEYBOARD_TAB

OUT=Path(__file__).resolve().parent/'output';OUT.mkdir(parents=True,exist_ok=True)
checks=[]
with sync_playwright() as p:
    browser=launch_browser(p)
    try:
        context=browser.new_context(viewport={'width':1440,'height':1000},reduced_motion='reduce')
        page=context.new_page();page.goto('http://127.0.0.1:8787/')
        expect(page.locator('#app-content')).to_be_visible()
        page.keyboard.press(KEYBOARD_TAB);expect(page.locator('.skip-link')).to_be_focused()
        page.keyboard.press('Enter');expect(page.locator('#main')).to_be_focused()
        checks.append('Skip link memindahkan fokus keyboard ke landmark utama')
        page.locator('[data-action="demo"]').click()
        for target in ['overview','accounts','activity','analytics','settings']:
            page.locator(f'.sidebar [data-nav="{target}"]').click()
            expect(page.locator(f'#page-{target}')).to_be_visible()
            assert 'heading' in page.locator('main').aria_snapshot()
            issues=page.evaluate('''() => {
              const visible=el=>Boolean(el.getClientRects().length);
              const ids=[...document.querySelectorAll('[id]')].map(el=>el.id);
              const issues=ids.filter((id,index)=>ids.indexOf(id)!==index).map(id=>'duplicate-id:'+id);
              for(const el of document.querySelectorAll('button,input:not([type="hidden"]),select,textarea')){
                if(!visible(el))continue;
                const labels=el.labels ? [...el.labels].map(x=>x.textContent).join(' ') : '';
                const name=el.getAttribute('aria-label') || labels || el.textContent;
                if(!name?.trim())issues.push('missing-name:'+el.tagName+'#'+el.id);
              }
              return issues;
            }''')
            assert not issues,(target,issues)
        checks.append('Lima halaman memiliki heading, nama kontrol, dan ID unik pada struktur aksesibilitas')
        page.locator('#demo-banner [data-action="demo-exit"]').click()
        page.locator('.topbar [data-action="account"]').click()
        expect(page.get_by_role('dialog',name='Tambah akun prop firm')).to_be_visible()
        expect(page.locator('#f-firm')).to_be_focused()
        page.locator('#f-price').fill('10.00')
        for label in ['Nama prop firm','Nama akun / paket','Besaran akun ($)','Harga pembelian ($)','Tanggal pembelian','Status akun']:
            assert page.get_by_label(label,exact=False).count()>=1,label
        page.keyboard.press('Escape');expect(page.locator('#editor')).not_to_be_visible()
        assert page.evaluate('document.activeElement !== document.body')
        checks.append('Dialog memiliki nama/label isian serta pengembalian fokus setelah Escape')
        context.close()
        touch=browser.new_context(viewport={'width':390,'height':844},has_touch=True,is_mobile=BROWSER_NAME!='firefox',reduced_motion='reduce')
        page=touch.new_page();page.goto('http://127.0.0.1:8787/')
        expect(page.locator('#app-content')).to_be_visible()
        page.locator('[data-action="demo"]').tap()
        for target in ['accounts','activity','analytics','settings','overview']:
            page.locator(f'#mobile-nav [data-nav="{target}"]').tap()
            expect(page.locator(f'#page-{target}')).to_be_visible()
        checks.append('Navigasi bawah merespons sentuhan yang disintesis pada lima halaman')
        page.locator('#demo-banner [data-action="demo-exit"]').tap()
        page.locator('.topbar [data-action="account"]').tap()
        expect(page.locator('#f-firm')).to_be_focused()
        assert page.locator('#f-firm').evaluate('el=>parseFloat(getComputedStyle(el).fontSize)')>=16
        page.screenshot(path=str(OUT/'accessibility-touch-dialog.png'),full_page=True)
        touch.close()
        checks.append('Form mobile menerima sentuhan dan memakai input minimal16px')
    finally:browser.close()
report={'status':'passed','browser':BROWSER_NAME,'count':len(checks),'checks':checks,'limits':'Sentuhan sintetis dan struktur ARIA; perangkat fisik, screen reader, dan Safari asli belum diuji.'}
(OUT/'accessibility-result.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
