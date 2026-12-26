def add(basket, name, unit_price, quantity):
    """Put an item in the basket."""
    basket[name] = {"unit_price": unit_price, "quantity": quantity}
    return basket
