"""Unified exporter package for JSON-LD, CSV audit, Markdown, HTML, and Multi-Tab Google Docs."""

from .csv_audit import export_csv_audit, render_csv_audit
from .gdocs import (
    _build_definition_batch,
    _build_page_batch,
    export_to_google_doc,
    get_gdocs_status,
    get_oauth_setup_guide,
    resolve_gdocs_bin,
)
from .jsonld import export_json_bundle, render_paste_snippet
from .markdown import format_script_pretty, render_markdown_deck, render_multitab_html

__all__ = [
    "_build_definition_batch",
    "_build_page_batch",
    "export_csv_audit",
    "export_json_bundle",
    "export_to_google_doc",
    "format_script_pretty",
    "get_gdocs_status",
    "get_oauth_setup_guide",
    "render_csv_audit",
    "render_markdown_deck",
    "render_multitab_html",
    "render_paste_snippet",
    "resolve_gdocs_bin",
]
