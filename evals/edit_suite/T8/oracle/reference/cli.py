import argparse
import sys

import pricing


def parse_item(text):
    name, qty, unit = text.split(":")
    return name, int(qty), float(unit)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Price a basket")
    parser.add_argument("items", nargs="+", type=parse_item, help="name:qty:unit_price")
    parser.add_argument("--code")
    args = parser.parse_args(argv)
    try:
        total = pricing.price(args.items, args.code)
    except ValueError:
        print("Unknown discount code: %s" % args.code, file=sys.stderr)
        return 2
    print("Total: %.2f" % total)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
