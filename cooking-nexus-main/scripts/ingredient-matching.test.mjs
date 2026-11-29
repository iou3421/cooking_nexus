import test from 'node:test';
import assert from 'node:assert/strict';

import {
  normalizeIngredient,
  shoppingAdditions,
  ingredientsMissing
} from '../src/lib/utils.js';

import { httpApi } from '../src/api/http.js';

const recipe = {
  ingredients: [
    '  TOMATOES ',
    { name: 'Chicken   Breast' },
    'Onions',
    'onion',
    'Cheeses',
    'cheese',
    'Rice',
    '  '
  ]
};

const pantry = [
  { name: 'tomato' },
  { name: 'chicken breasts' }
];

const current = [
  { name: 'ONION', is_checked: true }
];


test('normalization handles common plurals', () => {
  const equivalent = [
    ['Tomatoes', 'tomato'],
    ['potatoes', 'potato'],
    ['cheeses', 'cheese'],
    ['berries', 'berry'],
    ['chicken breasts', 'chicken breast'],
    ['bay leaves', 'bay leaf'],
    ['hummus', 'hummus']
  ];

  for (const [a, b] of equivalent) {
    assert.equal(
      normalizeIngredient(a),
      normalizeIngredient(b)
    );
  }

  const distinct = [
    ['garlic powder', 'garlic'],
    ['rice', 'rice flour'],
    ['molasses', 'molass'],
    ['bass', 'bas']
  ];

  for (const [a, b] of distinct) {
    assert.notEqual(
      normalizeIngredient(a),
      normalizeIngredient(b)
    );
  }
});


test('shopping additions exclude owned and duplicate items', () => {
  assert.deepEqual(
    shoppingAdditions(recipe, pantry, current)
      .map(i => i.name),
    ['Cheeses', 'Rice']
  );

  assert.equal(
    ingredientsMissing(
      { ingredients: ['Tomatoes'] },
      pantry
    ).length,
    0
  );
});


test('live adapter prevents repeated additions', async () => {
  const original = globalThis.fetch;
  const list = [...current];

  globalThis.fetch = async (url, options) => {
    if (url.endsWith('/pantry')) {
      return Response.json(pantry);
    }

    if (options.method === 'GET') {
      return Response.json(list);
    }

    const item = JSON.parse(options.body);

    list.push(item);

    return Response.json(item, {
      status: 201
    });
  };

  try {
    assert.deepEqual(
      await httpApi.shopping.addMissing(recipe),
      { count: 2 }
    );

    assert.deepEqual(
      await httpApi.shopping.addMissing(recipe),
      { count: 0 }
    );

    assert.equal(list.length, 3);
  } finally {
    globalThis.fetch = original;
  }
});