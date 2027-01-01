"""Interactive, local-only name review."""

import argparse
import sys
from pathlib import Path

from .entities import Pair, review


def confirm(pair: Pair) -> bool:
    print(
        f"Replace every {ascii(pair.source)} with {ascii(pair.target)}? "
        f"Lexical {pair.lexical:.2f}, concept overlap {pair.semantic:.2f}"
    )
    return input("Type merge to accept, Enter to skip: ") == "merge"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("column")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        parser.error("Review requires an interactive terminal")
    try:
        with args.source.open("rb") as stream:
            raw = stream.read(25_000_001)
        result = review(raw, args.column, confirm)
        with args.output.open("xb") as stream:
            stream.write(result)
    except (OSError, EOFError, ValueError) as exc:
        parser.error(str(exc))
    print(
        "Saved reviewed CSV." if raw != result else "No changes. Saved original bytes."
    )


if __name__ == "__main__":
    main()
