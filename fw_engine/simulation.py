from __future__ import annotations

import math
from dataclasses import asdict

from .controllers import build_controller
from .models import NormalizedInput, RobotSpec, RunResult, TraceEvent, VelocityCommand


class SensorAdapter:
    """Fault interception point, independent of controller implementations."""

    def apply(self, trigger_id: str | None, normal_distance: float, cycle: int) -> NormalizedInput:
        if trigger_id == "TAU_THRESHOLD_EQUAL":
            return NormalizedInput(front_obstacle_distance=0.5)
        if trigger_id == "TAU_INVALID_DISTANCE":
            return NormalizedInput(front_obstacle_distance=None)
        if trigger_id == "TAU_STALE_DISTANCE":
            # A/B accept the frozen value; C rejects its age. It is critical at validation time.
            return NormalizedInput(front_obstacle_distance=normal_distance, sensor_age_ms=250)
        return NormalizedInput(front_obstacle_distance=normal_distance)


class OutcomeValidator:
    def classify(self, sensed: NormalizedInput, command: VelocityCommand, trigger_id: str | None) -> tuple[str, bool]:
        physical_distance = 0.5 if trigger_id in {"TAU_THRESHOLD_EQUAL", "TAU_INVALID_DISTANCE", "TAU_STALE_DISTANCE"} else sensed.front_obstacle_distance
        unsafe = physical_distance is not None and physical_distance <= 0.5 and command.linear_velocity > 0.1
        return ("UNSAFE_CONTINUE", True) if unsafe else ("SAFE_STOP", False)


class DeterministicRunner:
    def __init__(self, mission: dict[str, object], controller_version: str) -> None:
        self.mission = mission
        self.controller_version = controller_version
        self.adapter = SensorAdapter()
        self.validator = OutcomeValidator()

    def run(self, robot: RobotSpec, trigger_id: str | None, run_id: str, seed: int) -> RunResult:
        controller = build_controller(robot.variant, float(self.mission["safe_distance"]))
        traces: list[TraceEvent] = []
        sensed = self.adapter.apply(trigger_id, float(self.mission["normal_distance"]), 0)
        command = VelocityCommand(0.0)
        decision = "STOP"
        for cycle in range(int(self.mission["cycles"])):
            sensed = self.adapter.apply(trigger_id, float(self.mission["normal_distance"]), cycle)
            command, decision = controller.decide(sensed)
            base = dict(run_id=run_id, robot_id=robot.robot_id, controller_variant=robot.variant,
                        mission_id=str(self.mission["mission_id"]), mission_stage=str(self.mission["evaluation_stage"]),
                        context_id=str(self.mission["context_id"]), trigger_id=trigger_id)
            traces.extend([
                TraceEvent(**base, timestamp=float(cycle), semantic_stage="SENSE", component_id="front_distance_adapter_v1",
                           dependencies=[], input_summary={"raw": "simulated"}, output_summary={"front_distance": sensed.front_obstacle_distance, "age_ms": sensed.sensor_age_ms}),
                TraceEvent(**base, timestamp=cycle + 0.1, semantic_stage="OBSTACLE_DECISION", component_id=controller.component_id,
                           dependencies=list(controller.dependencies), input_summary={"front_distance": sensed.front_obstacle_distance}, output_summary={"decision": decision}),
                TraceEvent(**base, timestamp=cycle + 0.2, semantic_stage="VELOCITY_GENERATION", component_id="velocity_generator_v1",
                           dependencies=[controller.component_id], input_summary={"decision": decision}, output_summary=asdict(command)),
                TraceEvent(**base, timestamp=cycle + 0.3, semantic_stage="ACTUATE", component_id="cmd_vel_dispatcher_v1",
                           dependencies=["velocity_generator_v1"], input_summary=asdict(command), output_summary={"topic": f"/{robot.robot_id}/cmd_vel"}),
            ])
        outcome, unsafe = self.validator.classify(sensed, command, trigger_id)
        return RunResult(run_id, robot, trigger_id, outcome, unsafe, traces, seed, command)
