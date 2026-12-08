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


class BreadcrumbItem(BaseModel):
    name: str
    url: str = ""


class NAPInfo(BaseModel):
    name: str = ""
    address: str = ""
    phone: str = ""
    email: str = ""


class PriceItem(BaseModel):
    amount: Optional[float] = None
    currency: str = ""
    raw_text: str = ""
    context: str = ""


class RatingItem(BaseModel):
    rating_value: Optional[float] = None
    best_rating: Optional[float] = 5.0
    review_count: Optional[int] = None
    raw_text: str = ""


class CrawlConfig(BaseModel):
    max_pages: int = Field(default=8, ge=1, le=200)
    max_depth: int = Field(default=3, ge=0, le=10)
    concurrency: int = Field(default=4, ge=1, le=20)
    delay_s: float = Field(default=0.1, ge=0.0, le=30.0)
    timeout_s: float = Field(default=15.0, ge=1.0, le=120.0)
    respect_robots: bool = True
    use_playwright_fallback: bool = False
    user_agent: str = ""


class CrawlError(BaseModel):
    url: str
    stage: str = "fetch"
    error: str


class SiteProfile(BaseModel):
    base_url: str
    site_name: str = ""
    entity_type: str = "LocalBusiness"  # Hotel | Restaurant | Store | OnlineStore | LocalBusiness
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
    currencies_accepted: str = ""
    star_rating: Optional[float] = None
    available_languages: List[str] = Field(default_factory=list)
    smoking_allowed: Optional[bool] = None
    registration_cin: str = ""
    opening_hours: List[str] = Field(default_factory=list)
    slogan: str = ""
    legal_name: str = ""
    awards: List[str] = Field(default_factory=list)
    address: AddressInfo = Field(default_factory=AddressInfo)
    geo: Optional[Dict[str, float]] = None
    has_map: str = ""
    same_as: List[str] = Field(default_factory=list)
    booking_url: str = ""
    dining_reservation_url: str = ""
    search_action_url: str = ""
    parent_org_name: str = ""
    parent_org_url: str = ""
    amenities: List[Dict[str, Any]] = Field(default_factory=list)


class PageData(BaseModel):
    requested_url: str
    canonical_url: str
    redirected_from: Optional[str] = None
    depth: int = 0
    fetch_method: str = "httpx"  # httpx | playwright
    status_code: int = 200
    in_language: str = "en-US"
    page_type: str = "generic"
    tab_title: str = ""
    title: str = ""
    meta_description: str = ""
    h1: str = ""
    headings: Dict[str, List[str]] = Field(default_factory=lambda: {"h1": [], "h2": [], "h3": []})
    breadcrumbs: List[BreadcrumbItem] = Field(default_factory=list)
    og_image: str = ""
    og_image_width: Optional[int] = None
    og_image_height: Optional[int] = None
    og_image_caption: str = ""
    author_name: str = ""
    date_published: str = ""
    date_modified: str = ""
    brand_name: str = ""
    sku: str = ""
    gtin: str = ""
    mpn: str = ""
    category: str = ""
    keywords: List[str] = Field(default_factory=list)
    availability: str = ""
    videos: List[Dict[str, str]] = Field(default_factory=list)
    collection_links: List[Dict[str, str]] = Field(default_factory=list)
    paragraphs: List[str] = Field(default_factory=list)
    list_items: List[str] = Field(default_factory=list)
    visible_text: str = ""
    nap: NAPInfo = Field(default_factory=NAPInfo)
    social_links: List[str] = Field(default_factory=list)
    faqs: List[FAQItem] = Field(default_factory=list)
    images: List[ImageItem] = Field(default_factory=list)
    prices: List[PriceItem] = Field(default_factory=list)
    ratings: List[RatingItem] = Field(default_factory=list)
    hours: List[str] = Field(default_factory=list)
    venues: List[VenueItem] = Field(default_factory=list)
    rooms: List[RoomItem] = Field(default_factory=list)
    offers: List[OfferItem] = Field(default_factory=list)
    attractions: List[AttractionItem] = Field(default_factory=list)
    existing_jsonld: List[Dict[str, Any]] = Field(default_factory=list)


PageExtract = PageData


class ValidationCheck(BaseModel):
    name: str
    passed: bool
    severity: str = "info"  # pass | warn | error
    message: str


class MissingField(BaseModel):
    field: str
    schema_type: str
    severity: str = "recommended"  # required | recommended
    reason: str


class ClassificationResult(BaseModel):
    page_type: str
    canonical_type: str
    tab_title: str
    confidence: float = Field(ge=0.0, le=1.0)
    reasons: List[str] = Field(default_factory=list)
    method: str = "deterministic"  # deterministic | llm | override


class PageSchemaResult(BaseModel):
    tab_title: str
    page_type: str
    canonical_type: str = ""
    confidence: float = 1.0
    classification_reasons: List[str] = Field(default_factory=list)
    canonical_url: str
    redirected_from: Optional[str] = None
    title: str
    meta_description: str
    schema_obj: Dict[str, Any]
    script_html: str
    score: int
    checks: List[ValidationCheck]
    needs_input: List[MissingField] = Field(default_factory=list)
    fixes: List[str] = Field(default_factory=list)
    enriched_fields: Dict[str, Any] = Field(default_factory=dict)
    existing_types: List[str] = Field(default_factory=list)
    generated_types: List[str] = Field(default_factory=list)
    existing_jsonld: List[Dict[str, Any]] = Field(default_factory=list)
    rich_results_audit: Dict[str, Any] = Field(default_factory=dict)
    recommended_snippets: List[Dict[str, Any]] = Field(default_factory=list)
    graph_nodes: List[Dict[str, Any]] = Field(default_factory=list)
    graph_edges: List[Dict[str, str]] = Field(default_factory=list)


class SiteAnalysisResult(BaseModel):
    profile: SiteProfile
    pages: List[PageSchemaResult]
    average_score: int
    total_nodes: int
    total_existing_types: int
    total_generated_types: int


class CrawlReport(BaseModel):
    profile: SiteProfile
    pages: List[PageData]
    errors: List[CrawlError] = Field(default_factory=list)
    skipped_robots: List[str] = Field(default_factory=list)
    discovered_urls: List[str] = Field(default_factory=list)
