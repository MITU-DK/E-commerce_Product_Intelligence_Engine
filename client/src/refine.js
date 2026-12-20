// Relative requests refer to the first visible result unless the shopper names a position.
export function refineSearch(query, selection, text, rows) {
  let next = query;
  const filters = { ...selection };
  const ordinal = text.match(/\b(first|second|third)(?: one| result)?\b/i);
  const position = ordinal ? ['first', 'second', 'third'].indexOf(ordinal[1].toLowerCase()) : 0;
  const item = rows[position];
  let clause = text.trim().replace(/^(show me|show|only show)\s+/i, '');
  if (/\b(cheaper|better battery|higher rated|better rated|more ram)\b/i.test(clause)) {
    if (!item) throw new Error('Choose a visible result for comparison or enter a specific limit.');
    clause = clause
      .replace(/\s+than (?:the )?(first|second|third)(?: one| result)?/i, '')
      .replace(/\bcheaper( ones)?\b/i, 'under ₹' + item.price);
    if (/\b(higher|better) rated\b/i.test(clause)) {
      if (item.rating == null) throw new Error('This result has no rating to compare.');
      clause = clause.replace(/\b(higher|better) rated\b/i, 'above ' + item.rating + ' stars');
    }
    if (/better battery/i.test(clause)) {
      const mah = String(item.specs.battery).match(/(\d+)\s*mah/i);
      if (!mah) throw new Error('Battery capacity in mAh is missing for this result.');
      clause = clause.replace(/better battery/i, 'over ' + mah[1] + 'mAh');
    }
    if (/more ram/i.test(clause)) {
      const gb = String(item.specs.ram).match(/(\d+)\s*gb/i);
      if (!gb) throw new Error('RAM is missing for this result.');
      clause = clause.replace(/more ram/i, 'over ' + gb[1] + 'GB RAM');
      delete filters.ram;
      next = next.replace(/(?:at least |over )?\d+\s*gb ram\b/gi, '');
    }
  }
  const budget = clause.match(/^(?:change (?:the )?budget to|budget|up to|under)\s*₹?([\d,]+k?)$/i);
  if (budget) {
    next = next.replace(
      /\b(?:up to|under|below|at most)\s*₹?[\d,]+k?\b(?!\s*(?:gb|tb|kg|mah|g|stars)\b)/gi,
      '',
    );
    delete filters.max_price;
    clause = (/^under/i.test(clause) ? 'under ' : 'up to ') + budget[1];
  }
  next = [next.trim().replace(/[, ]+$/, ''), clause].filter(Boolean).join(', ');
  if (next.length > 512) throw new Error('Start a new search to keep the query under 512 characters.');
  return { query: next, selection: filters };
}
