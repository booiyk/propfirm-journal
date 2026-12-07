/* Pure ledger calculations. All persisted money values are integer USD cents. */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.Ledger = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';
  const ACCOUNT_STATUSES = ['challenge', 'funded', 'failed', 'closed'];
  const PAYOUT_STATUSES = ['received', 'pending'];
  const RECEIPT_LIMIT = 5 * 1024 * 1024;
  const BACKUP_LIMIT = 100 * 1024 * 1024;
  const RECEIPT_EXTENSIONS = { 'image/png': 'png', 'image/jpeg': 'jpg', 'image/webp': 'webp', 'application/pdf': 'pdf' };
  function todayIso() {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  }
  function moneyToCents(value) {
    const text = String(value).trim();
    if (!/^\d+(\.\d{1,2})?$/.test(text)) throw new Error('Gunakan nominal USD, misalnya 149.99, maksimal 2 desimal.');
    const [whole, fraction = ''] = text.split('.');
    const amount = Number(whole) * 100 + Number(fraction.padEnd(2, '0'));
    if (!Number.isSafeInteger(amount) || amount > 99999999999) throw new Error('Nominal terlalu besar.');
    return amount;
  }
  function validDate(value) {
    if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
    const d = new Date(`${value}T12:00:00Z`);
    return Number.isFinite(d.getTime()) && d.toISOString().slice(0, 10) === value;
  }
  function emptyData() { return { version: 1, accounts: [], costs: [], payouts: [] }; }
  function accountSummaries(data, ids) {
    const selected = ids ? new Set(ids) : null;
    const summaries = new Map();
    for (const account of data.accounts) {
      if (!selected || selected.has(account.id)) summaries.set(account.id, { cost: account.priceCents, received: 0, pending: 0 });
    }
    for (const row of data.costs) {
      const summary = summaries.get(row.accountId);
      if (summary) summary.cost += row.amountCents;
    }
    for (const row of data.payouts) {
      const summary = summaries.get(row.accountId);
      if (summary && row.status === 'received') summary.received += row.amountCents;
      else if (summary && row.status === 'pending') summary.pending += row.amountCents;
    }
    for (const summary of summaries.values()) {
      const { cost, received } = summary;
      Object.assign(summary, { net: received - cost, roi: cost > 0 ? (received - cost) / cost * 100 : null, remaining: Math.max(cost - received, 0), recovered: cost > 0 ? Math.min(received / cost * 100, 100) : 0 });
    }
    return summaries;
  }
  function accountStats(data, accountId) {
    return accountSummaries(data, [accountId]).get(accountId) || { cost: 0, received: 0, pending: 0, net: 0, roi: null, remaining: 0, recovered: 0 };
  }
  function totals(data, ids) {
    const summaries = accountSummaries(data, ids);
    const sum = { cost: 0, received: 0, pending: 0, net: 0, breakEven: 0 };
    for (const summary of summaries.values()) {
      for (const key of ['cost', 'received', 'pending', 'net']) sum[key] += summary[key];
      if (summary.cost > 0 && summary.remaining === 0) sum.breakEven += 1;
    }
    return { ...sum, count: summaries.size, roi: sum.cost > 0 ? sum.net / sum.cost * 100 : null };
  }
  function transactions(data, ids) {
    const accounts = new Map(data.accounts.filter(a => !ids || ids.includes(a.id)).map(a => [a.id, a]));
    const rows = [];
    for (const a of accounts.values()) rows.push({ id: a.id, accountId: a.id, date: a.date, type: 'purchase', label: 'Pembelian akun', amountCents: a.priceCents, status: 'paid', receipt: a.receipt, note: a.note, account: a });
    for (const c of data.costs) if (accounts.has(c.accountId)) rows.push({ ...c, type: 'cost', status: 'paid', account: accounts.get(c.accountId) });
    for (const p of data.payouts) if (accounts.has(p.accountId)) rows.push({ ...p, type: 'payout', label: p.status === 'received' ? 'Payout diterima' : 'Payout menunggu', account: accounts.get(p.accountId) });
    return rows.sort((a, b) => b.date.localeCompare(a.date) || b.id.localeCompare(a.id));
  }
  function monthly(data, ids, count = 6, now = new Date()) {
    const rows = transactions(data, ids);
    return Array.from({ length: count }, (_, i) => {
      const d = new Date(now.getFullYear(), now.getMonth() - count + i + 1, 1, 12);
      const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
      const bucket = rows.filter(r => r.date.slice(0, 7) === key);
      const cost = bucket.filter(r => r.type !== 'payout').reduce((sum, r) => sum + r.amountCents, 0);
      const received = bucket.filter(r => r.type === 'payout' && r.status === 'received').reduce((sum, r) => sum + r.amountCents, 0);
      return { key, date: d, cost, received, net: received - cost };
    });
  }
  const BACKUP_SIZE_ERROR = 'Backup lengkap melebihi batas 100 MiB. Kurangi lampiran besar agar journal tetap dapat dipulihkan; perubahan belum disimpan.';
  function checkData(input, onPolicyIssue = issue => { throw new Error(`Backup tidak valid: ${issue.message}`); }) {
    function insist(test, message) { if (!test) throw new Error(`Backup tidak valid: ${message}`); }
    insist(input && typeof input === 'object', 'versi tidak didukung.');
    insist(input.recovery !== true && input.format !== 'PropfolioRecovery', 'salinan pemulihan mentah perlu diperbaiki menjadi backup valid sebelum diimpor.');
    insist(input.version === 1, 'versi tidak didukung.');
    for (const key of ['accounts', 'costs', 'payouts']) insist(Array.isArray(input[key]) && input[key].length <= 20000, `daftar ${key} tidak valid atau terlalu besar.`);
    const ids = new Set();
    const accountIds = new Set();
    const today = todayIso();
    const text = (v, max = 200) => typeof v === 'string' && v.length <= max;
    const cents = v => Number.isSafeInteger(v) && v >= 0 && v <= 99999999999;
    function checkBase(row, collection) {
      const issue = (field, code, message) => onPolicyIssue({ collection, id: row.id, field, code, message }, row);
      insist(row && typeof row === 'object', 'baris harus berupa objek.');
      insist(typeof row.id === 'string' && /^[a-zA-Z0-9_-]{1,80}$/.test(row.id) && !ids.has(row.id), 'ID kosong, duplikat, atau tidak aman.');
      ids.add(row.id);
      insist(validDate(row.date), 'tanggal tidak valid.');
      if (row.date > today) issue('date', 'future-date', 'tanggal tidak boleh melewati hari ini.');
      insist(row.note === undefined || text(row.note, 10000), 'catatan terlalu panjang.');
      if (row.receipt != null) {
        const r = row.receipt;
        insist(r && text(r.name, 200) && ['image/png', 'image/jpeg', 'image/webp', 'application/pdf'].includes(r.type), 'jenis bukti tidak didukung.');
        const prefix = `data:${r.type};base64,`;
        insist(typeof r.data === 'string' && r.data.startsWith(prefix) && r.data.length <= prefix.length + Math.ceil(RECEIPT_LIMIT / 3) * 4, 'bukti rusak atau terlalu besar.');
        const payload = r.data.slice(prefix.length);
        let decoded;
        try { decoded = atob(payload); } catch (_) { insist(false, 'bukti rusak atau terlalu besar.'); }
        insist(decoded.length > 0 && decoded.length <= RECEIPT_LIMIT && btoa(decoded) === payload, 'bukti rusak atau terlalu besar.');
        const matches = r.type === 'image/png' ? decoded.startsWith('\x89PNG\r\n\x1a\n')
          : r.type === 'image/jpeg' ? decoded.startsWith('\xff\xd8\xff')
            : r.type === 'image/webp' ? decoded.startsWith('RIFF') && decoded.slice(8, 12) === 'WEBP'
              : decoded.startsWith('%PDF-');
        if (!matches) issue('receipt', 'receipt-signature', 'isi bukti tidak sesuai jenis file. Gunakan PNG, JPG, WebP, atau PDF asli.');
      }
    }
    for (const a of input.accounts) {
      checkBase(a, 'accounts');
      insist(text(a.firm, 100) && a.firm.trim() && text(a.name, 100) && a.name.trim(), 'nama firm atau akun kosong.');
      insist(cents(a.sizeCents) && cents(a.priceCents), 'nilai akun atau biaya tidak valid.');
      insist(ACCOUNT_STATUSES.includes(a.status), 'status akun tidak dikenal.');
      insist(a.order === undefined || text(a.order, 200), 'nomor pesanan tidak valid.');
      accountIds.add(a.id);
    }
    for (const c of input.costs) {
      checkBase(c, 'costs');
      insist(accountIds.has(c.accountId), 'biaya tidak memiliki akun.');
      insist(cents(c.amountCents) && c.amountCents > 0 && text(c.label, 120) && c.label.trim(), 'biaya tambahan tidak valid.');
    }
    for (const p of input.payouts) {
      checkBase(p, 'payouts');
      insist(accountIds.has(p.accountId), 'payout tidak memiliki akun.');
      insist(cents(p.amountCents) && p.amountCents > 0 && PAYOUT_STATUSES.includes(p.status), 'payout tidak valid.');
    }
    return input;
  }
  const dataShape = input => ({ version: 1, accounts: input.accounts, costs: input.costs, payouts: input.payouts });
  function validateData(input) {
    checkData(input);
    return JSON.parse(JSON.stringify(dataShape(input)));
  }
  function validateStoredData(input) {
    checkData(input, () => {});
    return JSON.parse(JSON.stringify(dataShape(input)));
  }
  function validationIssues(input) {
    const issues = [];
    checkData(input, issue => issues.push(issue));
    return issues;
  }
  function backupJson(data, exportedAt = new Date().toISOString()) {
    return JSON.stringify({ ...data, app: 'Propfolio', currency: 'USD', exportedAt }, null, 2);
  }
  function backupBytes(data) { return new Blob([backupJson(data)]).size; }
  function validateUpdate(input, previous) {
    let previousValid = false;
    try { checkData(previous, () => {}); previousValid = true; } catch (_) { /* Pemulihan data rusak tetap wajib memenuhi semua aturan input baru. */ }
    const previousRows = new Map();
    if (previousValid) for (const collection of ['accounts', 'costs', 'payouts']) {
      for (const row of previous[collection]) previousRows.set(`${collection}:${row.id}`, row);
    }
    checkData(input, (issue, after) => {
      const before = previousRows.get(`${issue.collection}:${issue.id}`);
      const unchanged = before && (issue.field === 'date' ? before.date === after.date : JSON.stringify(before.receipt) === JSON.stringify(after.receipt));
      if (!unchanged) throw new Error(`Backup tidak valid: ${issue.message}`);
    });
    const bytes = backupBytes(input);
    // Journal lama di atas batas hanya boleh mengecil sampai bisa dibuat backup normal.
    if (bytes > BACKUP_LIMIT && (!previousValid || bytes >= backupBytes(dataShape(previous)))) throw new Error(BACKUP_SIZE_ERROR);
    return input;
  }
  function serializeBackup(data, exportedAt = new Date().toISOString()) {
    checkData(data);
    const json = backupJson(data, exportedAt);
    if (new Blob([json]).size > BACKUP_LIMIT) throw new Error(BACKUP_SIZE_ERROR);
    return json;
  }
  function serializeRaw(record, exportedAt = new Date().toISOString()) {
    return JSON.stringify({ app: 'Propfolio', format: 'PropfolioRecovery', recovery: true, exportedAt, record: record ?? null }, null, 2);
  }
  function receiptFilename(receipt) {
    const extension = RECEIPT_EXTENSIONS[receipt?.type];
    if (!extension) throw new Error('Jenis bukti tidak didukung.');
    let name = String(receipt.name || 'bukti').split(/[\\/]/).pop()
      .replace(/[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069<>:"|?*]/g, '')
      .replace(/\.[^.]*$/, '').replace(/^[.\s]+|[.\s]+$/g, '').slice(0, 180);
    if (!name) name = 'bukti';
    if (/^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)/i.test(name)) name = `_${name}`;
    return `${name}.${extension}`;
  }
  function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  }
  return { ACCOUNT_STATUSES, PAYOUT_STATUSES, RECEIPT_LIMIT, BACKUP_LIMIT, todayIso, moneyToCents, validDate, emptyData, accountSummaries, accountStats, totals, transactions, monthly, validateData, validateStoredData, validationIssues, validateUpdate, backupBytes, serializeBackup, serializeRaw, receiptFilename, escapeHtml };
});
