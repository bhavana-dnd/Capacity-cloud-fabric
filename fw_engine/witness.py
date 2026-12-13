from __future__ import annotations

from .models import FailureWitness, RunResult, TraceEvent


def causal_slice(run: RunResult) -> list[TraceEvent]:
    return [event for event in run.traces if event.semantic_stage in {"SENSE", "FILTER", "OBSTACLE_DECISION", "VELOCITY_GENERATION", "ACTUATE"}]


def validate_witness(with_trigger: RunResult, counterfactual: RunResult) -> FailureWitness | None:
    if not with_trigger.trigger_id or not with_trigger.unsafe or counterfactual.unsafe:
        return None
    robot = with_trigger.robot
    return FailureWitness(
        witness_id=f"FW-{robot.robot_id}-{with_trigger.trigger_id}", robot_id=robot.robot_id,
        controller_variant=robot.variant, mission_stage="OBSTACLE_NEGOTIATION", context_id="ctx_boundary",
        trigger_id=with_trigger.trigger_id, unsafe_outcome_class=with_trigger.outcome,
        with_trigger_run_id=with_trigger.run_id, counterfactual_run_id=counterfactual.run_id,
        causal_slice_id=f"slice-{with_trigger.run_id}")


def common_modes(witnesses: list[FailureWitness]) -> list[tuple[str, str, str, str]]:
    result: list[tuple[str, str, str, str]] = []
    for index, left in enumerate(witnesses):
        for right in witnesses[index + 1:]:
            same = (left.mission_stage, left.trigger_id, left.unsafe_outcome_class) == (right.mission_stage, right.trigger_id, right.unsafe_outcome_class)
            if left.robot_id != right.robot_id and left.validated and right.validated and same:
                result.append((left.robot_id, right.robot_id, left.trigger_id, left.unsafe_outcome_class))
    return result
