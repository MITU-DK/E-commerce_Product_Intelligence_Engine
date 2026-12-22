// Plain sentences the server's parser understands, so a limit only changes because the shopper said it.
const sentences = {
  price: (value) => `Up to ₹${value} is fine`,
  weight: (value) => `Weight up to ${value} g is fine`,
  ram: (value) => `At least ${value}GB RAM is fine`,
  storage: (value) => `At least ${value}GB storage is fine`,
  battery: (value) => `At least ${value} mAh battery is fine`,
  rating: (value) => `Rating at least ${value} is fine`,
};

export function loosen(changes) {
  return (changes ?? []).flatMap(({ change_to: change, matches }) => {
    const entries = Object.entries(change);
    if (!entries.every(([key, value]) => sentences[key] && typeof value === 'number')) return [];
    return [{ text: entries.map(([key, value]) => sentences[key](value)).join(' and '), matches }];
  });
}

export function toCard(product, version) {
  return {
    ...product,
    id: product.product_id,
    version,
    specs: product.specs ?? {},
    offers: product.offers ?? [],
    offerBasis: product.offer_basis,
    sources: [],
  };
}
