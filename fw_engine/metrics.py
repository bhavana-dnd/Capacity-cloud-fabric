from __future__ import annotations

from itertools import combinations

from .models import ExposureScore, FailureWitness, RobotSpec, TraceEvent


def jaccard(left: set[str], right: set[str]) -> float:
    if not left and not right:
        return 0.0
    return len(left & right) / len(left | right)


def witness_key(witness: FailureWitness) -> str:
    return "|".join((witness.mission_stage, witness.trigger_id, witness.unsafe_outcome_class))


def calculate_exposure(robot_i: str, robot_j: str, witnesses: list[FailureWitness], slices: dict[str, list[TraceEvent]], weights: dict[str, float]) -> ExposureScore:
    wi = {witness_key(w) for w in witnesses if w.robot_id == robot_i and w.validated}
    wj = {witness_key(w) for w in witnesses if w.robot_id == robot_j and w.validated}
    di = {d for event in slices.get(robot_i, []) for d in event.dependencies}
    dj = {d for event in slices.get(robot_j, []) for d in event.dependencies}
    si = {event.semantic_stage for event in slices.get(robot_i, [])}
    sj = {event.semantic_stage for event in slices.get(robot_j, [])}
    wo, do, so = jaccard(wi, wj), jaccard(di, dj), jaccard(si, sj)
    score = weights["witness_weight"] * wo + weights["dependency_weight"] * do + weights["stage_weight"] * so
    return ExposureScore(robot_i, robot_j, wo, do, so, round(score, 6))


def exposure_matrix(robots: list[RobotSpec], witnesses: list[FailureWitness], slices: dict[str, list[TraceEvent]], weights: dict[str, float]) -> list[ExposureScore]:
    return [calculate_exposure(a.robot_id, b.robot_id, witnesses, slices, weights) for a, b in combinations(robots, 2)]
