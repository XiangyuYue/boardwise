"""Compatibility import for the original Q2a comparison on selected geometry.

Use boardwise.core.pcbreturn.return_evidence with a resolved net-path query
for physical-layer and via validation. The Q2a comparator accepts its caller's
choice of copper, as in the original development reports.
"""

from boardwise.core.pcbreturn import query_return

__all__ = ["query_return"]
