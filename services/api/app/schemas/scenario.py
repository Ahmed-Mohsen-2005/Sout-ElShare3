"""Offers and scenarios (blueprint 7.4, 10.3, 14.1; task M3-04).

A scenario is one alternative tested on the same population with common seeds. Only `changed_variables`
differ from the baseline; everything else is held fixed.
"""
from typing import Any, Literal, Optional

from pydantic import Field

from .common import Channel, Id, PriceUnit, ProvenancedValue, Schema

ScenarioType = Literal[
    "price_change", "discount_promotion", "bundle_pack_size", "product_feature", "quality_claim", "packaging",
    "brand_name", "slogan", "advertisement", "delivery_fee", "delivery_speed", "return_policy",
    "distribution_channel", "competitor_entry", "economic_shock", "positioning",
]


class Offer(Schema):
    """What the consumer agents see. Field names match the legacy scenario brief."""
    product: str
    category: str
    price: float = Field(ge=0, description="Price the consumer pays, after discount")
    list_price: Optional[float] = Field(None, ge=0)
    discount_pct: float = Field(0, ge=0, le=90)
    unit: PriceUnit = "per_purchase"
    purchases_per_month: float = Field(1, ge=0)
    channel: Channel = "online"
    reference_price: Optional[float] = Field(None, ge=0, description="What people pay today for the closest alternative")
    message: str = Field("", description="Ad text or proposition; read by LLM agents only")
    notes: str = ""


class Scenario(Schema):
    id: Id
    study_id: Optional[Id] = None
    name: str
    is_baseline: bool = False
    baseline_id: Optional[Id] = Field(None, description="null for the baseline itself")
    scenario_types: list[ScenarioType] = []
    offer: Offer
    changed_variables: dict[str, Any] = Field({}, description="Offer field -> value that differs from the baseline; {} for the baseline")
    assumptions: list[ProvenancedValue] = Field([], description="e.g. intent-to-purchase conversion rate, status 'assumption'")
    hypothetical: bool = Field(False, description="True for Parallel Egypt futures: 'hypothetical, not a forecast'")
    version: int = Field(1, ge=1)
