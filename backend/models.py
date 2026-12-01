"""Pydantic request and response schemas for MarketIQ and legacy Rankenberry endpoints."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Union
from pydantic import BaseModel, Field


# ----------------------------------------------------------------------
# Legacy Rankenberry Models
# ----------------------------------------------------------------------
class ProjectBase(BaseModel):
    name: str
    domain: str
    branded_terms: Optional[str] = None
    conversion_rate: Optional[float] = None
    conversion_value: Optional[float] = None


class Project(ProjectBase):
    id: int
    user_id: Optional[int] = None


class KeywordBase(BaseModel):
    keyword: str


class Keyword(KeywordBase):
    id: int
    project_id: int


class Tag(BaseModel):
    id: int
    name: str


class TagCreate(BaseModel):
    name: str


class SerpDataRequest(BaseModel):
    tag_id: Optional[int] = None


class DateRangeRequest(BaseModel):
    start: str
    end: str


class LineChartData(BaseModel):
    name: str
    dates: List[str]
    shares: List[float]


class DonutChartData(BaseModel):
    name: str
    share: float


class ShareOfVoiceResponse(BaseModel):
    lineChartData: List[LineChartData]
    donutChartData: List[DonutChartData]


class ShareOfVoiceRequest(BaseModel):
    date_range: DateRangeRequest
    tag_id: Optional[Union[int, str]] = None


class GSCDomain(BaseModel):
    domain: str
    project_id: int


class GSCDomainUpdate(BaseModel):
    user_id: int
    project_id: Optional[int] = None


class ScheduledPull(BaseModel):
    id: int
    project_id: int
    project_name: str
    tag_id: Optional[int] = None
    tag_name: Optional[str] = None
    frequency: str
    last_run: Optional[str] = None
    next_pull: str


class SchedulePullRequest(BaseModel):
    project_id: int
    tag_id: Optional[int] = None
    frequency: str


class KeywordHistoryEntry(BaseModel):
    date: str
    rank: int
    search_volume: Optional[int] = None


# ----------------------------------------------------------------------
# MarketIQ Models
# ----------------------------------------------------------------------
class DiscoveryRequest(BaseModel):
    industry: str = Field(..., min_length=1, description="Industry slug or custom industry name")
    location: str = Field(..., min_length=1, description="City/location name, e.g. 'Jaipur, India' or 'Jaipur'")
    search_terms: Optional[str] = Field(default=None, description="Optional comma or space separated focus terms")
    max_queries: int = Field(default=3, ge=1, le=5)
    seed_demo_history: bool = Field(default=True, description="Seed historical series when running in DEMO MODE")


class ManualBusinessCreate(BaseModel):
    name: str = Field(..., min_length=1)
    industry: str = Field(..., min_length=1)
    location: str = Field(..., min_length=1)
    website_url: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    address: Optional[str] = None
    phone: Optional[str] = None
    services: List[str] = Field(default_factory=list)
    products: List[str] = Field(default_factory=list)
    initial_price_amount: Optional[float] = Field(default=None, gt=0)
    initial_price_item: Optional[str] = None
    initial_price_currency: str = Field(default="INR")
    initial_rating: Optional[float] = Field(default=None, ge=0, le=5)
    initial_review_count: Optional[int] = Field(default=None, ge=0)


class PriceObservationCreate(BaseModel):
    item_name: str = Field(..., min_length=1)
    item_type: str = Field(default="service")
    price_amount: float = Field(..., gt=0)
    currency: str = Field(default="INR")
    price_unit: Optional[str] = None
    source_name: str = Field(default="Manual Verification")
    source_url: Optional[str] = None
    is_reliable: bool = Field(default=True)
    observed_at: Optional[str] = None


class ReviewObservationCreate(BaseModel):
    rating: float = Field(..., ge=0, le=5)
    review_count: Optional[int] = Field(default=None, ge=0)
    scale_max: float = Field(default=5.0, gt=0)
    sentiment_summary: Optional[str] = None
    source_name: str = Field(default="Manual Verification")
    source_url: Optional[str] = None
    observed_at: Optional[str] = None


class CollectSnapshotRequest(BaseModel):
    keyword: Optional[str] = None


class AIAnalysisRequest(BaseModel):
    focus_question: Optional[str] = None
    force_refresh: bool = Field(default=False)


class ResearchDiscoveryRequest(BaseModel):
    query: Optional[str] = None
    max_papers: int = Field(default=5, ge=1, le=10)
    provider: Optional[str] = None


class ScheduledMarketIQJobCreate(BaseModel):
    industry: str = Field(..., min_length=1)
    location: str = Field(..., min_length=1)
    search_terms: Optional[str] = None
    frequency: str = Field(default="five_hours", pattern="^(five_hours|daily|weekly|monthly)$")
