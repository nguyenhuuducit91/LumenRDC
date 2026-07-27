"""The automated test suite.

Run from the project root:

    python3 -m unittest discover -s tests -t .

The verification that needs a real Windows host (NLA logon, two-way clipboard,
audio, multiple monitors…) is out of scope for these tests — see docs/plan.md.

Run with ``python3 run_tests.py`` to auto-suppress the system PyGObject
DeprecationWarnings; ``python3 -m unittest`` still works but prints those
warnings.
"""
