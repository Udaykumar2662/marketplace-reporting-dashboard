"""Turn a daily marketplace sales feed into a reporting pack that proves itself.

The governing rule, enforced in ``tieout.py``: a figure on any grid must equal
the same figure on every other grid. If they disagree, no page is written.
"""

__version__ = "0.2.0"

__all__ = ["load", "metrics", "render", "tieout"]
