"""Core state models for the week-one travel dialogue prototype."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TourismEmotionLabel = Literal[
    "excited",
    "energetic",
    "hopeful",
    "tired",
    "unwell",
    "anxious",
    "apprehensive",
    "relaxed",
    "curious",
    "bored",
    "disappointed",
    "overwhelmed",
    "indecisive",
    "impatient",
    "grateful",
    "content",
    "nostalgic",
    "sentimental",
]


class UpdateOperation(StrEnum):
    """State update operation inferred from a user turn."""

    SET = "set"
    ADD = "add"
    REMOVE = "remove"
    CLEAR = "clear"
    CONFIRM = "confirm"
    REJECT = "reject"


class EmotionState(BaseModel):
    """Current user emotion and its travel-related implications."""

    model_config = ConfigDict(extra="forbid")

    label: TourismEmotionLabel = Field(..., description="Primary emotion label.")
    confidence: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Confidence score for the emotion label.",
    )
    intensity: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="How strongly the emotion is expressed.",
    )
    evidence: str | None = Field(
        default=None,
        description="Original phrase or short reason supporting the emotion.",
    )
    inferred_needs: list[str] = Field(
        default_factory=list,
        description="Travel needs inferred from the emotion, such as low walking.",
    )

    @field_validator("label", mode="before")
    @classmethod
    def normalize_label(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("inferred_needs")
    @classmethod
    def normalize_inferred_needs(cls, values: list[str]) -> list[str]:
        return _normalized_unique(values)


class PreferenceObservation(BaseModel):
    """One entity-level preference or feedback signal from a dialogue turn."""

    model_config = ConfigDict(extra="forbid")

    target: str = Field(..., min_length=1, description="POI, category, or travel trait.")
    operation: UpdateOperation = Field(
        default=UpdateOperation.ADD,
        description="How this observation should update state.",
    )
    sentiment: str = Field(
        default="positive",
        pattern="^(positive|negative|neutral|unknown)$",
        description="User attitude toward the target.",
    )
    strength: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Preference strength used by later state update rules.",
    )
    source_text: str | None = Field(
        default=None,
        description="Evidence text from the user utterance.",
    )
    emotion: EmotionState | None = Field(
        default=None,
        description="Emotion attached to this target when available.",
    )

    @field_validator("target")
    @classmethod
    def normalize_target(cls, value: str) -> str:
        return value.strip()


class ItineraryAdjustment(BaseModel):
    """One requested edit to the currently displayed itinerary draft."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["replace", "remove", "add"] = Field(
        ...,
        description="Requested itinerary edit action.",
    )
    target_poi: str | None = Field(
        default=None,
        description="Current itinerary POI to replace or remove.",
    )
    replacement_poi: str | None = Field(
        default=None,
        description="Explicit POI requested as the replacement.",
    )
    replacement_requirements: list[str] = Field(
        default_factory=list,
        description="Traits required for an unspecified replacement POI.",
    )
    count: int = Field(default=1, ge=1, le=3)
    source_text: str | None = None

    @field_validator("target_poi", "replacement_poi")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @field_validator("replacement_requirements")
    @classmethod
    def normalize_requirements(cls, values: list[str]) -> list[str]:
        return _normalized_unique(values)


