from __future__ import annotations

from .exporters.html_exporter import build_html_report

try:
    from .exporters.pptx_exporter import build_pptx_report
except Exception:  # pragma: no cover
    build_pptx_report = None  # type: ignore[assignment]

__all__ = ["build_html_report", "build_pptx_report"]
