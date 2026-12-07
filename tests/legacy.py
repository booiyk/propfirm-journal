"""Pemulihan dan perbaikan journal lama dengan data fiktif dalam profil terisolasi."""
from datetime import date
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from browser_support import launch_browser, BROWSER_NAME

OUT=Path(__file__).resolve().parent/'output'
OUT.mkdir(parents=True,exist_ok=True)
CHECKS=[]
ERRORS=[]

def passed(text):
    CHECKS.append(text)
    print('PASS:',text,flush=True)

def seed(page, kind):
    return page.evaluate('''kind => new Promise((resolve,reject) => {
      const account=id=>({id,date:'2024-01-01',firm:'Fictional Legacy',name:id,sizeCents:1000000,priceCents:10000,status:'funded'});
      let data={version:1,accounts:[account('legacy-date'),account('legacy-receipt')],costs:[],payouts:[]};
      if(kind==='policy'){
        data.accounts[0].date='2099-01-01';
        data.accounts[1].receipt={name:'legacy.pdf',type:'application/pdf',data:'data:application/pdf;base64,'+btoa('Fictional legacy bytes')};
      }else if(kind==='oversize'){
        const receipt={name:'fixture.pdf',type:'application/pdf',data:'data:application/pdf;base64,'+btoa('%PDF-'+'X'.repeat(Ledger.RECEIPT_LIMIT-5))};
        data.accounts=Array.from({length:17},(_,i)=>({...account('oversize-'+i),receipt}));
      }else data.accounts='structurally corrupt fixture';
      const record={data,revision:7,savedAt:'2024-01-01T00:00:00.000Z'};
      const request=indexedDB.open('propfolio-local-v1',1);
      request.onerror=()=>reject(request.error);
      request.onsuccess=()=>{
        const db=request.result,tx=db.transaction('workspace','readwrite');
        tx.objectStore('workspace').put(record,'journal');
        tx.oncomplete=()=>{db.close();resolve(kind==='oversize'?{accounts:17}:record);};
        tx.onabort=()=>{db.close();reject(tx.error);};
      };
    })''',kind)

def policy_case(page):
    original=seed(page,'policy')
    page.reload()
    expect(page.locator('#app-content')).to_be_visible()
    expect(page.locator('#maintenance-notice')).to_be_visible()
    snapshot=page.evaluate('() => JournalStore.read()')
    assert snapshot['data']==original['data'] and len(snapshot['issues'])==2
    expect(page.locator('.sidebar [data-action="export"]')).to_be_disabled()
    passed('Journal tanggal/lampiran legacy terbuka utuh dengan masalah per baris dan ekspor normal dibatasi')
    with page.expect_download() as download:
        page.locator('#maintenance-notice [data-action="raw-export"]').click()
    target=OUT/'legacy-raw-copy.json';download.value.save_as(str(target))
    raw=json.loads(target.read_text())
    assert raw['format']=='PropfolioRecovery' and raw['recovery'] is True and raw['record']==original
    page.locator('#import-file').set_input_files({'name':'legacy.recovery.json','mimeType':'application/json','buffer':target.read_bytes()})
    expect(page.locator('.toast.error').last).to_contain_text('salinan pemulihan mentah')
    assert page.evaluate('() => JournalStore.readRaw()')==original
    passed('Salinan mentah mempertahankan record/revisi persis dan ditolak sebagai impor normal')
    page.locator('.sidebar [data-nav="activity"]').click()
    page.locator('[data-action="receipt"]').click()
    expect(page.locator('.toast.error').last).to_contain_text('Bukti lama')
    passed('Lampiran legacy yang tidak cocok signature tidak dapat diunduh sebagai dokumen normal')
    page.locator('#maintenance-notice [data-id="legacy-date"]').click()
    page.locator('#f-date').fill(date.today().isoformat())
    page.locator('#save-record').click()
    expect(page.locator('#editor')).not_to_be_visible()
    snapshot=page.evaluate('() => JournalStore.read()')
    assert len(snapshot['issues'])==1 and snapshot['data']['accounts'][1]==original['data']['accounts'][1]
    passed('Satu tanggal dapat diperbaiki tanpa menolak atau mengubah lampiran legacy pada baris lain')
    page.locator('#maintenance-notice [data-id="legacy-receipt"]').click()
    page.locator('[name="removeReceipt"]').check()
    page.locator('#save-record').click()
    expect(page.locator('#editor')).not_to_be_visible()
    expect(page.locator('#maintenance-notice')).not_to_be_visible()
    expect(page.locator('.sidebar [data-action="export"]')).to_be_enabled()
    assert not page.evaluate('() => JournalStore.read()')['issues']
    passed('Menghapus bukti bermasalah menyelesaikan perbaikan dan mengaktifkan backup normal')

def oversized_case(page):
    seed(page,'oversize');page.reload()
    expect(page.locator('#app-content')).to_be_visible(timeout=30000)
    expect(page.locator('#maintenance-notice')).to_contain_text('melebihi batas')
    before=page.evaluate('async () => {const s=await JournalStore.read();return {bytes:s.backupBytes,revision:s.revision};}')
    assert before['bytes']>100*1024*1024
    page.locator('.sidebar [data-nav="accounts"]').click()
    for index in range(3):
        page.locator(f'[data-account="oversize-{index}"] [data-action="detail"]').click()
        page.locator('#editor [data-action="edit-purchase"]').first.click()
        page.locator('[name="removeReceipt"]').check()
        page.locator('#save-record').click()
        expect(page.locator('#editor')).not_to_be_visible(timeout=30000)
        current=page.evaluate('async () => {const s=await JournalStore.read();return {bytes:s.backupBytes,revision:s.revision,count:s.data.accounts.length,receipts:s.data.accounts.filter(a=>a.receipt).length};}')
        assert current['bytes']<before['bytes'] and current['revision']==before['revision']+1
        assert current['count']==17 and current['receipts']==16-index
        if index<2: assert current['bytes']>100*1024*1024
        before=current
    assert current['bytes']<=100*1024*1024
    expect(page.locator('#maintenance-notice')).not_to_be_visible()
    expect(page.locator('.sidebar [data-action="export"]')).to_be_enabled()
    passed('Tujuh belas lampiran maksimum dapat dikurangi bertahap sampai di bawah100MiB tanpa menghapus akun')

def corrupt_case(page):
    original=seed(page,'corrupt');page.reload()
    expect(page.locator('#fatal-error')).to_be_visible()
    with page.expect_download() as download:
        page.locator('#recovery-tools [data-action="raw-export"]').click()
    target=OUT/'corrupt-raw-copy.json';download.value.save_as(str(target))
    assert json.loads(target.read_text())['record']==original
    passed('Startup korup tetap menyediakan salinan mentah tanpa menulis ulang record asal')

with sync_playwright() as playwright:
    browser=launch_browser(playwright)
    try:
        for case in [policy_case,oversized_case,corrupt_case]:
            context=browser.new_context(viewport={'width':1440,'height':1000},accept_downloads=True)
            try:
                page=context.new_page();page.on('pageerror',lambda error:ERRORS.append(str(error)))
                page.goto('http://127.0.0.1:8787/')
                expect(page.locator('#app-content')).to_be_visible()
                case(page)
            finally:context.close()
    finally:browser.close()
assert not ERRORS,ERRORS
report={'status':'passed','browser':BROWSER_NAME,'count':len(CHECKS),'checks':CHECKS,'errors':ERRORS}
(OUT/'legacy-result.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2),flush=True)
