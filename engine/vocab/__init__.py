"""Schema.org V30.1 & Google Search Central Rich Results vocabulary & training specs."""

from .hotel_v30_1 import (
    HOTEL_ALLOWED_PROPERTIES,
    HOTEL_HIERARCHY,
    HOTEL_PROPERTY_SPEC,
    HOTEL_TRAINING_EXAMPLES,
    SCHEMA_ORG_RELEASE_DATE,
    SCHEMA_ORG_VERSION,
    export_training_jsonl,
    get_hotel_system_prompt,
)
from .rich_results_spec import (
    GOOGLE_RICH_RESULTS_SPEC,
    GOOGLE_RRT_URL,
    GOOGLE_SEARCH_GALLERY_URL,
    RICH_RESULTS_TRAINING_EXAMPLES,
    SCHEMA_ORG_URL,
    audit_rich_results_eligibility,
    export_full_training_jsonl,
    get_schema_master_system_prompt,
)

__all__ = [
    "GOOGLE_RICH_RESULTS_SPEC",
    "GOOGLE_RRT_URL",
    "GOOGLE_SEARCH_GALLERY_URL",
    "HOTEL_ALLOWED_PROPERTIES",
    "HOTEL_HIERARCHY",
    "HOTEL_PROPERTY_SPEC",
    "HOTEL_TRAINING_EXAMPLES",
    "RICH_RESULTS_TRAINING_EXAMPLES",
    "SCHEMA_ORG_RELEASE_DATE",
    "SCHEMA_ORG_URL",
    "SCHEMA_ORG_VERSION",
    "audit_rich_results_eligibility",
    "export_full_training_jsonl",
    "export_training_jsonl",
    "get_hotel_system_prompt",
    "get_schema_master_system_prompt",
]
