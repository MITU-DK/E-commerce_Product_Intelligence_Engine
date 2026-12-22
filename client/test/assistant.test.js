import test from 'node:test';
import assert from 'node:assert/strict';
import { loosen, toCard } from '../src/assistant.js';

test('a suggested change becomes a sentence the shopper can send', () => {
  const changes = [
    { change_to: { price: 57990 }, matches: 2 },
    { change_to: { display: null }, matches: 3 },
  ];
  assert.deepEqual(loosen(changes), [{ text: 'Up to ₹57990 is fine', matches: 2 }]);
  assert.deepEqual(loosen(undefined), []);
});

test('catalog rows become product cards', () => {
  const card = toCard({ product_id: 'a', name: 'A', price: 1 }, 'v1');
  assert.equal(card.id, 'a');
  assert.equal(card.version, 'v1');
  assert.deepEqual(card.offers, []);
});
