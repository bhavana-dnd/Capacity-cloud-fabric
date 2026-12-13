from __future__ import annotations

import csv
import json
import logging
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from .config import load_config, project_root
from .metrics import exposure_matrix
from .models import ExperimentResult, FailureWitness, RobotSpec, TraceEvent
from .selector import select_closest, select_random, select_tc_cmfe
from .simulation import DeterministicRunner
from .store import WitnessStore
from .witness import causal_slice, common_modes, validate_witness

LOGGER = logging.getLogger(__name__)


def _git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=project_root(), text=True, stderr=subprocess.DEVNULL).strip()
    except (subprocess.SubprocessError, FileNotFoundError):
        return "unavailable"


class ExperimentPipeline:
    def __init__(self, database: Path | None = None) -> None:
        self.mission = load_config("mission.yaml")
        controller_cfg = load_config("controllers.yaml")
        self.robots = [RobotSpec(**item) for item in controller_cfg["robots"]]
        self.controller_version = controller_cfg["controller_version"]
        self.triggers = [item["trigger_id"] for item in load_config("perturbations.yaml")["perturbations"]]
        self.weights = load_config("tc_cmfe.yaml")["tc_cmfe"]
        self.runner = DeterministicRunner(self.mission, self.controller_version)
        db_path = database or (project_root() / "storage" / "failure_witness" / "failure_witness_poc.db")
        self.store = WitnessStore(db_path)

    def characterize(self, seed: int = 42) -> tuple[list[FailureWitness], dict[str, list[TraceEvent]]]:
        witnesses: list[FailureWitness] = []
        slices: dict[str, list[TraceEvent]] = {robot.robot_id: [] for robot in self.robots}
        counterfactuals = {}
        for robot in self.robots:
            run = self.runner.run(robot, None, f"cf-{robot.robot_id}-{seed}", seed)
            counterfactuals[robot.robot_id] = run
            self.store.save_run(run, self.controller_version, self.mission["evaluation_stage"], self.mission["context_id"])
        for trigger in self.triggers:
            for robot in self.robots:
                run = self.runner.run(robot, trigger, f"with-{trigger}-{robot.robot_id}-{seed}", seed)
                self.store.save_run(run, self.controller_version, self.mission["evaluation_stage"], self.mission["context_id"])
                witness = validate_witness(run, counterfactuals[robot.robot_id])
                if witness:
                    section = causal_slice(run)
                    witnesses.append(witness)
                    slices[robot.robot_id].extend(section)
                    self.store.save_witness(witness, len(section))
        for item in common_modes(witnesses):
            self.store.save_common_mode(item)
        return witnesses, slices

    def evaluate(self, repetitions: int = 30, seed: int = 42) -> dict[str, object]:
        witnesses, slices = self.characterize(seed)
        scores = exposure_matrix(self.robots, witnesses, slices, self.weights)
        experiment_id = f"evaluation-{seed}"
        score_by_pair = {tuple(sorted((score.robot_i, score.robot_j))): score.score for score in scores}
        for score in scores:
            self.store.save_exposure(experiment_id, score)
        selectors = {
            "tc_cmfe": lambda n: select_tc_cmfe(self.robots, scores),
            "closest": lambda n: select_closest(self.robots),
            "random": lambda n: select_random(self.robots, seed + n),
        }
        results: list[ExperimentResult] = []
        # Evaluation uses the known shared threshold trigger; each strategy sees the same scenario.
        for strategy, selector in selectors.items():
            for index in range(repetitions):
                selected = selector(index)
                outcomes = {rid: self.runner.run(next(r for r in self.robots if r.robot_id == rid), "TAU_THRESHOLD_EQUAL", f"eval-{strategy}-{index}-{rid}", seed + index) for rid in selected}
                joint = all(result.unsafe for result in outcomes.values())
                success = any(not result.unsafe for result in outcomes.values())
                exposure = score_by_pair[tuple(sorted(selected))]
                results.append(ExperimentResult(strategy, selected, {rid: result.outcome for rid, result in outcomes.items()}, joint, success, exposure))
            self.store.save_selection(experiment_id, strategy, selector(0), score_by_pair[tuple(sorted(selector(0)))])
        summary = {}
        for strategy in selectors:
            group = [item for item in results if item.strategy == strategy]
            summary[strategy] = {
                "runs": len(group), "joint_failure_rate": sum(x.joint_failure for x in group) / len(group),
                "mission_success_rate": sum(x.mission_success for x in group) / len(group),
                "selected_examples": [list(x.selected) for x in group[:5]],
            }
        report = {
            "experiment_id": experiment_id, "seed": seed, "repetitions": repetitions,
            "witnesses": [w.__dict__ for w in witnesses], "common_modes": common_modes(witnesses),
            "tc_cmfe_matrix": [score.__dict__ for score in scores], "summary": summary,
            "note": "No observed witness is not proof of zero real-world risk.",
        }
        self._write_results(report, results)
        self.store.save_experiment(experiment_id, datetime.now(timezone.utc).isoformat(), _git_commit(), seed, {"repetitions": repetitions, "trigger": "TAU_THRESHOLD_EQUAL"})
        self.store.close()
        return report

    def _write_results(self, report: dict[str, object], results: list[ExperimentResult]) -> None:
        root = project_root()
        out_base = root / "storage" / "failure_witness" / "results"
        (out_base / "reports").mkdir(parents=True, exist_ok=True)
        (out_base / "csv").mkdir(parents=True, exist_ok=True)
        (out_base / "plots").mkdir(parents=True, exist_ok=True)
        (out_base / "reports" / "evaluation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        with (out_base / "csv" / "evaluation.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["strategy", "selected", "joint_failure", "mission_success", "exposure"])
            for item in results:
                writer.writerow([item.strategy, "+".join(item.selected), int(item.joint_failure), int(item.mission_success), item.exposure])


def run_evaluation(repetitions: int = 30, seed: int = 42, database: Path | None = None) -> dict[str, object]:
    return ExperimentPipeline(database).evaluate(repetitions, seed)
