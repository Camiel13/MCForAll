"""Allow running MCForAll as ``python -m mcforall``."""
import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
