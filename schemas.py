from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, StrictBool


class Category(StrEnum):
    WET = "wet"
    DRY = "dry"
    SANITARY = "sanitary"
    SPECIAL_CARE = "special_care"
    E_WASTE = "e_waste"
    BATTERY_WASTE = "battery_waste"
    OTHER = "other"
    UNKNOWN = "unknown"


class Route(StrEnum):
    REUSE = "reuse"
    REPAIR = "repair"
    DONATE = "donate"
    SELL = "sell"
    RECYCLE = "recycle"
    COMPOST = "compost"
    SPECIALIZED = "specialized_collection"
    RESIDUAL = "residual_disposal"
    CONFIRM = "needs_confirmation"


class Hazard(StrEnum):
    BATTERY_DAMAGE = "damaged_swollen_or_leaking_battery"
    ELECTRICAL_DAMAGE = "exposed_wiring_or_burn_marks"
    CHEMICAL = "unknown_chemical"
    SHARPS = "sharp_or_broken_edges"
    CONTAMINATION = "potentially_hazardous_contamination"
    OTHER = "other_hazard"


class Answer(StrEnum):
    WORKING = "working_no_known_damage"
    NOT_WORKING = "not_working"
    ELECTRICAL_DAMAGE = "exposed_wiring_or_burn_marks"
    BATTERY_DAMAGE = "battery_damage"
    BATTERY_INTACT = "battery_appears_intact"
    CLEAN_DRY = "clean_and_dry"
    SOILED = "soiled_or_mixed"
    INTACT = "intact_and_usable"
    BROKEN = "broken_or_unusable"
    UNSURE = "unsure"


class DemoCase(StrEnum):
    CHARGER = "charger"
    BATTERY = "battery"


class ClarificationOption(BaseModel):
    id: Answer
    label: str


class AIAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    is_waste_item: bool
    item_name: str = Field(max_length=120)
    category: Category
    materials: list[str] = Field(max_length=8)
    visual_observations: list[str] = Field(max_length=8)
    visible_condition: str = Field(max_length=240)
    confidence: float = Field(ge=0, le=1)
    hazards: list[Hazard] = Field(max_length=len(Hazard))
    needs_clarification: bool
    clarification_question: str = Field(max_length=180)
    clarification_options: list[Answer] = Field(max_length=6)
    suggested_route: Route
    route_reason: str = Field(max_length=400)
    alternatives: list[Route] = Field(max_length=5)
    recommended_steps: list[str] = Field(max_length=6)
    prohibited_actions: list[str] = Field(max_length=6)
    uncertainty_note: str = Field(max_length=400)


class Decision(BaseModel):
    route: Route
    reason: str
    alternatives: list[Route]
    steps: list[str]
    prohibited_actions: list[str]
    warnings: list[str]
    hazards: list[Hazard]
    uncertainty: str
    disposal_note: str
    clarification_question: str | None = None
    clarification_options: list[ClarificationOption] = Field(default_factory=list)
    clarification_answer: Answer | None = None
    override_reason: str | None = None
    can_complete: bool


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ScanRequest(RequestModel):
    scan_id: str = Field(pattern=r"^[0-9a-f]{32}$")


class RefineRequest(ScanRequest):
    option_id: Answer


class DemoRequest(RequestModel):
    option_id: Answer
    case: DemoCase = DemoCase.CHARGER


class ActionRequest(ScanRequest):
    route: Route | None = None
    value_inr: Decimal | None = Field(default=None, ge=0, le=10_000_000, decimal_places=2, allow_inf_nan=False)
    weight_kg: Decimal | None = Field(default=None, ge=0, le=10_000, decimal_places=3, allow_inf_nan=False)


class ResetRequest(RequestModel):
    confirmed: StrictBool
