import order


def summary(orders):
    return round(sum(order.compute_total(items) for items in orders), 2)
