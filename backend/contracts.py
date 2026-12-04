"""Typed audit correlation and exact money contract; no paid integration."""
from dataclasses import dataclass
from decimal import Decimal
from uuid import uuid4


@dataclass(frozen=True)
class Operation:
    operation_id: str
    dialog_id: str | None = None
    turn_id: str | None = None
    call_id: str | None = None
    attempt: int | None = None

    @classmethod
    def new(cls, **context):
        return cls(operation_id=uuid4().hex, **context)


@dataclass(frozen=True)
class Cost:
    cost_status: str
    cost_rub: Decimal | None
    source: str
    quantity: Decimal | None = None
    unit: str | None = None
    tariff_reference: str | None = None

    def __post_init__(self):
        if self.cost_status not in {"actual", "estimated", "unknown"}:
            raise ValueError("Invalid cost status")
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("Cost source required")
        if (self.cost_status == "unknown") != (self.cost_rub is None):
            raise ValueError("Unknown cost must be null; known cost must have a value")
        for value in (self.cost_rub, self.quantity):
            if value is not None and (not isinstance(value, Decimal) or not value.is_finite() or value < 0):
                raise ValueError("Use finite non-negative Decimal, never float")
        if (self.quantity is None) != (self.unit is None):
            raise ValueError("Quantity and unit must be supplied together")

    def to_json(self):
        return {
            "cost_status": self.cost_status,
            "cost_rub": None if self.cost_rub is None else format(self.cost_rub, "f"),
            "currency": "RUB",
            "source": self.source,
            "quantity": None if self.quantity is None else format(self.quantity, "f"),
            "unit": self.unit,
            "tariff_reference": self.tariff_reference,
        }
