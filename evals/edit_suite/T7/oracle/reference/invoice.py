from order import compute_total


def invoice_line(customer, items):
    return "%s owes %.2f" % (customer, compute_total(items))
