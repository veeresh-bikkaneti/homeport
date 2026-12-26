def price(items):
    """Total of (name, quantity, unit_price) items."""
    return round(sum(qty * unit for _, qty, unit in items), 2)
