// Helper to extract image and product link from specifications
export const extractMedia = (specs) => {
  let imageUrl = null;
  let productUrl = null;
  if (specs) {
    for (const [key, val] of Object.entries(specs)) {
      if (typeof val !== 'string') continue;
      const lowerKey = key.toLowerCase();
      if (lowerKey.includes('image url') || lowerKey.includes('image_url') || lowerKey === 'image') {
        if (/^https?:\/\//i.test(val)) imageUrl = val;
      } else if (lowerKey.includes('product link') || lowerKey.includes('product_link') || lowerKey.includes('product url') || lowerKey.includes('product_url')) {
        if (/^https?:\/\//i.test(val)) productUrl = val;
      }
    }
  }
  return { imageUrl, productUrl };
};

// Helper to format stringified arrays/lists nicely for display
export const formatVal = (val) => {
  if (val == null) return '';
  if (typeof val === 'string' && val.startsWith('[') && val.endsWith(']')) {
    try {
      const normalized = val.replace(/'/g, '"');
      const parsed = JSON.parse(normalized);
      if (Array.isArray(parsed)) {
        return parsed.join(', ');
      }
    } catch {
      return val.replaceAll('[', '').replaceAll(']', '').replaceAll("'", '');
    }
  }
  return typeof val === 'object' ? JSON.stringify(val) : String(val ?? '');
};


export function formatRule(key, filters) {
  const value = filters[key];
  if (key === 'excluded_brands') return 'Exclude ' + value.join(', ');
  const [bound, field] = key.split('_');
  if (!field) return bound + ' = ' + [value].flat().join(' or ');
  const op = bound === 'max' ? ['≤', '<'] : ['≥', '>'];
  const unit = ({ ram: ' GB', storage: ' GB', weight: ' g', battery: ' mAh' })[field] || '';
  return field + ' ' + op[filters[key + '_exclusive'] ? 1 : 0] + ' ' +
    (field === 'price' ? '₹' : '') + value.toLocaleString('en-IN') + unit;
}
