def add_item(cart, name, price, qty=1):
    if price < 0 or qty < 1:
        raise ValueError("price must be >= 0 and qty >= 1")
    old_qty = cart[name][1] if name in cart else 0
    cart[name] = (price, old_qty + qty)


def remove_item(cart, name):
    if name not in cart:
        raise KeyError(name)
    del cart[name]


def item_count(cart):
    return sum(qty for _, qty in cart.values())


def total(cart):
    return round(sum(price * qty for price, qty in cart.values()), 2)
