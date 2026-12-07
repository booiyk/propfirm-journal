const test = require('node:test');
const assert = require('node:assert/strict');
const Ledger = require('../core.js');

function account(overrides = {}) {
  return {
    id: 'acct-a',
    date: '2024-01-05',
    firm: 'Fictional Firm',
    name: '10K Challenge',
    sizeCents: 1000000,
    priceCents: 10000,
    status: 'funded',
    ...overrides,
  };
}

function cost(overrides = {}) {
  return {
    id: 'cost-a',
    accountId: 'acct-a',
    date: '2024-02-01',
    label: 'Platform fee',
    amountCents: 2000,
    ...overrides,
  };
}

function payout(overrides = {}) {
  return {
    id: 'payout-a',
    accountId: 'acct-a',
    date: '2024-02-15',
    amountCents: 6000,
    status: 'received',
    ...overrides,
  };
}

function data({ accounts = [account()], costs = [], payouts = [] } = {}) {
  return { version: 1, accounts, costs, payouts };
}

function receipt(overrides = {}) {
  return {
    name: 'receipt.pdf',
    type: 'application/pdf',
    data: 'data:application/pdf;base64,JVBERi0=',
    ...overrides,
  };
}

function validBackup(overrides = {}) {
  return data({
    accounts: [account({
      id: 'acct-import',
      status: 'challenge',
      order: 'ORDER-1',
      note: 'Fictional fixture',
      receipt: receipt(),
    })],
    costs: [cost({
      id: 'cost-import',
      accountId: 'acct-import',
      date: '2024-01-06',
      label: 'Activation fee',
      amountCents: 1500,
    })],
    payouts: [payout({
      id: 'payout-import',
      accountId: 'acct-import',
      date: '2024-02-01',
      amountCents: 3000,
      status: 'pending',
    })],
    ...overrides,
  });
}

test('moneyToCents parses USD with zero to two decimals', () => {
  assert.equal(Ledger.moneyToCents('149.99'), 14999);
  assert.equal(Ledger.moneyToCents('149.9'), 14990);
  assert.equal(Ledger.moneyToCents('149'), 14900);
  assert.equal(Ledger.moneyToCents('0.01'), 1);
  assert.equal(Ledger.moneyToCents(12), 1200);
});

test('moneyToCents rejects malformed, negative, and oversized amounts', () => {
  for (const value of ['', '1.001', '-1', '1e3', '1,00', 'USD 10']) {
    assert.throws(() => Ledger.moneyToCents(value), /Gunakan nominal USD/);
  }
  assert.equal(Ledger.moneyToCents('999999999.99'), 99999999999);
  assert.throws(() => Ledger.moneyToCents('1000000000'), /Nominal terlalu besar/);
});

test('validDate accepts real ISO calendar dates and rejects impossible dates', () => {
  assert.equal(Ledger.validDate('2024-02-29'), true);
  assert.equal(Ledger.validDate('2000-01-01'), true);
  for (const value of ['2023-02-29', '2024-04-31', '2024-1-01', '2024-01-1', '2024-01-01T12:00:00Z', '', null, 20240101]) {
    assert.equal(Ledger.validDate(value), false, String(value));
  }
});

test('emptyData returns the versioned empty ledger shape', () => {
  assert.deepEqual(Ledger.emptyData(), { version: 1, accounts: [], costs: [], payouts: [] });
});

test('accountStats charges purchase plus all additional costs and excludes pending from net ROI', () => {
  const result = Ledger.accountStats(data({
    accounts: [account({ id: 'acct-a', status: 'failed', priceCents: 10000 })],
    costs: [cost({ amountCents: 2000 })],
    payouts: [
      payout({ amountCents: 6000, status: 'received' }),
      payout({ id: 'payout-pending', amountCents: 8000, status: 'pending' }),
    ],
  }), 'acct-a');

  assert.deepEqual(result, {
    cost: 12000,
    received: 6000,
    pending: 8000,
    net: -6000,
    roi: -50,
    remaining: 6000,
    recovered: 50,
  });
});

test('accountStats includes closed accounts and caps recovered at 100 percent', () => {
  const result = Ledger.accountStats(data({
    accounts: [account({ id: 'acct-closed', status: 'closed', priceCents: 20000 })],
    costs: [cost({ id: 'cost-closed', accountId: 'acct-closed', amountCents: 5000 })],
    payouts: [payout({ id: 'payout-closed', accountId: 'acct-closed', amountCents: 30000 })],
  }), 'acct-closed');

  assert.equal(result.cost, 25000);
  assert.equal(result.received, 30000);
  assert.equal(result.pending, 0);
  assert.equal(result.net, 5000);
  assert.equal(result.roi, 20);
  assert.equal(result.remaining, 0);
  assert.equal(result.recovered, 100);
});

test('accountStats returns zero metrics for an unknown account', () => {
  assert.deepEqual(Ledger.accountStats(data(), 'missing'), {
    cost: 0,
    received: 0,
    pending: 0,
    net: 0,
    roi: null,
    remaining: 0,
    recovered: 0,
  });
});

test('zero-cost accounts have null ROI even when payouts exist', () => {
  const result = Ledger.accountStats(data({
    accounts: [account({ id: 'free', priceCents: 0, status: 'failed' })],
    payouts: [payout({ id: 'free-payout', accountId: 'free', amountCents: 1000 })],
  }), 'free');

  assert.equal(result.cost, 0);
  assert.equal(result.received, 1000);
  assert.equal(result.net, 1000);
  assert.equal(result.roi, null);
  assert.equal(result.remaining, 0);
  assert.equal(result.recovered, 0);
});

test('totals uses cost-weighted ROI and counts break-even accounts', () => {
  const result = Ledger.totals(data({
    accounts: [
      account({ id: 'acct-a', status: 'failed', priceCents: 10000 }),
      account({ id: 'acct-b', status: 'closed', priceCents: 20000 }),
    ],
    costs: [
      cost({ id: 'cost-a', accountId: 'acct-a', amountCents: 2000 }),
      cost({ id: 'cost-b', accountId: 'acct-b', amountCents: 5000 }),
    ],
    payouts: [
      payout({ id: 'payout-a', accountId: 'acct-a', amountCents: 6000 }),
      payout({ id: 'payout-a-pending', accountId: 'acct-a', amountCents: 8000, status: 'pending' }),
      payout({ id: 'payout-b', accountId: 'acct-b', amountCents: 30000 }),
      payout({ id: 'payout-b-pending', accountId: 'acct-b', amountCents: 9000, status: 'pending' }),
    ],
  }));

  assert.deepEqual(result, {
    cost: 37000,
    received: 36000,
    pending: 17000,
    net: -1000,
    breakEven: 1,
    count: 2,
    roi: (-1000 / 37000) * 100,
  });
});

