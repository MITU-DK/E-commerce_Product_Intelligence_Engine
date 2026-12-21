"""Shape a catalog row for the client: the row plus its seller offers and the evidence behind them."""


def card(index, row):
    pid = row["product_id"]
    return dict(row, offers=index.entities.offers(pid, index.products, index.all_ids),
                offer_basis=index.entities.evidence.get(pid))
