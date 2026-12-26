def price(items, code=None):
    """Total of (name, quantity, unit_price) items, less a discount code."""
    total = sum(qty * unit for _, qty, unit in items)
    if code is not None:
        key = code.upper()
        if key == "SAVE10":
            total *= 0.9
        elif key == "FLAT5":
            total = max(0.0, total - 5)
        else:
            raise ValueError("unknown code")
    return round(total, 2)
