"""
models.py — Pydantic schema for a taxi trip record.

Pydantic is a library that validates data automatically.
If a row has a negative fare or a missing required field, Pydantic raises
a ValidationError and we log the bad row instead of crashing the pipeline.

Think of this as a "contract" that says what a valid trip must look like.
"""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, field_validator, model_validator


class TripRecord(BaseModel):
    """
    Represents one validated taxi trip.
    All fields are type-checked automatically when you create an instance.
    """

    pickup_datetime: datetime
    dropoff_datetime: datetime
    passenger_count: Optional[int] = None
    trip_distance: float
    fare_amount: float
    tip_amount: float
    total_amount: float
    payment_type: Optional[int] = None
    PULocationID: int
    DOLocationID: int

    # --- Field-level validators ---

    @field_validator("fare_amount")
    @classmethod
    def fare_must_be_non_negative(cls, v: float) -> float:
        if v < 0:
            raise ValueError(f"fare_amount must be >= 0, got {v}")
        return v

    @field_validator("total_amount")
    @classmethod
    def total_must_be_non_negative(cls, v: float) -> float:
        if v < 0:
            raise ValueError(f"total_amount must be >= 0, got {v}")
        return v

    @field_validator("trip_distance")
    @classmethod
    def distance_must_be_positive(cls, v: float) -> float:
        if v <= 0:
            raise ValueError(f"trip_distance must be > 0, got {v}")
        return v

    # --- Cross-field validator ---

    @model_validator(mode="after")
    def dropoff_must_be_after_pickup(self) -> "TripRecord":
        """A trip cannot end before it starts."""
        if self.dropoff_datetime <= self.pickup_datetime:
            raise ValueError(
                f"dropoff ({self.dropoff_datetime}) must be after pickup ({self.pickup_datetime})"
            )
        return self
