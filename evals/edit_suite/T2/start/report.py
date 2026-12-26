"""Print a short summary of a text file.

Usage: python report.py INPUT_FILE
"""
import argparse
import sys


def read_lines(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read().splitlines()


def summarise(lines):
    words = sum(len(line.split()) for line in lines)
    chars = sum(len(line) for line in lines)
    return [f"lines: {len(lines)}", f"words: {words}", f"chars: {chars}"]


def build_parser():
    parser = argparse.ArgumentParser(description="Print a summary of a text file.")
    parser.add_argument("input", help="the text file to summarise")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    lines = read_lines(args.input)
    for row in summarise(lines):
        print(row)
    return 0


if __name__ == "__main__":
    sys.exit(main())
