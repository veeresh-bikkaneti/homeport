import pricing
import store


def total_for(entries):
    """Total for a list of [name, unit_price, quantity] entries."""
    basket = {}
    for name, unit_price, quantity in entries:
        store.add(basket, name, unit_price, quantity)
    return round(sum(pricing.line_total(line) for line in basket.values()), 2)
