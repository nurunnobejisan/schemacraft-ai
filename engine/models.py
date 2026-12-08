"""Pydantic data models for crawled site metadata, page extracts, and schema results."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ImageItem(BaseModel):
    url: str
    name: str = ""
    caption: str = ""
    width: Optional[int] = None
    height: Optional[int] = None


class FAQItem(BaseModel):
    question: str
    answer: str


class VenueItem(BaseModel):
    name: str
    description: str = ""
    image: str = ""
    url: str = ""
    same_as: str = ""
    capacity: Optional[int] = None
    floor_size_sqft: Optional[int] = None


class RoomItem(BaseModel):
    name: str
    description: str = ""
    url: str = ""
    image: str = ""
    bed: str = ""
    floor_size_sqft: Optional[int] = None
    occupancy: Optional[int] = None
    amenities: List[str] = Field(default_factory=list)
    is_suite: bool = False


class OfferItem(BaseModel):
    name: str
    description: str = ""
    url: str = ""
    category: str = ""
    image: str = ""


class AttractionItem(BaseModel):
    name: str
    description: str = ""
    address: Optional[Dict[str, Any]] = None
    geo: Optional[Dict[str, Any]] = None
    url: str = ""
    is_free: Optional[bool] = None
    tourist_types: List[str] = Field(default_factory=list)


class AddressInfo(BaseModel):
    street: str = ""
    city: str = ""
    region: str = ""
    postal_code: str = ""
    country: str = "US"


class SiteProfile(BaseModel):
    base_url: str
    site_name: str = ""
    entity_type: str = "Hotel"  # Hotel | Restaurant | LocalBusiness
    description: str = ""
    logo: str = ""
    hero_images: List[str] = Field(default_factory=list)
    telephone: str = ""
    email: str = ""
    sales_email: str = ""
    price_range: str = "$$$"
    checkin_time: str = ""
    checkout_time: str = ""
    number_of_rooms: Optional[int] = None
    pets_allowed: str = ""
    payment_accepted: str = ""
    awards: List[str] = Field(default_factory=list)
    address: AddressInfo = Field(default_factory=AddressInfo)
    geo: Optional[Dict[str, float]] = None
    has_map: str = ""
    same_as: List[str] = Field(default_factory=list)
    booking_url: str = ""
    dining_reservation_url: str = ""
    parent_org_name: str = ""
    parent_org_url: str = ""
    amenities: List[Dict[str, Any]] = Field(default_factory=list)


class PageExtract(BaseModel):
    requested_url: str
    canonical_url: str
    redirected_from: Optional[str] = None
    page_type: str = "generic"
    tab_title: str = ""
    title: str = ""
    meta_description: str = ""
    h1: str = ""
    og_image: str = ""
    og_image_width: Optional[int] = None
    og_image_height: Optional[int] = None
    og_image_caption: str = ""
    paragraphs: List[str] = Field(default_factory=list)
    list_items: List[str] = Field(default_factory=list)
    faqs: List[FAQItem] = Field(default_factory=list)
    images: List[ImageItem] = Field(default_factory=list)
    venues: List[VenueItem] = Field(default_factory=list)
    rooms: List[RoomItem] = Field(default_factory=list)
    offers: List[OfferItem] = Field(default_factory=list)
    attractions: List[AttractionItem] = Field(default_factory=list)
    existing_jsonld: List[Dict[str, Any]] = Field(default_factory=list)


class ValidationCheck(BaseModel):
    name: str
    passed: bool
    severity: str = "info"  # pass | warn | error
    message: str


class PageSchemaResult(BaseModel):
    tab_title: str
    page_type: str
    canonical_url: str
    redirected_from: Optional[str] = None
    title: str
    meta_description: str
    schema_obj: Dict[str, Any]
    script_html: str
    score: int
    checks: List[ValidationCheck]
    existing_types: List[str] = Field(default_factory=list)
    generated_types: List[str] = Field(default_factory=list)
    existing_jsonld: List[Dict[str, Any]] = Field(default_factory=list)
    graph_nodes: List[Dict[str, Any]] = Field(default_factory=list)
    graph_edges: List[Dict[str, str]] = Field(default_factory=list)


class SiteAnalysisResult(BaseModel):
    profile: SiteProfile
    pages: List[PageSchemaResult]
    average_score: int
    total_nodes: int
    total_existing_types: int
    total_generated_types: int
