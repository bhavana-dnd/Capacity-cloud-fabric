from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class NormalizedInput:
    front_obstacle_distance: float | None
    pose_x: float = 0.0
    pose_y: float = 0.0
    heading: float = 0.0
    pose_age_ms: int = 0
    sensor_age_ms: int = 0
    mission_stage: str = "OBSTACLE_NEGOTIATION"
    goal_distance: float = 1.0


@dataclass(frozen=True)
class VelocityCommand:
    linear_velocity: float
    angular_velocity: float = 0.0


@dataclass(frozen=True)
class RobotSpec:
    robot_id: str
    variant: str
    goal_distance: float
    healthy: bool = True
    capable: bool = True


@dataclass
class TraceEvent:
    run_id: str
    robot_id: str
    controller_variant: str
    mission_id: str
    mission_stage: str
    context_id: str
    timestamp: float
    semantic_stage: str
    component_id: str
    dependencies: list[str]
    trigger_id: str | None
    input_summary: dict[str, Any]
    output_summary: dict[str, Any]


@dataclass
class RunResult:
    run_id: str
    robot: RobotSpec
    trigger_id: str | None
    outcome: str
    unsafe: bool
    traces: list[TraceEvent]
    seed: int
    command: VelocityCommand


@dataclass(frozen=True)
class FailureWitness:
    witness_id: str
    robot_id: str
    controller_variant: str
    mission_stage: str
    context_id: str
    trigger_id: str
    unsafe_outcome_class: str
    with_trigger_run_id: str
    counterfactual_run_id: str
    causal_slice_id: str
    validated: bool = True


@dataclass(frozen=True)
class ExposureScore:
    robot_i: str
    robot_j: str
    witness_overlap: float
    dependency_overlap: float
    stage_overlap: float
    score: float


@dataclass
class ExperimentResult:
    strategy: str
    selected: tuple[str, str]
    outcomes: dict[str, str]
    joint_failure: bool
    mission_success: bool
    exposure: float
    metadata: dict[str, Any] = field(default_factory=dict)