test('totals filters by account IDs and returns null ROI for an empty selection', () => {
  const ledger = data({
    accounts: [
      account({ id: 'acct-a', priceCents: 10000 }),
      account({ id: 'acct-b', priceCents: 20000 }),
    ],
  });

  assert.deepEqual(Ledger.totals(ledger, ['acct-b']), {
    cost: 20000,
    received: 0,
    pending: 0,
    net: -20000,
    breakEven: 0,
    count: 1,
    roi: -100,
  });
  assert.deepEqual(Ledger.totals(ledger, []), {
    cost: 0,
    received: 0,
    pending: 0,
    net: 0,
    breakEven: 0,
    count: 0,
    roi: null,
  });
});

test('transactions emits purchases, costs, and payouts with status labels', () => {
  const ledger = data({
    accounts: [
      account({ id: 'acct-a', date: '2024-01-05' }),
      account({ id: 'acct-b', date: '2024-03-01', priceCents: 20000 }),
    ],
    costs: [cost({ id: 'cost-a', date: '2024-02-01' })],
    payouts: [
      payout({ id: 'payout-received', date: '2024-02-15', amountCents: 6000 }),
      payout({ id: 'payout-pending', accountId: 'acct-b', date: '2024-04-01', status: 'pending', amountCents: 7000 }),
    ],
  });
  const rows = Ledger.transactions(ledger);

  assert.equal(rows.length, 5);
  assert.deepEqual(rows.map(row => [row.type, row.id]), [
    ['payout', 'payout-pending'],
    ['purchase', 'acct-b'],
    ['payout', 'payout-received'],
    ['cost', 'cost-a'],
    ['purchase', 'acct-a'],
  ]);
  assert.equal(rows.find(row => row.id === 'payout-received').label, 'Payout diterima');
  assert.equal(rows.find(row => row.id === 'payout-pending').label, 'Payout menunggu');
  assert.equal(rows.find(row => row.id === 'cost-a').status, 'paid');
  assert.equal(rows.find(row => row.id === 'acct-a').accountId, 'acct-a');
});

test('transactions filters all row types by selected account IDs', () => {
  const ledger = data({
    accounts: [
      account({ id: 'acct-a' }),
      account({ id: 'acct-b', date: '2024-03-01' }),
    ],
    costs: [cost({ id: 'cost-b', accountId: 'acct-b' })],
    payouts: [payout({ id: 'payout-b', accountId: 'acct-b' })],
  });

  const rows = Ledger.transactions(ledger, ['acct-b']);
  assert.equal(rows.length, 3);
  assert.equal(rows.every(row => row.accountId === 'acct-b'), true);
});

test('monthly buckets use local calendar months and exclude pending payouts', () => {
  const ledger = data({
    accounts: [account({ id: 'acct-a', date: '2024-01-05', priceCents: 10000 })],
    costs: [cost({ id: 'cost-jan', date: '2024-01-10', amountCents: 2000 })],
    payouts: [
      payout({ id: 'payout-feb', date: '2024-02-10', amountCents: 5000 }),
      payout({ id: 'payout-mar-pending', date: '2024-03-10', amountCents: 7000, status: 'pending' }),
      payout({ id: 'payout-apr', date: '2024-04-10', amountCents: 8000 }),
    ],
  });
  const rows = Ledger.monthly(ledger, undefined, 6, new Date(2024, 5, 15, 9));

  assert.deepEqual(rows.map(row => row.key), ['2024-01', '2024-02', '2024-03', '2024-04', '2024-05', '2024-06']);
  assert.deepEqual(rows.map(({ key, cost: totalCost, received, net }) => ({ key, cost: totalCost, received, net })), [
    { key: '2024-01', cost: 12000, received: 0, net: -12000 },
    { key: '2024-02', cost: 0, received: 5000, net: 5000 },
    { key: '2024-03', cost: 0, received: 0, net: 0 },
    { key: '2024-04', cost: 0, received: 8000, net: 8000 },
    { key: '2024-05', cost: 0, received: 0, net: 0 },
    { key: '2024-06', cost: 0, received: 0, net: 0 },
  ]);
});

test('validateData accepts supported statuses, relations, amounts, dates, and receipts', () => {
  const input = validBackup();
  const result = Ledger.validateData(input);

  assert.deepEqual(result, input);
  assert.notStrictEqual(result, input);
  assert.notStrictEqual(result.accounts, input.accounts);
  result.accounts[0].name = 'changed only in clone';
  assert.equal(input.accounts[0].name, '10K Challenge');
});

test('validateData accepts every account and payout status', () => {
  const accounts = ['challenge', 'funded', 'failed', 'closed'].map((status, index) => account({
    id: `acct-status-${index}`,
    status,
  }));
  const payouts = ['received', 'pending'].map((status, index) => payout({
    id: `payout-status-${index}`,
    accountId: accounts[index].id,
    status,
  }));

  assert.doesNotThrow(() => Ledger.validateData(data({ accounts, payouts })));
});

test('validateData rejects unsupported versions and missing arrays', () => {
  assert.throws(() => Ledger.validateData({ version: 2, accounts: [], costs: [], payouts: [] }), /versi tidak didukung/);
  assert.throws(() => Ledger.validateData({ version: 1, accounts: [], costs: [] }), /daftar payouts tidak valid/);
  assert.throws(() => Ledger.validateData(null), /versi tidak didukung/);
});

test('validateData rejects malformed or duplicate IDs', () => {
  for (const id of ['', 'has space', 'slash/name', 'ümlaut']) {
    assert.throws(() => Ledger.validateData(data({ accounts: [account({ id })] })), /ID kosong, duplikat, atau tidak aman/);
  }
  assert.throws(() => Ledger.validateData(data({
    accounts: [account({ id: 'duplicate' }), account({ id: 'duplicate' })],
  })), /ID kosong, duplikat, atau tidak aman/);
  assert.throws(() => Ledger.validateData(validBackup({
    costs: [cost({ id: 'acct-import', accountId: 'acct-import' })],
  })), /ID kosong, duplikat, atau tidak aman/);
});

test('validateData rejects invalid dates, statuses, and account fields', () => {
  assert.throws(() => Ledger.validateData(data({ accounts: [account({ date: '2024-02-30' })] })), /tanggal tidak valid/);
  assert.throws(() => Ledger.validateData(data({ accounts: [account({ status: 'refunded' })] })), /status akun tidak dikenal/);
  assert.throws(() => Ledger.validateData(data({ accounts: [account({ firm: '   ' })] })), /nama firm atau akun kosong/);
  assert.throws(() => Ledger.validateData(data({ accounts: [account({ name: '' })] })), /nama firm atau akun kosong/);
  assert.throws(() => Ledger.validateData(data({ accounts: [account({ priceCents: 10.5 })] })), /nilai akun atau biaya tidak valid/);
  assert.throws(() => Ledger.validateData(data({ accounts: [account({ sizeCents: -1 })] })), /nilai akun atau biaya tidak valid/);
  assert.throws(() => Ledger.validateData(data({ accounts: [account({ order: 123 })] })), /nomor pesanan tidak valid/);
});

