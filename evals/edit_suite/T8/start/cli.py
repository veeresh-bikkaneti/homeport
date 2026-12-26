import argparse

import pricing


def parse_item(text):
    name, qty, unit = text.split(":")
    return name, int(qty), float(unit)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Price a basket")
    parser.add_argument("items", nargs="+", type=parse_item, help="name:qty:unit_price")
    args = parser.parse_args(argv)
    print("Total: %.2f" % pricing.price(args.items))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
