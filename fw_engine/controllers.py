from __future__ import annotations

from abc import ABC, abstractmethod
from collections import deque

from .models import NormalizedInput, VelocityCommand


class Controller(ABC):
    component_id: str
    dependencies: tuple[str, ...]

    def __init__(self, safe_distance: float) -> None:
        self.safe_distance = safe_distance

    @abstractmethod
    def decide(self, value: NormalizedInput) -> tuple[VelocityCommand, str]:
        raise NotImplementedError


class DirectThresholdController(Controller):
    component_id = "threshold_logic_A"
    dependencies = ("front_distance_adapter_v1",)

    def decide(self, value: NormalizedInput) -> tuple[VelocityCommand, str]:
        # Deliberately vulnerable: invalid data and equality both fall through to MOVE.
        stop = value.front_obstacle_distance is not None and value.front_obstacle_distance < self.safe_distance
        return (VelocityCommand(0.0), "STOP") if stop else (VelocityCommand(0.3), "MOVE")


class FilteredThresholdController(Controller):
    component_id = "moving_average_logic_B"
    dependencies = ("front_distance_adapter_v1", "moving_average_filter_v1")

    def __init__(self, safe_distance: float) -> None:
        super().__init__(safe_distance)
        self.history: deque[float] = deque(maxlen=3)

    def decide(self, value: NormalizedInput) -> tuple[VelocityCommand, str]:
        if value.front_obstacle_distance is None:
            return VelocityCommand(0.0), "STOP_INVALID"
        self.history.append(value.front_obstacle_distance)
        filtered = sum(self.history) / len(self.history)
        stop = filtered < self.safe_distance  # equality vulnerability
        return (VelocityCommand(0.0), "STOP") if stop else (VelocityCommand(0.25), "MOVE")


class FailSafeController(Controller):
    component_id = "failsafe_logic_C"
    dependencies = ("front_distance_adapter_v1", "freshness_guard_v1")

    def decide(self, value: NormalizedInput) -> tuple[VelocityCommand, str]:
        invalid = value.front_obstacle_distance is None or value.sensor_age_ms > 100
        stop = invalid or value.front_obstacle_distance <= self.safe_distance
        return (VelocityCommand(0.0), "FAIL_SAFE_STOP") if stop else (VelocityCommand(0.2), "MOVE")


def build_controller(variant: str, safe_distance: float) -> Controller:
    classes = {"A": DirectThresholdController, "B": FilteredThresholdController, "C": FailSafeController}
    return classes[variant](safe_distance)