test('validateData rejects broken cost and payout relations and values', () => {
  assert.throws(() => Ledger.validateData(validBackup({
    costs: [cost({ accountId: 'missing-account' })],
  })), /biaya tidak memiliki akun/);
  assert.throws(() => Ledger.validateData(validBackup({
    costs: [cost({ accountId: 'acct-import', amountCents: 0 })],
  })), /biaya tambahan tidak valid/);
  assert.throws(() => Ledger.validateData(validBackup({
    costs: [cost({ accountId: 'acct-import', label: '  ' })],
  })), /biaya tambahan tidak valid/);
  assert.throws(() => Ledger.validateData(validBackup({
    payouts: [payout({ accountId: 'missing-account' })],
  })), /payout tidak memiliki akun/);
  assert.throws(() => Ledger.validateData(validBackup({
    payouts: [payout({ accountId: 'acct-import', amountCents: 0 })],
  })), /payout tidak valid/);
  assert.throws(() => Ledger.validateData(validBackup({
    payouts: [payout({ accountId: 'acct-import', status: 'rejected' })],
  })), /payout tidak valid/);
});

test('validateData rejects invalid receipt types, prefixes, and characters', () => {
  for (const badReceipt of [
    receipt({ type: 'text/plain' }),
    receipt({ data: 'data:application/pdf;base64,not-a-valid*payload' }),
    receipt({ data: 'data:image/png;base64,not-a-valid*payload' }),
    receipt({ data: 'data:image/png;base64,not-the-declared-type' }),
    receipt({ data: 'base64,JVBERi0=' }),
  ]) {
    assert.throws(() => Ledger.validateData(data({ accounts: [account({ receipt: badReceipt })] })), /jenis bukti tidak didukung|bukti rusak atau terlalu besar/);
  }
});

test('validateData rejects overlong notes and receipt names', () => {
  assert.throws(() => Ledger.validateData(data({
    accounts: [account({ note: 'x'.repeat(10001) })],
  })), /catatan terlalu panjang/);
  assert.throws(() => Ledger.validateData(data({
    accounts: [account({ receipt: receipt({ name: 'x'.repeat(201) }) })],
  })), /jenis bukti tidak didukung/);
});

test('validateData rejects empty receipt payloads as broken receipts', () => {
  const emptyPayload = receipt({ data: 'data:application/pdf;base64,' });
  assert.throws(() => Ledger.validateData(data({ accounts: [account({ receipt: emptyPayload })] })), /bukti rusak atau terlalu besar/);
});

test('validateData rejects malformed base64 padding in receipts', () => {
  const malformedPayload = receipt({ data: 'data:application/pdf;base64,A=' });
  assert.throws(() => Ledger.validateData(data({ accounts: [account({ receipt: malformedPayload })] })), /bukti rusak atau terlalu besar/);
});

test('moneyToCents avoids binary floating point rounding and keeps cents integral', () => {
  assert.equal(Ledger.moneyToCents('0.29'), 29);
  assert.equal(Ledger.moneyToCents('10.10'), 1010);
  assert.equal(Ledger.moneyToCents(' 0001.01 '), 101);
  assert.equal(Ledger.moneyToCents('0'), 0);
  for (const value of [NaN, Infinity, null, undefined, true, '+1', '.5', '1.', '0x10']) {
    assert.throws(() => Ledger.moneyToCents(value), /Gunakan nominal USD/);
  }
});

test('validDate handles leap-century rules and year/month boundaries', () => {
  for (const value of ['2000-02-29', '2024-12-31', '2025-01-01']) {
    assert.equal(Ledger.validDate(value), true, value);
  }
  for (const value of ['1900-02-29', '2100-02-29', '2024-00-01', '2024-13-01', '2024-01-00', '2024-01-32']) {
    assert.equal(Ledger.validDate(value), false, value);
  }
});

test('emptyData returns independent arrays for independent ledgers', () => {
  const first = Ledger.emptyData();
  const second = Ledger.emptyData();
  first.accounts.push(account());
  assert.deepEqual(second, { version: 1, accounts: [], costs: [], payouts: [] });
});

test('accountStats isolates accounts and includes multiple additional costs', () => {
  const ledger = data({
    accounts: [account(), account({ id: 'other', priceCents: 90000 })],
    costs: [
      cost({ id: 'activation', amountCents: 1500 }),
      cost({ id: 'reset', amountCents: 2500 }),
      cost({ id: 'other-fee', accountId: 'other', amountCents: 70000 }),
    ],
    payouts: [
      payout({ id: 'first-payment', amountCents: 8000 }),
      payout({ id: 'second-payment', amountCents: 6000 }),
      payout({ id: 'pending-payment', amountCents: 1000000, status: 'pending' }),
      payout({ id: 'other-payment', accountId: 'other', amountCents: 200000 }),
    ],
  });
  assert.deepEqual(Ledger.accountStats(ledger, 'acct-a'), {
    cost: 14000, received: 14000, pending: 1000000, net: 0,
    roi: 0, remaining: 0, recovered: 100,
  });
  assert.equal(Ledger.totals(ledger, ['acct-a']).breakEven, 1);
});

test('a free purchase with additional fees uses the fee as ROI denominator', () => {
  const result = Ledger.accountStats(data({
    accounts: [account({ priceCents: 0 })],
    costs: [cost({ amountCents: 2500 })],
    payouts: [payout({ amountCents: 5000 })],
  }), 'acct-a');
  assert.equal(result.cost, 2500);
  assert.equal(result.roi, 100);
});

test('pending-only payouts cannot recover costs or create break-even accounts', () => {
  const ledger = data({ payouts: [payout({ amountCents: 999999, status: 'pending' })] });
  assert.deepEqual(Ledger.accountStats(ledger, 'acct-a'), {
    cost: 10000, received: 0, pending: 999999, net: -10000,
    roi: -100, remaining: 10000, recovered: 0,
  });
  assert.equal(Ledger.totals(ledger).breakEven, 0);
});

test('totals keeps zero-cost ROI null and excludes free accounts from break-even count', () => {
  assert.deepEqual(Ledger.totals(data({
    accounts: [account({ priceCents: 0 })],
    payouts: [payout({ amountCents: 1000 })],
  })), {
    cost: 0, received: 1000, pending: 0, net: 1000,
    breakEven: 0, count: 1, roi: null,
  });
});

test('total ROI combines all receipts with all costs rather than averaging percentages', () => {
  const ledger = data({
    accounts: [account(), account({ id: 'large', priceCents: 90000 }), account({ id: 'free', priceCents: 0 })],
    payouts: [
      payout({ id: 'profitable', amountCents: 20000 }),
      payout({ id: 'gift', accountId: 'free', amountCents: 5000 }),
    ],
  });
  // The paid accounts individually return +100% and -100%, not a 0% total.
  assert.equal(Ledger.totals(ledger).roi, -75);
  assert.equal(Ledger.totals(ledger, ['acct-a', 'large']).roi, -80);
});

test('duplicate or unknown selected IDs do not duplicate transactions or totals', () => {
  const ledger = validBackup();
  const selection = ['acct-import', 'acct-import', 'missing'];
  assert.deepEqual(Ledger.totals(ledger, selection), Ledger.totals(ledger));
  assert.deepEqual(Ledger.transactions(ledger, selection), Ledger.transactions(ledger));
  assert.deepEqual(Ledger.transactions(ledger, []), []);
});

