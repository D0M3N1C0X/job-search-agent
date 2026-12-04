"""`python3 -m jsa <command>`. The commands live in `jsa.cli`; this module only starts them."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
