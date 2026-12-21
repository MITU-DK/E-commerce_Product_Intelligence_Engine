import test from 'node:test';
import assert from 'node:assert/strict';
import { compareReducer, initialCompareState } from '../src/reducers/compareReducer.js';
import { extractMedia, formatRule, formatVal } from '../src/productDisplay.js';

const item = (id) => ({ id, name: 'Product ' + id });
const add = (state, id) => compareReducer(state, { type: 'ADD_TO_COMPARE', payload: item(id) });

test('comparison keeps at most three distinct products', () => {
  let state = initialCompareState;
  for (const id of ['a', 'b', 'a', 'c', 'd']) state = add(state, id);
  assert.deepEqual(state.selectedProducts.map((p) => p.id), ['a', 'b', 'c']);
});

test('removing and clearing leave the other state intact and unknown actions are ignored', () => {
  let state = ['a', 'b'].reduce(add, initialCompareState);
  state = compareReducer(state, { type: 'REMOVE_FROM_COMPARE', payload: 'a' });
  assert.deepEqual(state.selectedProducts.map((p) => p.id), ['b']);
  assert.equal(state.maxProducts, 3);
  assert.equal(compareReducer(state, { type: 'NOPE' }), state);
  assert.deepEqual(compareReducer(state, { type: 'CLEAR_COMPARE' }).selectedProducts, []);
});

test('formatRule writes bounds with units, exclusivity and currency', () => {
  assert.equal(formatRule('max_price', { max_price: 50000 }), 'price ≤ ₹50,000');
  assert.equal(formatRule('max_price', { max_price: 50000, max_price_exclusive: true }), 'price < ₹50,000');
  assert.equal(formatRule('min_ram', { min_ram: 16 }), 'ram ≥ 16 GB');
  assert.equal(formatRule('max_weight', { max_weight: 1300 }), 'weight ≤ 1,300 g');
  assert.equal(formatRule('excluded_brands', { excluded_brands: ['HP', 'Dell'] }), 'Exclude HP, Dell');
  assert.equal(formatRule('brand', { brand: ['Lenovo'] }), 'brand = Lenovo');
});

test('formatVal tolerates list-like strings, objects and missing values', () => {
  assert.equal(formatVal("['USB-C', 'HDMI']"), 'USB-C, HDMI');
  assert.equal(formatVal("[broken, 'x"), "[broken, 'x");
  assert.equal(formatVal({ a: 1 }), '{"a":1}');
  assert.equal(formatVal(null), '');
  assert.equal(formatVal(16), '16');
});

test('media extraction accepts only http(s) links and ignores non-string specs', () => {
  const media = extractMedia({
    'Image URL': 'https://cdn.example/x.png', 'Product Link': 'javascript:alert(1)', ram: 16,
  });
  assert.deepEqual(media, { imageUrl: 'https://cdn.example/x.png', productUrl: null });
  assert.deepEqual(extractMedia(undefined), { imageUrl: null, productUrl: null });
});

test('decision model presets lock only RAM and use category defaults', async () => {
  const { preset, initial, fmt, describe, money } = await import('../src/decisions/model.js');
  const laptop = preset('laptop');
  assert.deepEqual(Object.keys(laptop.goals), ['price', 'ram', 'weight', 'display']);
  assert.deepEqual(Object.entries(laptop.goals).filter(([, g]) => g.locked).map(([k]) => k), ['ram']);
  assert.equal(initial('price', 'phone').target, 18000);
  assert.equal(initial('price', 'laptop').target, 50000);
  assert.equal(preset('headphone').goals.price.target, 3000);
  assert.equal(money(1234567), '₹12,34,567');
  assert.equal(fmt('weight', 1300), '1300 g');
  assert.equal(fmt('ram', null), 'Unverified');
  assert.equal(describe({ price: { op: 'max', target: 56990 }, display: null }), 'Price ≤ ₹56,990 · Any panel');
});