class TurnExtraction(BaseModel):
    """Structured result extracted from one user turn before state merging."""

    model_config = ConfigDict(extra="forbid")

    utterance: str = Field(..., min_length=1, description="Raw current user utterance.")
    city: str | None = Field(default=None, description="Destination city.")
    travel_date: str | None = Field(default=None, description="Natural or ISO date text.")
    duration_days: int | None = Field(
        default=None,
        ge=1,
        le=1,
        description="Prototype only supports one-day trips.",
    )
    budget_yuan: int | None = Field(default=None, ge=0, description="Total budget in CNY.")
    companions: list[str] = Field(default_factory=list, description="Travel companions.")
    interests: list[str] = Field(default_factory=list, description="Positive interests.")
    dislikes: list[str] = Field(default_factory=list, description="Negative preferences.")
    hard_constraints: list[str] = Field(
        default_factory=list,
        description="Non-negotiable constraints from the turn.",
    )
    explicit_needs: list[str] = Field(
        default_factory=list,
        description="Experience needs explicitly stated in the current turn.",
    )
    preference_observations: list[PreferenceObservation] = Field(
        default_factory=list,
        description="Entity-level preference observations from the turn.",
    )
    emotions: list[EmotionState] = Field(
        default_factory=list,
        description="Emotion signals detected in the turn.",
    )
    itinerary_adjustments: list[ItineraryAdjustment] = Field(
        default_factory=list,
        description="Requested edits to the currently displayed itinerary.",
    )
    update_operation: UpdateOperation = Field(
        default=UpdateOperation.ADD,
        description="Default operation for this turn.",
    )
    confidence: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Overall extraction confidence.",
    )

    @field_validator("city")
    @classmethod
    def validate_city_scope(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if normalized != "大连":
            raise ValueError("the first prototype only supports 大连")
        return normalized

    @field_validator(
        "companions",
        "interests",
        "dislikes",
        "hard_constraints",
        "explicit_needs",
    )
    @classmethod
    def normalize_text_lists(cls, values: list[str]) -> list[str]:
        return _normalized_unique(values)


class TravelState(BaseModel):
    """Persistent multi-turn user state for a Dalian one-day trip."""

    model_config = ConfigDict(extra="forbid")

    city: str = Field(default="大连", description="Prototype destination city.")
    travel_date: str | None = Field(default=None, description="Planned travel date.")
    duration_days: int = Field(default=1, ge=1, le=1, description="One-day trip only.")
    budget_yuan: int | None = Field(default=None, ge=0, description="Total budget in CNY.")
    companions: list[str] = Field(default_factory=list, description="Travel companions.")
    interests: list[str] = Field(default_factory=list, description="Positive interests.")
    dislikes: list[str] = Field(default_factory=list, description="Negative preferences.")
    hard_constraints: list[str] = Field(
        default_factory=list,
        description="Hard constraints to preserve for filtering and validation.",
    )
    soft_preferences: list[PreferenceObservation] = Field(
        default_factory=list,
        description="Accumulated entity-level soft preferences and feedback.",
    )
    emotion: EmotionState | None = Field(
        default=None,
        description="Current primary emotional state.",
    )
    implicit_needs: list[str] = Field(
        default_factory=list,
        description="Compatibility view combining explicit and current emotion needs.",
    )
    explicit_needs: list[str] = Field(
        default_factory=list,
        description="Needs explicitly stated by the user and safe to preserve.",
    )
    emotion_inferred_needs: list[str] = Field(
        default_factory=list,
        description="Needs inferred only from the current emotion.",
    )
    missing_slots: list[str] = Field(
        default_factory=list,
        description="Information still needed before recommendation.",
    )
    conflicts: list[str] = Field(
        default_factory=list,
        description="Detected contradictions or unclear requirements.",
    )
    turn_count: int = Field(default=0, ge=0, description="Number of processed user turns.")

    @field_validator("city")
    @classmethod
    def validate_city_scope(cls, value: str) -> str:
        normalized = value.strip()
        if normalized != "大连":
            raise ValueError("the first prototype only supports 大连")
        return normalized

    @field_validator(
        "companions",
        "interests",
        "dislikes",
        "hard_constraints",
        "implicit_needs",
        "explicit_needs",
        "emotion_inferred_needs",
        "missing_slots",
        "conflicts",
    )
    @classmethod
    def normalize_text_lists(cls, values: list[str]) -> list[str]:
        return _normalized_unique(values)

    @model_validator(mode="after")
    def separate_need_sources(self) -> TravelState:
        current_emotion_needs = (
            self.emotion.inferred_needs if self.emotion is not None else []
        )
        if "explicit_needs" not in self.model_fields_set:
            known_emotion_needs = {
                *self.emotion_inferred_needs,
                *current_emotion_needs,
            }
            self.explicit_needs = _normalized_unique(
                [
                    need
                    for need in self.implicit_needs
                    if need not in known_emotion_needs
                ]
            )
        self.emotion_inferred_needs = _normalized_unique(current_emotion_needs)
        self.implicit_needs = _normalized_unique(
            [*self.explicit_needs, *self.emotion_inferred_needs]
        )
        return self


def _normalized_unique(values: list[str]) -> list[str]:
    """Strip blank entries and preserve first-seen order."""

    result: list[str] = []
    seen: set[str] = set()
    for raw_value in values:
        value = raw_value.strip()
        if not value or value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result
