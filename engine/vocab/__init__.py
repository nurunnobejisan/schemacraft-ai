"""Schema.org V30.1 vocabulary & training specifications."""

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

__all__ = [
    "HOTEL_ALLOWED_PROPERTIES",
    "HOTEL_HIERARCHY",
    "HOTEL_PROPERTY_SPEC",
    "HOTEL_TRAINING_EXAMPLES",
    "SCHEMA_ORG_RELEASE_DATE",
    "SCHEMA_ORG_VERSION",
    "export_training_jsonl",
    "get_hotel_system_prompt",
]