test('transactions consistently order equal dates by ID without mutating source arrays', () => {
  const ledger = data({
    costs: [cost({ id: 'cost-z', date: '2024-02-15' }), cost({ id: 'cost-a', date: '2024-02-15' })],
    payouts: [payout({ id: 'payout-z' }), payout({ id: 'payout-a' })],
  });
  const before = JSON.stringify(ledger);
  assert.deepEqual(Ledger.transactions(ledger).map(row => row.id), [
    'payout-z', 'payout-a', 'cost-z', 'cost-a', 'acct-a',
  ]);
  Ledger.accountStats(ledger, 'acct-a');
  Ledger.totals(ledger);
  Ledger.monthly(ledger, undefined, 6, new Date(2024, 2, 31, 23));
  assert.equal(JSON.stringify(ledger), before);
});

test('monthly handles leap day, month ends, year rollover, and out-of-window transactions', () => {
  const ledger = data({
    accounts: [account({ date: '2023-12-31', priceCents: 10000 })],
    costs: [
      cost({ id: 'before-window', date: '2023-11-30', amountCents: 100 }),
      cost({ id: 'new-year', date: '2024-01-01', amountCents: 500 }),
      cost({ id: 'leap-day', date: '2024-02-29', amountCents: 200 }),
      cost({ id: 'future', date: '2024-04-01', amountCents: 9999 }),
    ],
    payouts: [
      payout({ date: '2024-02-29', amountCents: 12000 }),
      payout({ id: 'future-payment', date: '2024-04-01', amountCents: 9999 }),
    ],
  });
  const rows = Ledger.monthly(ledger, undefined, 4, new Date(2024, 2, 31, 23, 59));
  assert.deepEqual(rows.map(row => [row.key, row.cost, row.received, row.net]), [
    ['2023-12', 10000, 0, -10000],
    ['2024-01', 500, 0, -500],
    ['2024-02', 200, 12000, 11800],
    ['2024-03', 0, 0, 0],
  ]);
  for (const row of rows) {
    assert.equal(row.date.getDate(), 1);
    assert.equal(row.date.getHours(), 12);
    assert.equal(`${row.date.getFullYear()}-${String(row.date.getMonth() + 1).padStart(2, '0')}`, row.key);
  }
});

test('monthly filters costs and payouts by account and supports an empty window', () => {
  const ledger = data({
    accounts: [account(), account({ id: 'other', priceCents: 90000 })],
    costs: [cost({ accountId: 'other' })],
    payouts: [payout({ accountId: 'other' })],
  });
  const now = new Date(2024, 1, 29, 23);
  assert.deepEqual(Ledger.monthly(ledger, ['acct-a'], 2, now).map(row => [row.cost, row.received]), [[10000, 0], [0, 0]]);
  assert.equal(Ledger.monthly(ledger, [], 2, now).every(row => row.cost === 0 && row.received === 0), true);
  assert.deepEqual(Ledger.monthly(ledger, undefined, 0, now), []);
});

test('monthly calendar keys remain correct in WIB, UTC, DST, and extreme offset timezones', () => {
  const { execFileSync } = require('node:child_process');
  const corePath = require.resolve('../core.js');
  const script = `
    const Ledger = require(${JSON.stringify(corePath)});
    const rows = Ledger.monthly(Ledger.emptyData(), undefined, 4, new Date(2024, 2, 31, 23, 59));
    process.stdout.write(JSON.stringify(rows.map(row => [row.key, row.date.getDate()])));
  `;
  for (const timezone of ['Asia/Jakarta', 'UTC', 'America/New_York', 'Pacific/Kiritimati']) {
    const output = execFileSync(process.execPath, ['-e', script], { env: { ...process.env, TZ: timezone }, encoding: 'utf8' });
    assert.deepEqual(JSON.parse(output), [['2023-12', 1], ['2024-01', 1], ['2024-02', 1], ['2024-03', 1]], timezone);
  }
});

test('validateData accepts an empty ledger, safe ID boundaries, and maximum integer cents', () => {
  assert.deepEqual(Ledger.validateData(Ledger.emptyData()), Ledger.emptyData());
  const ledger = data({
    accounts: [account({ id: 'a_-09AZ'.padEnd(80, 'x'), priceCents: 99999999999, sizeCents: 0 })],
    costs: [cost({ accountId: 'a_-09AZ'.padEnd(80, 'x'), amountCents: 99999999999 })],
    payouts: [payout({ accountId: 'a_-09AZ'.padEnd(80, 'x'), amountCents: 99999999999 })],
  });
  assert.deepEqual(Ledger.validateData(ledger), ledger);
});

for (const [collection, field, error] of [
  ['accounts', 'priceCents', /nilai akun atau biaya tidak valid/],
  ['accounts', 'sizeCents', /nilai akun atau biaya tidak valid/],
  ['costs', 'amountCents', /biaya tambahan tidak valid/],
  ['payouts', 'amountCents', /payout tidak valid/],
]) {
  test(`validateData rejects non-integer or out-of-range ${collection}.${field}`, () => {
    for (const value of ['100', null, undefined, false, -1, 0.1, NaN, Infinity, 100000000000, Number.MAX_SAFE_INTEGER + 1]) {
      const input = validBackup();
      input[collection][0][field] = value;
      assert.throws(() => Ledger.validateData(input), error, `${field} = ${String(value)}`);
    }
  });
}

for (const collection of ['accounts', 'costs', 'payouts']) {
  test(`validateData enforces row, ID, date, note, receipt, and array limits for ${collection}`, () => {
    const cases = [
      [row => { row.id = 'x'.repeat(81); }, /ID kosong, duplikat, atau tidak aman/],
      [row => { row.id = 123; }, /ID kosong, duplikat, atau tidak aman/],
      [row => { row.date = '2025-02-29'; }, /tanggal tidak valid/],
      [row => { row.note = 123; }, /catatan terlalu panjang/],
      [row => { row.note = 'x'.repeat(10001); }, /catatan terlalu panjang/],
      [row => { row.receipt = receipt({ type: 'image/svg+xml' }); }, /jenis bukti tidak didukung/],
    ];
    for (const [mutate, error] of cases) {
      const input = validBackup();
      mutate(input[collection][0]);
      assert.throws(() => Ledger.validateData(input), error);
    }
    const nullRow = validBackup();
    nullRow[collection][0] = null;
    assert.throws(() => Ledger.validateData(nullRow), /baris harus berupa objek/);
    const tooMany = validBackup();
    tooMany[collection] = new Array(20001).fill(null);
    assert.throws(() => Ledger.validateData(tooMany), new RegExp(`daftar ${collection} tidak valid atau terlalu besar`));
    const notArray = validBackup();
    notArray[collection] = {};
    assert.throws(() => Ledger.validateData(notArray), new RegExp(`daftar ${collection} tidak valid atau terlalu besar`));
  });
}

test('validateData rejects duplicate IDs across costs and payouts', () => {
  const ledger = validBackup();
  ledger.payouts[0].id = ledger.costs[0].id;
  assert.throws(() => Ledger.validateData(ledger), /ID kosong, duplikat, atau tidak aman/);
});

