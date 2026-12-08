"""Backward-compatible facade re-exporting engine.export modules."""

import subprocess  # noqa: F401 - preserved for monkeypatch compatibility in tests

from .export import (
    _build_definition_batch,
    _build_page_batch,
    export_csv_audit,
    export_json_bundle,
    export_to_google_doc,
    format_script_pretty,
    get_gdocs_status,
    get_oauth_setup_guide,
    render_csv_audit,
    render_markdown_deck,
    render_multitab_html,
    render_paste_snippet,
    resolve_gdocs_bin,
)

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
