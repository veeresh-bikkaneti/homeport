import order


def summary(orders):
    return round(sum(order.calc_total(items) for items in orders), 2)