test('validateData rejects nonexistent, missing, and wrong-type account references', () => {
  for (const collection of ['costs', 'payouts']) {
    for (const accountId of [undefined, null, 123, '', 'acct-import-typo']) {
      const ledger = validBackup();
      ledger[collection][0].accountId = accountId;
      assert.throws(() => Ledger.validateData(ledger), /tidak memiliki akun/);
    }
  }
});

test('validateData enforces text length limits while preserving literal content', () => {
  const input = validBackup();
  input.accounts[0].firm = 'f'.repeat(100);
  input.accounts[0].name = '<img onerror="fictional()">';
  input.accounts[0].order = 'o'.repeat(200);
  input.accounts[0].note = 'n'.repeat(10000);
  input.costs[0].label = 'l'.repeat(120);
  assert.deepEqual(Ledger.validateData(input), input);
  for (const [collection, field, length] of [
    ['accounts', 'firm', 101], ['accounts', 'name', 101],
    ['accounts', 'order', 201], ['costs', 'label', 121],
  ]) {
    const ledger = validBackup();
    ledger[collection][0][field] = 'x'.repeat(length);
    assert.throws(() => Ledger.validateData(ledger), /Backup tidak valid/);
  }
});

test('validateData clones nested receipts and leaves invalid inputs unchanged', () => {
  const input = validBackup();
  const output = Ledger.validateData(input);
  output.accounts[0].receipt.name = 'changed.pdf';
  assert.equal(input.accounts[0].receipt.name, 'receipt.pdf');
  input.payouts[0].accountId = 'missing';
  const before = JSON.stringify(input);
  assert.throws(() => Ledger.validateData(input), /payout tidak memiliki akun/);
  assert.equal(JSON.stringify(input), before);
});

