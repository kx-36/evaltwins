"""Deterministic paired release checks with no model calls."""

from .core import VERSION as __version__
from .core import Policy, compare
from .inputs import InputError
from .report import export, markdown
from .table import compare_table

__all__ = ["InputError", "Policy", "__version__", "compare", "compare_table", "export", "markdown"]
