def compute_total(items):
    """Sum of price times quantity."""
    return round(sum(price * qty for price, qty in items), 2)
