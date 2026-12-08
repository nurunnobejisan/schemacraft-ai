"""CSV audit exporter summarizing page types, confidence, scores, missing fields, and errors."""

from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Union

from ..models import SiteAnalysisResult


def render_csv_audit(analysis: SiteAnalysisResult) -> str:
    """Render a full-site Schema.org audit CSV string."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "tab_title",
        "canonical_url",
        "page_type",
        "canonical_type",
        "confidence",
        "score",
        "existing_types",
        "generated_types",
        "needs_input_count",
        "missing_fields",
        "error_count",
        "warning_count",
        "classification_reasons",
    ])
    for pg in analysis.pages:
        errors = sum(1 for c in pg.checks if not c.passed and c.severity == "error")
        warnings = sum(1 for c in pg.checks if not c.passed and c.severity != "error")
        missing_str = "; ".join(f"{m.schema_type}.{m.field}" for m in pg.needs_input)
        writer.writerow([
            pg.tab_title,
            pg.canonical_url,
            pg.page_type,
            pg.canonical_type or pg.page_type,
            f"{pg.confidence:.2f}",
            pg.score,
            ", ".join(pg.existing_types),
            ", ".join(pg.generated_types),
            len(pg.needs_input),
            missing_str,
            errors,
            warnings,
            " | ".join(pg.classification_reasons),
        ])
    return buf.getvalue()


def export_csv_audit(analysis: SiteAnalysisResult, out_path: Union[str, Path]) -> Path:
    """Write the CSV audit report to disk and return the Path."""
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_csv_audit(analysis), encoding="utf-8")
    return path
