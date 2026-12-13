from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from pathlib import Path

from .models import ExposureScore, FailureWitness, RunResult


SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (run_id TEXT PRIMARY KEY, robot_id TEXT, controller_variant TEXT, mission_stage TEXT, context_id TEXT, trigger_id TEXT, seed INTEGER, controller_version TEXT);
CREATE TABLE IF NOT EXISTS trace_events (id INTEGER PRIMARY KEY, run_id TEXT, timestamp REAL, semantic_stage TEXT, component_id TEXT, dependencies TEXT, input_summary TEXT, output_summary TEXT);
CREATE TABLE IF NOT EXISTS causal_slices (slice_id TEXT, run_id TEXT, event_ids TEXT);
CREATE TABLE IF NOT EXISTS outcomes (run_id TEXT PRIMARY KEY, outcome_class TEXT, unsafe INTEGER);
CREATE TABLE IF NOT EXISTS failure_witnesses (witness_id TEXT PRIMARY KEY, robot_id TEXT, controller_variant TEXT, mission_stage TEXT, context_id TEXT, trigger_id TEXT, unsafe_outcome_class TEXT, with_trigger_run_id TEXT, counterfactual_run_id TEXT, causal_slice_id TEXT, validated INTEGER);
CREATE TABLE IF NOT EXISTS common_mode_witnesses (id INTEGER PRIMARY KEY, robot_i TEXT, robot_j TEXT, trigger_id TEXT, unsafe_outcome_class TEXT);
CREATE TABLE IF NOT EXISTS exposure_scores (id INTEGER PRIMARY KEY, experiment_id TEXT, robot_i TEXT, robot_j TEXT, witness_overlap REAL, dependency_overlap REAL, stage_overlap REAL, score REAL);
CREATE TABLE IF NOT EXISTS selections (id INTEGER PRIMARY KEY, experiment_id TEXT, strategy TEXT, selected_robots TEXT, exposure REAL);
CREATE TABLE IF NOT EXISTS experiments (experiment_id TEXT PRIMARY KEY, timestamp TEXT, git_commit TEXT, random_seed INTEGER, metadata TEXT);
"""


class WitnessStore:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path, timeout=30.0)
        self.connection.execute("PRAGMA journal_mode=WAL;")
        self.connection.execute("PRAGMA busy_timeout=5000;")
        self.connection.executescript(SCHEMA)
        self.connection.commit()

    def close(self) -> None:
        try:
            self.connection.commit()
            self.connection.close()
        except Exception:
            pass

    def save_run(self, run: RunResult, controller_version: str, mission_stage: str, context_id: str) -> None:
        self.connection.execute("INSERT OR REPLACE INTO runs VALUES (?,?,?,?,?,?,?,?)", (run.run_id, run.robot.robot_id, run.robot.variant, mission_stage, context_id, run.trigger_id, run.seed, controller_version))
        for event in run.traces:
            self.connection.execute("INSERT INTO trace_events(run_id,timestamp,semantic_stage,component_id,dependencies,input_summary,output_summary) VALUES (?,?,?,?,?,?,?)",
                                    (run.run_id, event.timestamp, event.semantic_stage, event.component_id, json.dumps(event.dependencies), json.dumps(event.input_summary), json.dumps(event.output_summary)))
        self.connection.execute("INSERT OR REPLACE INTO outcomes VALUES (?,?,?)", (run.run_id, run.outcome, int(run.unsafe)))
        self.connection.commit()

    def save_witness(self, witness: FailureWitness, event_count: int) -> None:
        self.connection.execute("INSERT OR REPLACE INTO failure_witnesses VALUES (?,?,?,?,?,?,?,?,?,?,?)", tuple(asdict(witness).values()))
        self.connection.execute("INSERT INTO causal_slices VALUES (?,?,?)", (witness.causal_slice_id, witness.with_trigger_run_id, json.dumps(list(range(event_count)))))
        self.connection.commit()

    def save_common_mode(self, item: tuple[str, str, str, str]) -> None:
        self.connection.execute("INSERT INTO common_mode_witnesses(robot_i,robot_j,trigger_id,unsafe_outcome_class) VALUES (?,?,?,?)", item)
        self.connection.commit()

    def save_exposure(self, experiment_id: str, score: ExposureScore) -> None:
        self.connection.execute("INSERT INTO exposure_scores(experiment_id,robot_i,robot_j,witness_overlap,dependency_overlap,stage_overlap,score) VALUES (?,?,?,?,?,?,?)", (experiment_id, *asdict(score).values()))
        self.connection.commit()

    def save_selection(self, experiment_id: str, strategy: str, selected: tuple[str, str], exposure: float) -> None:
        self.connection.execute("INSERT INTO selections(experiment_id,strategy,selected_robots,exposure) VALUES (?,?,?,?)", (experiment_id, strategy, json.dumps(selected), exposure))
        self.connection.commit()

    def save_experiment(self, experiment_id: str, timestamp: str, git_commit: str, seed: int, metadata: dict[str, object]) -> None:
        self.connection.execute("INSERT OR REPLACE INTO experiments VALUES (?,?,?,?,?)", (experiment_id, timestamp, git_commit, seed, json.dumps(metadata, sort_keys=True)))
        self.connection.commit()

