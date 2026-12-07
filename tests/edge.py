"""Additional browser checks for constraints and basic accessible dialog behavior."""
import json
from datetime import date, timedelta
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from browser_support import launch_browser

OUT=Path(__file__).resolve().parent/'output'
results=[]
with sync_playwright() as p:
    browser=launch_browser(p)
    page=browser.new_page(viewport={'width':1280,'height':900})
    page.goto('http://127.0.0.1:8787/')
    expect(page.locator('#app-content')).to_be_visible()
    page.locator('.topbar [data-action="account"]').click()
    expect(page.locator('#editor')).to_be_visible()
    for name,value in [('firm','Boundary QA'),('name','Precision'),('size','10000'),('price','99.999')]:
        page.locator('#f-'+name).fill(value)
    page.locator('#save-record').click()
    expect(page.locator('#editor')).to_be_visible()
    assert not page.locator('#f-price').evaluate('(el)=>el.validity.valid')
    assert page.evaluate('()=>JournalStore.read()')['data']['accounts']==[]
    results.append('Reject money precision beyond cents before persistence')
    page.locator('#f-price').fill('0')
    page.locator('#f-date').fill((date.today()+timedelta(days=1)).isoformat())
    page.locator('#save-record').click()
    assert not page.locator('#f-date').evaluate('(el)=>el.validity.valid')
    results.append('Reject future purchase date in form')
    page.locator('#f-date').fill(date.today().isoformat())
    page.locator('#f-receipt').set_input_files({'name':'unsafe.svg','mimeType':'image/svg+xml','buffer':b'<svg></svg>'})
    page.locator('#save-record').click()
    expect(page.locator('#form-error')).to_contain_text('PNG, JPG, WebP, atau PDF')
    assert page.evaluate('()=>JournalStore.read()')['data']['accounts']==[]
    results.append('Reject unsupported attachment without partial save')
    before_unreadable = page.evaluate('()=>JournalStore.read()')
    page.locator('#f-receipt').set_input_files({'name':'fictional-unreadable.png','mimeType':'image/png','buffer':b'fictional unreadable fixture'})
    page.evaluate('''() => {
      window.__qaFileReader = window.FileReader;
      window.FileReader = class {
        readAsDataURL() {
          this.error = new DOMException('Unreadable fictional fixture', 'NotReadableError');
          queueMicrotask(() => this.onerror(new ProgressEvent('error')));
        }
      };
    }''')
    try:
        page.locator('#save-record').click()
        expect(page.locator('#form-error')).to_have_text('Bukti tidak dapat dibaca.')
        expect(page.locator('#editor')).to_be_visible()
        expect(page.locator('#save-record')).to_be_enabled()
        expect(page.locator('#f-firm')).to_have_value('Boundary QA')
        expect(page.locator('#f-name')).to_have_value('Precision')
        assert page.evaluate('()=>JournalStore.read()') == before_unreadable
        results.append('Unreadable attachment preserves journal revision and editable form')
    finally:
        page.evaluate('''() => {
          window.FileReader = window.__qaFileReader;
          delete window.__qaFileReader;
        }''')
    page.locator('#f-receipt').set_input_files([])
    page.locator('#save-record').click()
    expect(page.locator('#editor')).not_to_be_visible()
    expect(page.locator('[data-metric="roi"]')).to_have_text('—')
    results.append('Zero-price account accepted with undefined ROI')
    page.locator('.topbar [data-action="account"]').click()
    page.keyboard.press('Escape')
    expect(page.locator('#editor')).not_to_be_visible()
    assert page.locator('.topbar [data-action="account"]').evaluate('(el)=>el===document.activeElement')
    results.append('Dialog Escape and focus return work')
    page.locator('.sidebar [data-nav="settings"]').click()
    page.locator('#page-settings [data-action="demo"]').click()
    for width in [320,375,590,820,900,1024,1280]:
        page.set_viewport_size({'width':width,'height':900})
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), width
        assert page.locator('.topbar [data-action="account"]').is_visible()
    results.append('Overview stays within viewport at seven additional widths')
    expect(page.locator('.topbar [data-action="account"]')).to_be_disabled()
    assert page.evaluate('()=>JournalStore.read()')['data']['accounts'][0]['firm']=='Boundary QA'
    results.append('Demo edits blocked and real journal unchanged')
    report={'status':'passed','count':len(results),'checks':results}
    (OUT/'edge-result.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
    browser.close()
