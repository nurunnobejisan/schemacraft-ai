"""Provider-agnostic AI enrichment for SchemaCraft AI (cacheable, env-var configured, fact-grounded)."""

from __future__ import annotations

import hashlib
import json
import os
import re
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
from pydantic import BaseModel, Field

from .models import FAQItem, PageData
from .vocab import get_hotel_system_prompt, get_schema_master_system_prompt


class EnrichmentResult(BaseModel):
    description: str = ""
    faqs: List[FAQItem] = Field(default_factory=list)
    about: List[str] = Field(default_factory=list)
    mentions: List[str] = Field(default_factory=list)
    cached: bool = False
    provider: str = "heuristic"


class EnrichmentCache:
    """File + in-memory cache keyed by SHA-256 of canonical URL, visible text, and model."""

    def __init__(self, cache_dir: Optional[Path] = None) -> None:
        self.cache_dir = cache_dir
        self._mem: Dict[str, EnrichmentResult] = {}

    @staticmethod
    def make_key(page: PageData, model: str) -> str:
        h = hashlib.sha256()
        h.update(page.canonical_url.encode("utf-8"))
        h.update(b"|")
        h.update(page.visible_text[:4000].encode("utf-8"))
        h.update(b"|")
        h.update(model.encode("utf-8"))
        return h.hexdigest()

    def get(self, key: str) -> Optional[EnrichmentResult]:
        if key in self._mem:
            res = self._mem[key].model_copy()
            res.cached = True
            return res
        if self.cache_dir is not None:
            path = self.cache_dir / f"{key}.json"
            if path.exists():
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    res = EnrichmentResult(**data)
                    res.cached = True
                    self._mem[key] = res
                    return res
                except Exception:
                    return None
        return None

    def set(self, key: str, result: EnrichmentResult) -> None:
        self._mem[key] = result
        if self.cache_dir is not None:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            path = self.cache_dir / f"{key}.json"
            path.write_text(result.model_dump_json(indent=2), encoding="utf-8")


class BaseEnrichmentProvider(ABC):
    """Abstract provider interface for schema content enrichment."""

    name: str = "base"
    model: str = "none"

    @abstractmethod
    def enrich(self, page: PageData) -> EnrichmentResult:
        """Return description, FAQs, about, and mentions grounded solely in page content."""


class HeuristicEnrichmentProvider(BaseEnrichmentProvider):
    """Deterministic zero-API-key enrichment grounded strictly in extracted page text."""

    name = "heuristic"
    model = "local-extractive-v1"

    def enrich(self, page: PageData) -> EnrichmentResult:
        desc = page.meta_description or (page.paragraphs[0][:280] if page.paragraphs else "")
        about_terms: List[str] = []
        for h in [*page.headings.get("h1", []), *page.headings.get("h2", [])]:
            clean = h.strip()
            if clean and len(clean) <= 60 and clean not in about_terms:
                about_terms.append(clean)

        mentions: List[str] = []
        for m in re.findall(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\b", page.visible_text[:2500]):
            if m not in mentions and m not in about_terms:
                mentions.append(m)
            if len(mentions) >= 8:
                break

        return EnrichmentResult(
            description=desc,
            faqs=list(page.faqs[:5]),
            about=about_terms[:6],
            mentions=mentions[:8],
            cached=False,
            provider=self.name,
        )


class OpenAICompatibleProvider(BaseEnrichmentProvider):
    """Provider-agnostic OpenAI-compatible Chat Completions client configured via env vars."""

    name = "openai-compatible"

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout_s: float = 20.0,
        client: Optional[httpx.Client] = None,
    ) -> None:
        self.api_key = api_key if api_key is not None else (
            os.getenv("SCHEMACRAFT_API_KEY") or os.getenv("OPENAI_API_KEY") or ""
        )
        self.base_url = (base_url or os.getenv("SCHEMACRAFT_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        self.model = model or os.getenv("SCHEMACRAFT_MODEL") or "gpt-4o-mini"
        self.timeout_s = timeout_s
        self._client = client

    def enrich(self, page: PageData) -> EnrichmentResult:
        if not self.api_key:
            return HeuristicEnrichmentProvider().enrich(page)

        prompt = (
            "Extract strictly factual Schema.org enrichment JSON from the page text below. "
            "Never fabricate prices, ratings, reviews, dates, or addresses. "
            "Return JSON with keys: description (str), about (list[str]), mentions (list[str]), "
            "faqs (list[{question, answer}]).\n\n"
            f"URL: {page.canonical_url}\nTitle: {page.title}\nH1: {page.h1}\n"
            f"Text:\n{page.visible_text[:3000]}"
        )
        payload = {
            "model": self.model,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You output strict JSON grounded only in provided page text. "
                        + get_schema_master_system_prompt()
                        + " "
                        + get_hotel_system_prompt()
                    ),
                },
                {"role": "user", "content": prompt},
            ],
        }
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        owns_client = self._client is None
        client = self._client or httpx.Client(timeout=self.timeout_s)
        try:
            resp = client.post(f"{self.base_url}/chat/completions", json=payload, headers=headers)
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            parsed: Dict[str, Any] = json.loads(content)
            faqs = [
                FAQItem(question=str(f["question"]), answer=str(f["answer"]))
                for f in parsed.get("faqs", [])
                if isinstance(f, dict) and f.get("question") and f.get("answer")
            ]
            return EnrichmentResult(
                description=str(parsed.get("description") or page.meta_description or ""),
                faqs=faqs[:8],
                about=[str(x) for x in parsed.get("about", []) if x][:8],
                mentions=[str(x) for x in parsed.get("mentions", []) if x][:10],
                cached=False,
                provider=f"{self.name}:{self.model}",
            )
        finally:
            if owns_client:
                client.close()


def get_default_provider() -> BaseEnrichmentProvider:
    """Select OpenAICompatibleProvider when an API key env var is set, else local heuristic."""
    if os.getenv("SCHEMACRAFT_API_KEY") or os.getenv("OPENAI_API_KEY"):
        return OpenAICompatibleProvider()
    return HeuristicEnrichmentProvider()


def enrich_page_content(
    page: PageData,
    *,
    provider: Optional[BaseEnrichmentProvider] = None,
    cache: Optional[EnrichmentCache] = None,
) -> EnrichmentResult:
    """Run cached, provider-agnostic enrichment for a crawled PageData."""
    prov = provider or get_default_provider()
    active_cache = cache or EnrichmentCache()
    key = active_cache.make_key(page, prov.model)
    cached = active_cache.get(key)
    if cached is not None:
        return cached
    result = prov.enrich(page)
    active_cache.set(key, result)
    return result


def apply_enrichment(page: PageData, result: EnrichmentResult) -> PageData:
    """Merge enrichment result into PageData without overwriting existing crawled facts."""
    updated = page.model_copy(deep=True)
    if not updated.meta_description and result.description:
        updated.meta_description = result.description
    if not updated.faqs and result.faqs:
        updated.faqs = result.faqs
    return updated
