import test from 'node:test';
import assert from 'node:assert/strict';
import { uploadReducer, initialUploadState } from '../src/reducers/uploadReducer.js';
import { searchReducer, initialSearchState } from '../src/reducers/searchReducer.js';
import { extractMedia } from '../src/productDisplay.js';

test('changing the file discards the previous revision and indexing status', () => {
  const staged = uploadReducer(initialUploadState, {
    type: 'UPLOAD_SUCCESS',
    payload: { revision: 'first', count: 1, invalid_rows: 0, duplicates: 0 },
  });
  const busy = uploadReducer(staged, { type: 'EMBED_START' });
  for (const type of ['SET_FILE', 'INVALID_FILE']) {
    const next = uploadReducer(busy, { type, payload: 'new.csv' });
    assert.equal(next.revision, null);
    assert.equal(next.embedStatus.type, 'idle');
  }
});

test('late requests cannot restore results after publication', () => {
  const pending = searchReducer(initialSearchState, { type: 'SEARCH_START', requestId: 1 });
  const cleared = searchReducer(pending, { type: 'CLEAR_RESULTS' });
  for (const type of ['SEARCH_SUCCESS', 'SEARCH_ERROR']) {
    assert.equal(searchReducer(cleared, { type, requestId: 1 }), cleared);
  }
});

test('comparison and search accept only web links', () => {
  assert.deepEqual(extractMedia({ image: ['a'], product_link: 'file:///private' }), {
    imageUrl: null,
    productUrl: null,
  });
});

test('filter labels preserve bounds, units and brand exclusions', async () => {
  const { formatRule } = await import('../src/productDisplay.js');
  const filters = {
    min_ram: 8,
    max_price: 50000,
    max_price_exclusive: true,
    excluded_brands: ['HP', 'Dell'],
  };
  assert.equal(formatRule('min_ram', filters), 'ram ≥ 8 GB');
  assert.equal(formatRule('max_price', filters), 'price < ₹50,000');
  assert.equal(formatRule('excluded_brands', filters), 'Exclude HP, Dell');
});

import { refineSearch } from '../src/refine.js';

test('follow-ups resolve positions, preserve constraints and change the budget', () => {
  const rows = [
    { price: 500, specs: {} },
    { price: 600, specs: { battery: '4500mAh' } },
  ];
  assert.equal(
    refineSearch('phones', {}, 'cheaper than the second one with better battery', rows).query,
    'phones, under ₹600 with over 4500mAh',
  );
  assert.deepEqual(
    refineSearch('laptops under ₹50,000', { max_price: '45000', brand: 'Dell' }, 'budget 60k', rows),
    { query: 'laptops, up to 60k', selection: { brand: 'Dell' } },
  );
  assert.throws(() => refineSearch('laptops', {}, 'better battery', rows), /missing/);
});
