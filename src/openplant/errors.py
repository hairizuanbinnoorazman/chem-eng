"""Structured errors returned by the simulation engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class SimulationError(Exception):
    code: str
    message: str
    context: dict[str, Any] = field(default_factory=dict)

    def __str__(self) -> str:
        return f"{self.code}: {self.message}"


class ValidationError(SimulationError):
    """The project model is invalid."""


class DegreesOfFreedomError(SimulationError):
    """The project is under- or over-specified."""


class ConvergenceError(SimulationError):
    """The selected numerical method did not converge."""

