"""A copy of the look that several apps on one computer share: its colours, letters and light-or-dark choice.

A script writes this folder from one source, so nothing in it is changed by hand; tests/test_look.py
checks that. Spyglass uses look.css (the page imports it), look.json (the page's tests read the
colours) and shared_look.py (radar/api/look.py). The other files belong to the copy.
"""
