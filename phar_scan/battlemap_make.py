"""The first version's entry point. Maps are now made by battlemap_run.py (the stages on a map model); this file
only passes the call on, so an old shortcut still works."""
import sys
from battlemap_run import make, main      # noqa: F401

if __name__ == '__main__':
    sys.exit(main(sys.argv))
