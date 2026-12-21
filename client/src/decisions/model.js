export const fields = {
  price: ['Price', '₹', 'max', 50000, 7],
  ram: ['RAM', 'GB', 'min', 16, 5],
  weight: ['Weight', 'g', 'max', 1300, 4],
  display: ['Panel', '', 'eq', 'OLED', 3],
  storage: ['Storage', 'GB', 'min', 512, 5],
  rating: ['Rating', '/ 5', 'min', 4, 4],
  runtime: ['Battery life', 'hours', 'min', 10, 5],
  battery: ['Battery', 'mAh', 'min', 5000, 5],
  performance: ['Spec score', '/ 100', 'min', 70, 4],
};
export const templates = {
  laptop: ['price', 'ram', 'weight', 'display'],
  phone: ['price', 'ram', 'battery'],
  headphone: ['price', 'rating'],
};
export const ops = { min: '≥', max: '≤', gt: '>', lt: '<', eq: '=' };
export function initial(k, category) {
  const [, , op, value, priority] = fields[k];
  const target =
    { phone: { price: 18000, ram: 8, storage: 128, weight: 200 }, headphone: { price: 3000, weight: 250 } }[
      category
    ]?.[k] ?? value;
  return { op, target, priority, locked: k === 'ram' };
}
export function preset(category) {
  return { category, goals: Object.fromEntries(templates[category].map((k) => [k, initial(k, category)])) };
}
export const money = (n) => '₹' + n.toLocaleString('en-IN');
export function fmt(k, n) {
  if (n == null) return 'Unverified';
  return k === 'price' ? money(n) : [n, fields[k][1]].join(' ').trim();
}
export const rule = (k, g) => fields[k][0] + ' ' + ops[g.op] + ' ' + fmt(k, g.target);
export const describe = (edits) =>
  Object.entries(edits)
    .map(([k, g]) => (g ? rule(k, g) : 'Any panel'))
    .join(' · ');
