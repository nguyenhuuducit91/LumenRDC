#!/usr/bin/env python3
"""Run the whole test suite and hide warnings that aren't ours.

    python3 run_tests.py            # run everything
    python3 run_tests.py -v         # more detail

The system PyGObject (``gi/events.py``) still calls a few asyncio APIs marked for
removal in Python 3.16, so Python emits a DeprecationWarning every time gi is
used. That's a system-library warning, not our code. We filter them here and use
the default ``TextTestRunner`` (``warnings=None``) — unlike ``python -m unittest``,
which resets the filter to ``default`` and makes the warnings reappear.
"""

import sys
import unittest
import warnings


def main() -> int:
    warnings.filterwarnings("ignore", category=DeprecationWarning, module=r"gi\..*")

    verbosity = 2 if "-v" in sys.argv else 1
    suite = unittest.TestLoader().discover("tests", top_level_dir=".")
    result = unittest.TextTestRunner(verbosity=verbosity).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