test('validateData accepts all supported receipt MIME types and optional null receipts', () => {
  const samples = [
    ['application/pdf', 'JVBERi0='],
    ['image/png', 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j7ioAAAAASUVORK5CYII='],
    ['image/jpeg', '/9j/2Q=='],
    ['image/webp', 'UklGRgQAAABXRUJQ'],
  ];
  for (const [type, payload] of samples) {
    const file = receipt({ type, data: `data:${type};base64,${payload}` });
    assert.doesNotThrow(() => Ledger.validateData(data({ accounts: [account({ receipt: file })] })));
  }
  assert.doesNotThrow(() => Ledger.validateData(data({ accounts: [account({ receipt: null })] })));
});

function sizedReceipt(byteLength) {
  // Synthetic file bytes exercise the import size boundary, not PDF rendering.
  const bytes = Buffer.alloc(byteLength);
  bytes.write('%PDF-1.7\n%%EOF\n');
  return receipt({ data: `data:application/pdf;base64,${bytes.toString('base64')}` });
}

test('validateData accepts a receipt exactly at the five MiB limit', () => {
  assert.equal(Ledger.RECEIPT_LIMIT, 5242880);
  assert.doesNotThrow(() => Ledger.validateData(data({
    accounts: [account({ receipt: sizedReceipt(5242880) })],
  })));
});

test('validateData rejects a receipt clearly beyond the five MiB limit', () => {
  assert.throws(() => Ledger.validateData(data({
    accounts: [account({ receipt: sizedReceipt(5243904) })],
  })), /bukti rusak atau terlalu besar/);
});

test('validateData rejects a receipt one byte above the five MiB limit', () => {
  assert.throws(() => Ledger.validateData(data({
    accounts: [account({ receipt: sizedReceipt(5242881) })],
  })), /bukti rusak atau terlalu besar/);
});

test('validateData rejects trailing comma content after the Base64 payload', () => {
  assert.throws(() => Ledger.validateData(data({
    accounts: [account({ receipt: receipt({ data: 'data:application/pdf;base64,JVBERi0=,ignored' }) })],
  })), /bukti rusak atau terlalu besar/);
});

test('escapeHtml escapes repeated and encoded-looking input without removing Unicode', () => {
  assert.equal(Ledger.escapeHtml('&lt;script&gt; && < > " \' Rp – selesai'), '&amp;lt;script&amp;gt; &amp;&amp; &lt; &gt; &quot; &#39; Rp – selesai');
});

test('escapeHtml escapes all HTML-sensitive characters and nullish values', () => {
  assert.equal(
    Ledger.escapeHtml(`<tag attr="x">Tom & 'Jerry'</tag>`),
    '&lt;tag attr=&quot;x&quot;&gt;Tom &amp; &#39;Jerry&#39;&lt;/tag&gt;',
  );
  assert.equal(Ledger.escapeHtml(null), '');
  assert.equal(Ledger.escapeHtml(undefined), '');
  assert.equal(Ledger.escapeHtml(0), '0');
});

test('todayIso follows the local date rather than UTC at midnight', () => {
  const { readFileSync } = require('node:fs');
  const { runInNewContext } = require('node:vm');
  class LocalDate extends Date {
    constructor(...args) { super(...(args.length ? args : ['2026-12-06T18:30:00Z'])); }
    getFullYear() { return 2026; }
    getMonth() { return 11; }
    getDate() { return 7; }
  }
  const context = { module: { exports: {} }, Date: LocalDate };
  runInNewContext(readFileSync(require.resolve('../core.js'), 'utf8'), context);
  assert.equal(context.module.exports.todayIso(), '2026-12-07');
});

test('validateData accepts today and rejects future dates for every row type', () => {
  const tomorrow = new Date();
  tomorrow.setDate(tomorrow.getDate() + 1);
  const future = `${tomorrow.getFullYear()}-${String(tomorrow.getMonth() + 1).padStart(2, '0')}-${String(tomorrow.getDate()).padStart(2, '0')}`;
  for (const collection of ['accounts', 'costs', 'payouts']) {
    const input = validBackup();
    input[collection][0].date = Ledger.todayIso();
    assert.doesNotThrow(() => Ledger.validateData(input));
    input[collection][0].date = future;
    assert.throws(() => Ledger.validateData(input), /tanggal tidak boleh melewati hari ini/);
  }
});

test('validateData rejects canonical Base64 whose bytes do not match the claimed MIME', () => {
  for (const type of ['image/png', 'image/jpeg', 'image/webp', 'application/pdf']) {
    const payload = Buffer.from(type === 'application/pdf' ? '<html>Fictional fixture</html>' : '%PDF-1.7\n%%EOF').toString('base64');
    assert.throws(() => Ledger.validateData(data({ accounts: [account({
      receipt: receipt({ type, data: `data:${type};base64,${payload}` }),
    })] })), /isi bukti tidak sesuai jenis file/);
  }
  const fakeWebp = Buffer.from('RIFFxxxxFAKE').toString('base64');
  assert.throws(() => Ledger.validateData(data({ accounts: [account({
    receipt: receipt({ type: 'image/webp', data: `data:image/webp;base64,${fakeWebp}` }),
  })] })), /isi bukti tidak sesuai jenis file/);
});

test('receiptFilename removes paths, control characters, unsafe extensions, and reserved names', () => {
  for (const [name, type, expected] of [
    ['invoice.pdf', 'application/pdf', 'invoice.pdf'],
    ['invoice.html', 'application/pdf', 'invoice.pdf'],
    ['../../invoice.exe', 'image/png', 'invoice.png'],
    ['C:\\fakepath\\receipt.jpg', 'image/jpeg', 'receipt.jpg'],
    ['image.jpeg', 'image/jpeg', 'image.jpg'],
    ['image.png', 'image/webp', 'image.webp'],
    ['\u202eunsafe\u0000.exe', 'application/pdf', 'unsafe.pdf'],
    ['CON.pdf', 'application/pdf', '_CON.pdf'],
    ['...', 'application/pdf', 'bukti.pdf'],
    ['', 'application/pdf', 'bukti.pdf'],
  ]) assert.equal(Ledger.receiptFilename({ name, type }), expected);
  assert.throws(() => Ledger.receiptFilename({ name: 'script.js', type: 'text/javascript' }), /Jenis bukti tidak didukung/);
  assert.ok(Ledger.receiptFilename({ name: 'a'.repeat(200) + '.exe', type: 'application/pdf' }).length <= 184);
});

test('accountSummaries returns complete isolated metrics and honors selected IDs', () => {
  const input = data({
    accounts: [account(), account({ id: 'free', priceCents: 0 })],
    costs: [cost()],
    payouts: [payout({ amountCents: 18000 }), payout({ id: 'pending', status: 'pending', amountCents: 9000 })],
  });
  const summaries = Ledger.accountSummaries(input);
  assert.ok(summaries instanceof Map);
  assert.deepEqual(summaries.get('acct-a'), { cost: 12000, received: 18000, pending: 9000, net: 6000, roi: 50, remaining: 0, recovered: 100 });
  assert.deepEqual(summaries.get('free'), { cost: 0, received: 0, pending: 0, net: 0, roi: null, remaining: 0, recovered: 0 });
  assert.deepEqual([...Ledger.accountSummaries(input, ['acct-a', 'acct-a', 'missing']).keys()], ['acct-a']);
  assert.equal(Ledger.accountSummaries(input, []).size, 0);
  summaries.get('acct-a').cost = 1;
  assert.equal(input.accounts[0].priceCents, 10000);
  assert.equal(Ledger.accountSummaries(input).get('acct-a').cost, 12000);
});

test('totals visits transaction relations linearly instead of rescanning for every account', () => {
  let reads = 0;
  const track = row => new Proxy(row, { get(target, key) { if (key === 'accountId') reads += 1; return Reflect.get(target, key); } });
  const input = data({
    accounts: Array.from({ length: 1000 }, (_, i) => account({ id: `a-${i}`, priceCents: 100 })),
    costs: Array.from({ length: 1000 }, (_, i) => track(cost({ id: `c-${i}`, accountId: `a-${i}`, amountCents: 10 }))),
    payouts: Array.from({ length: 1000 }, (_, i) => track(payout({ id: `p-${i}`, accountId: `a-${i}`, amountCents: 220 }))),
  });
  assert.deepEqual(Ledger.totals(input), { cost: 110000, received: 220000, pending: 0, net: 110000, breakEven: 1000, count: 1000, roi: 100 });
  assert.ok(reads <= 4000, `${reads} accountId reads for 2000 transactions`);
});

test('serializeBackup preserves the export envelope, Unicode, receipts, and pretty JSON round-trip', () => {
  const input = validBackup();
  input.accounts[0].name = 'Fiksi 日本 🙂';
  const exportedAt = '2026-12-07T00:00:00.000Z';
  const serialized = Ledger.serializeBackup(input, exportedAt);
  const parsed = JSON.parse(serialized);
  assert.equal(serialized, JSON.stringify({ ...input, app: 'Propfolio', currency: 'USD', exportedAt }, null, 2));
  assert.deepEqual(Ledger.validateData(parsed), input);
  assert.equal(Ledger.BACKUP_LIMIT, 104857600);
  assert.ok(new Blob([serialized]).size > serialized.length);
});

function journalStoreFixture(record) {
  const { readFileSync } = require('node:fs');
  const { runInNewContext } = require('node:vm');
  let current = structuredClone(record), opens = 0;
  const db = {
    transaction() {
      let aborted = false, next;
      const tx = {
        abort() { aborted = true; queueMicrotask(() => tx.onabort?.()); },
        objectStore() {
          return {
            get() {
              const request = {};
              queueMicrotask(() => {
                request.result = structuredClone(current);
                request.onsuccess?.();
                if (!aborted) queueMicrotask(() => {
                  if (!aborted) { if (next !== undefined) current = next; tx.oncomplete?.(); }
                });
              });
              return request;
            },
            put(value) { next = structuredClone(value); return {}; },
          };
        },
      };
      return tx;
    },
  };
  const context = { window: {}, Ledger, indexedDB: { open() {
    opens += 1;
    const request = {};
    queueMicrotask(() => { request.result = db; request.onsuccess(); });
    return request;
  } } };
  runInNewContext(readFileSync(require.resolve('../storage.js'), 'utf8'), context);
  return { store: context.window.JournalStore, current: () => current, opens: () => opens };
}

test('readRevision can recover metadata from invalid data and retains the conflict guard', async () => {
  const fixture = journalStoreFixture({ data: { version: 1, accounts: 'broken', costs: [], payouts: [] }, revision: 7 });
  assert.equal(await fixture.store.readRevision(), 7);
  await assert.rejects(fixture.store.read(), /daftar accounts tidak valid/);
  await assert.rejects(fixture.store.save(Ledger.emptyData(), 6), /Data berubah di tab lain/);
  assert.equal(fixture.current().data.accounts, 'broken');
  const saved = await fixture.store.save(Ledger.emptyData(), 7);
  assert.equal(saved.revision, 8);
  assert.equal(await fixture.store.readRevision(), 8);
  assert.equal((await fixture.store.read()).data.accounts.length, 0);
});

test('read, readRevision, and save normalize malformed revision metadata consistently', async () => {
  for (const revision of [undefined, null, '7', -1, 1.5, NaN, Infinity, Number.MAX_SAFE_INTEGER]) {
    const fixture = journalStoreFixture({ data: Ledger.emptyData(), revision });
    assert.equal(await fixture.store.readRevision(), 0);
    assert.equal((await fixture.store.read()).revision, 0);
    const saved = await fixture.store.save(Ledger.emptyData(), 0);
    assert.equal(saved.revision, 1);
    assert.equal(fixture.current().revision, 1);
  }
  assert.equal(await journalStoreFixture(undefined).store.readRevision(), 0);
});

test('save keeps revision reads consistent at the safe-integer boundary and rejects stale writers', async () => {
  const boundary = Number.MAX_SAFE_INTEGER - 1;
  const fixture = journalStoreFixture({ data: Ledger.emptyData(), revision: boundary });
  assert.equal((await fixture.store.read()).revision, boundary);
  const saved = await fixture.store.save(Ledger.emptyData(), boundary);
  assert.equal(saved.revision, 0);
  assert.equal((await fixture.store.read()).revision, saved.revision);
  assert.equal(await fixture.store.readRevision(), saved.revision);
  await assert.rejects(fixture.store.save(Ledger.emptyData(), boundary), /Data berubah di tab lain/);
  assert.equal(fixture.current().revision, saved.revision);
  const next = await fixture.store.save(Ledger.emptyData(), saved.revision);
  assert.equal(next.revision, 1);
  assert.equal((await fixture.store.read()).revision, next.revision);
});

test('sixteen maximum-size receipts are rejected for export and cannot grow a normal journal', async () => {
  const file = sizedReceipt(Ledger.RECEIPT_LIMIT);
  const input = data({ accounts: Array.from({ length: 16 }, (_, i) => account({ id: `large-${i}`, receipt: file })) });
  assert.throws(() => Ledger.serializeBackup(input), /Backup lengkap melebihi batas 100 MiB/);
  const fixture = journalStoreFixture({ data: Ledger.emptyData(), revision: 5 });
  await assert.rejects(fixture.store.save(input, 5), /Backup lengkap melebihi batas 100 MiB/);
  assert.equal(fixture.opens(), 1);
  assert.equal(fixture.current().revision, 5);
  assert.equal(fixture.current().data.accounts.length, 0);
});


function legacyBackup() {
  const input = validBackup();
  input.accounts[0].date = '9999-01-01';
  input.accounts[0].receipt = receipt({ data: `data:application/pdf;base64,${Buffer.from('Legacy accepted bytes').toString('base64')}` });
  input.costs[0].date = '9999-01-02';
  input.costs[0].receipt = receipt({ ...input.accounts[0].receipt, name: 'legacy-cost.pdf' });
  input.payouts[0].date = '9999-01-03';
  input.payouts[0].receipt = receipt({ ...input.accounts[0].receipt, name: 'legacy-payout.pdf' });
  return input;
}

test('stored validation preserves every legacy record and receipt while reporting all policy issues', async () => {
  const input = legacyBackup();
  const unchanged = structuredClone(input);
  const snapshot = await journalStoreFixture({ data: input, revision: 7, savedAt: '2026-12-07T00:00:00.000Z' }).store.read();
  assert.deepEqual(snapshot.data, input);
  assert.deepEqual(input, unchanged);
  assert.equal(snapshot.revision, 7);
  assert.equal(snapshot.savedAt, '2026-12-07T00:00:00.000Z');
  assert.equal(snapshot.backupBytes, Ledger.backupBytes(input));
  assert.deepEqual(snapshot.issues.map(({ collection, id, field, code }) => ({ collection, id, field, code })), [
    { collection: 'accounts', id: 'acct-import', field: 'date', code: 'future-date' },
    { collection: 'accounts', id: 'acct-import', field: 'receipt', code: 'receipt-signature' },
    { collection: 'costs', id: 'cost-import', field: 'date', code: 'future-date' },
    { collection: 'costs', id: 'cost-import', field: 'receipt', code: 'receipt-signature' },
    { collection: 'payouts', id: 'payout-import', field: 'date', code: 'future-date' },
    { collection: 'payouts', id: 'payout-import', field: 'receipt', code: 'receipt-signature' },
  ]);
  assert.ok(snapshot.issues.every(issue => typeof issue.message === 'string' && issue.message.length > 0));
  assert.throws(() => Ledger.validateData(input), /tanggal tidak boleh melewati hari ini/);
  assert.throws(() => Ledger.serializeBackup(input), /tanggal tidak boleh melewati hari ini/);
});

test('stored compatibility still rejects corrupt structure, invalid dates, and broken receipt encoding', () => {
  for (const mutate of [
    input => { input.costs[0].accountId = 'missing'; },
    input => { input.accounts[0].date = '2024-02-30'; },
    input => { input.accounts[0].receipt.data = 'data:application/pdf;base64,A='; },
    input => { input.accounts[0].receipt.type = 'text/html'; },
    input => { input.accounts[0].receipt = sizedReceipt(Ledger.RECEIPT_LIMIT + 1); },
  ]) {
    const input = validBackup();
    mutate(input);
    assert.throws(() => Ledger.validateStoredData(input), /Backup tidak valid/);
    assert.throws(() => Ledger.validationIssues(input), /Backup tidak valid/);
  }
});

test('legacy rows can be repaired one at a time without altering any other issue or attachment', async () => {
  const input = legacyBackup();
  const fixture = journalStoreFixture({ data: input, revision: 7 });
  const next = structuredClone(input);
  next.accounts[0].date = '2024-01-05';
  next.accounts[0].receipt = receipt();
  const saved = await fixture.store.save(next, 7);
  assert.equal(saved.revision, 8);
  assert.deepEqual(fixture.current().data, next);
  assert.deepEqual(fixture.current().data.costs, input.costs);
  assert.deepEqual(fixture.current().data.payouts, input.payouts);
  const snapshot = await fixture.store.read();
  assert.equal(snapshot.issues.length, 4);
  assert.ok(snapshot.issues.every(issue => issue.collection !== 'accounts'));
  const edited = structuredClone(next);
  edited.costs[0].note = 'Other fields remain editable during maintenance.';
  await fixture.store.save(edited, 8);
  assert.deepEqual(fixture.current().data.costs[0].receipt, input.costs[0].receipt);
  assert.equal(fixture.current().data.costs[0].date, input.costs[0].date);
});

test('safe update rejects new or changed legacy-policy violations in every collection', async () => {
  const previous = legacyBackup();
  for (const collection of ['accounts', 'costs', 'payouts']) {
    for (const mutate of [
      row => { row.date = '9999-02-01'; },
      row => { row.receipt.name = 'renamed-legacy.pdf'; },
      row => { row.receipt.data = `data:application/pdf;base64,${Buffer.from('Different invalid bytes').toString('base64')}`; },
    ]) {
      const next = structuredClone(previous);
      mutate(next[collection][0]);
      const fixture = journalStoreFixture({ data: previous, revision: 7 });
      await assert.rejects(fixture.store.save(next, 7), /tanggal tidak boleh melewati hari ini|isi bukti tidak sesuai jenis file/);
      assert.deepEqual(fixture.current().data, previous);
      assert.equal(fixture.current().revision, 7);
    }
    const next = structuredClone(previous);
    next[collection].push({ ...structuredClone(next[collection][0]), id: `new-${collection}` });
    const fixture = journalStoreFixture({ data: previous, revision: 7 });
    await assert.rejects(fixture.store.save(next, 7), /tanggal tidak boleh melewati hari ini/);
    assert.deepEqual(fixture.current().data, previous);
    next[collection][1].date = '2024-01-01';
    await assert.rejects(fixture.store.save(next, 7), /isi bukti tidak sesuai jenis file/);
    assert.equal(fixture.current().revision, 7);
  }
});

test('legacy policy allowances cannot transfer receipts to a different row or collection', () => {
  const previous = legacyBackup();
  const next = structuredClone(previous);
  next.accounts.push(account({ id: 'other-account', receipt: previous.accounts[0].receipt }));
  assert.throws(() => Ledger.validateUpdate(next, previous), /isi bukti tidak sesuai jenis file/);
  const moved = data({
    accounts: [account()],
    costs: [cost({ id: previous.accounts[0].id, receipt: previous.accounts[0].receipt })],
  });
  assert.throws(() => Ledger.validateUpdate(moved, previous), /isi bukti tidak sesuai jenis file/);
});

test('legacy update checks use the current atomic snapshot and retain stale-revision conflicts', async () => {
  const initial = legacyBackup();
  const fixture = journalStoreFixture({ data: initial, revision: 7 });
  const repaired = structuredClone(initial);
  repaired.accounts[0].date = '2024-01-05';
  repaired.accounts[0].receipt = receipt();
  await fixture.store.save(repaired, 7);
  await assert.rejects(fixture.store.save(initial, 7), /Data berubah di tab lain/);
  await assert.rejects(fixture.store.save(initial, 8), /tanggal tidak boleh melewati hari ini/);
  assert.equal(fixture.current().revision, 8);
  assert.deepEqual(fixture.current().data, repaired);
});

test('a previously valid local date remains readable and editable after timezone rollback', () => {
  const { execFileSync } = require('node:child_process');
  const script = `
    const NativeDate = Date;
    global.Date = class extends NativeDate { constructor(...args) { super(...(args.length ? args : ['2026-12-07T08:00:00.000Z'])); } };
    const Ledger = require('./core.js');
    const input = ${JSON.stringify(data({ accounts: [account({ date: '2026-12-07' })] }))};
    let strictAccepted = true;
    try { Ledger.validateData(input); } catch (_) { strictAccepted = false; }
    const edited = structuredClone(input);
    edited.accounts[0].note = 'Edited after timezone change';
    Ledger.validateUpdate(edited, input);
    process.stdout.write(JSON.stringify({ today: Ledger.todayIso(), strictAccepted, stored: Ledger.validateStoredData(input), issues: Ledger.validationIssues(input) }));
  `;
  const run = zone => JSON.parse(execFileSync(process.execPath, ['-e', script], { cwd: require('node:path').join(__dirname, '..'), env: { TZ: zone }, encoding: 'utf8' }));
  const before = run('Asia/Jakarta');
  const after = run('Pacific/Honolulu');
  assert.equal(before.today, '2026-12-07');
  assert.equal(before.strictAccepted, true);
  assert.equal(before.issues.length, 0);
  assert.equal(after.today, '2026-12-06');
  assert.equal(after.strictAccepted, false);
  assert.equal(after.issues[0].code, 'future-date');
  assert.deepEqual(after.stored, before.stored);
});

test('raw recovery serialization preserves the entire invalid record and is rejected as a normal import', async () => {
  const record = { data: { version: 1, accounts: 'broken', costs: [], payouts: [], custom: 'preserve me' }, revision: 7, savedAt: '2026-12-07T00:00:00.000Z', extraMetadata: { keep: true } };
  const fixture = journalStoreFixture(record);
  const rawRecord = await fixture.store.readRaw();
  assert.deepEqual(rawRecord, record);
  const exportedAt = '2026-12-07T08:00:00.000Z';
  const parsed = JSON.parse(Ledger.serializeRaw(rawRecord, exportedAt));
  assert.deepEqual(parsed.record, record);
  assert.equal(parsed.recovery, true);
  assert.equal(parsed.format, 'PropfolioRecovery');
  assert.equal(parsed.exportedAt, exportedAt);
  assert.throws(() => Ledger.validateData(parsed), /salinan pemulihan mentah/);
  assert.throws(() => Ledger.serializeBackup(parsed), /salinan pemulihan mentah/);
  assert.deepEqual(fixture.current(), record);
});

test('invalid stored structure cannot grant any legacy policy or oversized update allowance', async () => {
  const record = { data: { ...legacyBackup(), costs: 'broken' }, revision: 7 };
  const fixture = journalStoreFixture(record);
  await assert.rejects(fixture.store.save(legacyBackup(), 7), /tanggal tidak boleh melewati hari ini/);
  assert.deepEqual(fixture.current(), record);
  const saved = await fixture.store.save(validBackup(), 7);
  assert.equal(saved.revision, 8);
  assert.deepEqual(fixture.current().data, validBackup());
});

test('legacy oversized journals allow strictly shrinking saves until normal backup becomes possible', async () => {
  const file = sizedReceipt(Ledger.RECEIPT_LIMIT);
  const input = data({ accounts: Array.from({ length: 17 }, (_, i) => account({ id: `large-${i}`, receipt: file })) });
  const fixture = journalStoreFixture({ data: input, revision: 7 });
  const beforeBytes = Ledger.backupBytes(input);
  assert.ok(beforeBytes > Ledger.BACKUP_LIMIT);
  assert.equal((await fixture.store.read()).backupBytes, beforeBytes);
  assert.deepEqual(JSON.parse(Ledger.serializeRaw(await fixture.store.readRaw())).record.data, input);
  const next = { ...input, accounts: input.accounts.map((row, index) => index === 0 ? { ...row, receipt: null } : row) };
  const nextBytes = Ledger.backupBytes(next);
  assert.ok(nextBytes > Ledger.BACKUP_LIMIT && nextBytes < beforeBytes);
  await assert.rejects(fixture.store.save(next, 6), /Data berubah di tab lain/);
  assert.equal(fixture.current().revision, 7);
  const saved = await fixture.store.save(next, 7);
  assert.equal(saved.revision, 8);
  assert.equal(Ledger.backupBytes(fixture.current().data), nextBytes);
  assert.deepEqual(fixture.current().data, next);
  assert.throws(() => Ledger.serializeBackup(next), /Backup lengkap melebihi batas 100 MiB/);
  await assert.rejects(fixture.store.save(next, 8), /Backup lengkap melebihi batas 100 MiB/);
  const growth = { ...next, accounts: next.accounts.map((row, index) => index === 0 ? { ...row, note: 'New content would grow the still oversized journal.' } : row) };
  await assert.rejects(fixture.store.save(growth, 8), /Backup lengkap melebihi batas 100 MiB/);
  await assert.rejects(fixture.store.save(input, 8), /Backup lengkap melebihi batas 100 MiB/);
  assert.equal(fixture.current().revision, 8);
  assert.equal(Ledger.backupBytes(fixture.current().data), nextBytes);
  const smaller = { ...next, accounts: next.accounts.map((row, index) => index === 1 ? { ...row, receipt: null } : row) };
  assert.ok(Ledger.backupBytes(smaller) > Ledger.BACKUP_LIMIT);
  await fixture.store.save(smaller, 8);
  const final = { ...smaller, accounts: smaller.accounts.map((row, index) => index === 2 ? { ...row, receipt: null } : row) };
  assert.ok(Ledger.backupBytes(final) < Ledger.BACKUP_LIMIT);
  await fixture.store.save(final, 9);
  assert.equal(fixture.current().revision, 10);
  const backup = Ledger.serializeBackup(fixture.current().data);
  assert.deepEqual(Ledger.validateData(JSON.parse(backup)), final);
});
