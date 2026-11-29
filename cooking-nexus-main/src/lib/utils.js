export const addDays = (n) => {
  const d = new Date();
  d.setDate(d.getDate() + n);
  const year = d.getFullYear();
  return `${year}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
};

export const humanDate = (iso) => iso ? new Date(`${iso}T12:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' }) : '—';

export const expiryInfo = (date) => {
  if (!date) return { label: 'Not tracked', tone: 'neutral' };
  const now = new Date(); now.setHours(0,0,0,0);
  const target = new Date(`${date}T00:00:00`);
  const days = Math.round((target - now) / 86400000);
  return days < 0 ? { label: 'Expired', tone: 'danger' }
    : days <= 3 ? { label: 'Expiring soon', tone: 'warning' }
    : { label: 'Normal', tone: 'success' };
};


const invariantWords = new Set([
  'asparagus', 'couscous', 'hummus', 'molasses',
  'citrus', 'cress', 'watercress', 'anise',
  'oats', 'grits', 'greens', 'chives',
  'species', 'fish', 'rice', 'pasta',
  'haggis', 'miso'
]);

export const normalizeIngredient = (x) => {
  const name = String(x ?? '')
    .trim()
    .toLowerCase()
    .replace(/\s+/g, ' ');

  return name.replace(/\S+$/, word => {
    if (
      invariantWords.has(word) ||
      /(?:ss|us|is)$/.test(word)
    ) {
      return word;
    }

    if (word === 'tomatoes' || word === 'potatoes') {
      return word.slice(0, -2);
    }

    if (word === 'leaves') {
      return 'leaf';
    }

    if (/[^aeiou]ies$/.test(word)) {
      return word.slice(0, -3) + 'y';
    }

    if (/(?:ches|shes|xes|zzes|sses)$/.test(word)) {
      return word.slice(0, -2);
    }

    return word.length > 2 && word.endsWith('s')
      ? word.slice(0, -1)
      : word;
  });
};

const ingredientName = ingredient => {
  return typeof ingredient === 'string'
    ? ingredient
    : ingredient?.name;
};

const nameSet = items => {
  return new Set(
    items
      .map(item => normalizeIngredient(ingredientName(item)))
      .filter(Boolean)
  );
};

export const ingredientsOwned = (recipe, pantry) => {
  const owned = nameSet(pantry);

  return (recipe.ingredients ?? []).filter(ingredient =>
    owned.has(
      normalizeIngredient(ingredientName(ingredient))
    )
  );
};
export const ingredientsMissing = (recipe, pantry) => {
  const owned = nameSet(pantry);

  return (recipe.ingredients ?? []).filter(ingredient =>
    !owned.has(
      normalizeIngredient(ingredientName(ingredient))
    )
  );
};

export const shoppingAdditions = (
  recipe,
  pantry,
  current
) => {
  const seen = nameSet([...pantry, ...current]);
  const additions = [];

  for (const ingredient of recipe.ingredients ?? []) {
    const name = String(ingredientName(ingredient) ?? '')
      .trim()
      .replace(/\s+/g, ' ');

    const key = normalizeIngredient(name);

    if (!key || seen.has(key)) {
      continue;
    }

    seen.add(key);

    additions.push({
      name,
      quantity: 1,
      unit: ''
    });
  }

  return additions;
};
export const getErrorMessage = (error) => error?.message || 'Something went wrong. Please try again.';
export const timeAgo = () => 'Recently'; // demo data has no synchronized server timestamps
export const initial = (value) => (value || '?').slice(0, 1).toUpperCase();
export const parseTags = (s) => String(s || '').split(',').map(x => x.trim()).filter(Boolean);
