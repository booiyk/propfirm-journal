/* IndexedDB persistence: atomic writes with optimistic revision checks. */
window.JournalStore = (() => {
  'use strict';
  let database;
  async function open() {
    if (database) return database;
    database = await new Promise((resolve, reject) => {
      const request = indexedDB.open('propfolio-local-v1', 1);
      request.onupgradeneeded = () => request.result.createObjectStore('workspace');
      request.onsuccess = () => {
        const db = request.result;
        db.onversionchange = () => { db.close(); location.reload(); };
        resolve(db);
      };
      request.onerror = () => reject(new Error('Penyimpanan browser tidak tersedia. Gunakan browser biasa, bukan mode privat, lalu coba lagi.'));
      request.onblocked = () => reject(new Error('Tutup tab journal lain agar penyimpanan bisa dibuka.'));
    });
    return database;
  }
  const normalizeRevision = value => Number.isSafeInteger(value) && value >= 0 && value < Number.MAX_SAFE_INTEGER ? value : 0;
  async function readRecord() {
    const db = await open();
    return new Promise((resolve, reject) => {
      const request = db.transaction('workspace', 'readonly').objectStore('workspace').get('journal');
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
  }
  async function read() {
    const value = await readRecord();
    const data = value ? Ledger.validateStoredData(value.data) : Ledger.emptyData();
    return { ...value, data, revision: normalizeRevision(value?.revision), savedAt: value?.savedAt ?? null, issues: Ledger.validationIssues(data), backupBytes: Ledger.backupBytes(data) };
  }
  async function readRevision() {
    return normalizeRevision((await readRecord())?.revision);
  }
  async function save(data, expectedRevision) {
    const safe = Ledger.validateStoredData(data);
    const db = await open();
    return new Promise((resolve, reject) => {
      const transaction = db.transaction('workspace', 'readwrite');
      const store = transaction.objectStore('workspace');
      const request = store.get('journal');
      let result, conflict = false, validationError;
      request.onsuccess = () => {
        const revision = normalizeRevision(request.result?.revision);
        if (revision !== expectedRevision) { conflict = true; transaction.abort(); return; }
        try { Ledger.validateUpdate(safe, request.result?.data); }
        catch (error) { validationError = error; transaction.abort(); return; }
        result = { data: safe, revision: normalizeRevision(revision + 1), savedAt: new Date().toISOString() };
        store.put(result, 'journal');
      };
      transaction.oncomplete = () => resolve(result);
      transaction.onabort = () => reject(validationError || new Error(conflict ? 'Data berubah di tab lain. Tutup formulir lalu muat ulang sebelum mengedit.' : 'Data belum tersimpan. Ruang penyimpanan mungkin penuh; hapus lampiran besar atau buat backup.'));
      transaction.onerror = () => { /* onabort reports the final result */ };
    });
  }
  async function backupTime(value) {
    const db = await open();
    return new Promise((resolve, reject) => {
      const transaction = db.transaction('workspace', value ? 'readwrite' : 'readonly');
      const store = transaction.objectStore('workspace');
      const request = value ? store.put(value, 'lastBackup') : store.get('lastBackup');
      let result;
      request.onsuccess = () => { result = value || request.result || null; };
      transaction.oncomplete = () => resolve(result);
      transaction.onerror = () => reject(transaction.error);
    });
  }
  return { read, readRaw: readRecord, readRevision, save, backupTime };
})();
