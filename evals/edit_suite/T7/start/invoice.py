from order import calc_total


def invoice_line(customer, items):
    return "%s owes %.2f" % (customer, calc_total(items))
