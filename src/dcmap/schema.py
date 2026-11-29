"""Data model for what we extract from a single document.

Every claim must carry a verbatim quote from the source. The quote is checked
against the document text afterwards (see `grounding.py`); claims whose quote
cannot be found are kept but marked ungrounded and excluded from the rollup.
"""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class EnergySource(str, Enum):
    GAS = "gas"
    BATTERY = "battery"
    NUCLEAR = "nuclear"
    SMR = "smr"  # small modular reactors, kept apart from conventional nuclear
    SOLAR = "solar"
    WIND = "wind"
    HYDRO = "hydro"
    GEOTHERMAL = "geothermal"
    COAL = "coal"
    DIESEL = "diesel"
    FUEL_CELL = "fuel_cell"
    GRID = "grid"
    OTHER = "other"


class Status(str, Enum):
    OPERATING = "operating"
    UNDER_CONSTRUCTION = "under_construction"
    PLANNED = "planned"
    PROPOSED = "proposed"
    CANCELLED = "cancelled"
    UNKNOWN = "unknown"


class OppositionType(str, Enum):
    PROTEST = "protest"
    LAWSUIT = "lawsuit"
    PERMIT_CHALLENGE = "permit_challenge"
    ZONING_DISPUTE = "zoning_dispute"
    PUBLIC_HEARING_OBJECTION = "public_hearing_objection"
    PETITION = "petition"
    MORATORIUM = "moratorium"
    OTHER = "other"


class EnergyClaim(BaseModel):
    source: EnergySource
    facility: str = Field(default="", description="Facility/project the quote is about, as named in the text")
    serves_site: Optional[bool] = Field(
        default=None, description="True if `facility` is a power plant or other infrastructure built for or supplying the site")
    status: Status = Status.UNKNOWN
    capacity_mw: Optional[float] = Field(default=None, ge=0)
    on_site: Optional[bool] = Field(
        default=None, description="True if generation is co-located / behind-the-meter"
    )
    quote: str = Field(min_length=10, description="Verbatim sentence from the document")
    confidence: float = Field(ge=0, le=1)

    @field_validator("capacity_mw", mode="before")
    @classmethod
    def _parse_capacity(cls, v):
        # models sometimes return "1.5 GW" or "300MW"
        if isinstance(v, str):
            s = v.strip().lower().replace(",", "")
            mult = 1000.0 if "gw" in s else 1.0
            num = "".join(ch for ch in s if ch.isdigit() or ch == ".")
            return float(num) * mult if num else None
        return v


class OppositionClaim(BaseModel):
    type: OppositionType
    facility: str = ""
    serves_site: Optional[bool] = None
    actors: list[str] = Field(default_factory=list)
    concerns: list[str] = Field(default_factory=list)
    quote: str = Field(min_length=10)
    confidence: float = Field(ge=0, le=1)


class DocumentExtraction(BaseModel):
    is_about_site: bool = Field(
        description="False if the document does not actually discuss this data center"
    )
    energy: list[EnergyClaim] = Field(default_factory=list)
    opposition: list[OppositionClaim] = Field(default_factory=list)


class GroundedClaim(BaseModel):
    """A claim after verification, flattened for tables."""

    site_id: str
    url: str
    kind: str  # "energy" | "opposition"
    label: str  # energy source or opposition type
    status: Optional[str] = None
    capacity_mw: Optional[float] = None
    quote: str
    model_confidence: float
    grounding_score: float
    grounded: bool
    facility: Optional[str] = None
    site_match: bool = True  # False if the claim names a different facility than the target site
    published: Optional[str] = None
    domain: Optional[str] = None
