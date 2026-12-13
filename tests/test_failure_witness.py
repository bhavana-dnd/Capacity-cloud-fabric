"""Unit and integration tests for the Failure-Witness-Robotics engine and TC-CMFE selector."""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from fw_engine.experiment import run_evaluation
from fw_engine.metrics import calculate_exposure, jaccard
from fw_engine.models import ExposureScore, FailureWitness, RobotSpec
from fw_engine.selector import select_tc_cmfe
from fw_engine.simulation import DeterministicRunner
from fw_engine.witness import common_modes, validate_witness

MISSION = {
    "mission_id": "m",
    "evaluation_stage": "OBSTACLE_NEGOTIATION",
    "context_id": "ctx_boundary",
    "safe_distance": 0.5,
    "normal_distance": 0.8,
    "cycles": 3,
}


def make_witness(robot: str, trigger: str) -> FailureWitness:
    return FailureWitness(
        f"w-{robot}-{trigger}",
        robot,
        robot,
        "OBSTACLE_NEGOTIATION",
        "ctx",
        trigger,
        "UNSAFE_CONTINUE",
        "on",
        "off",
        "slice",
    )


class FailureWitnessUnitTests(unittest.TestCase):
    def test_threshold_is_counterfactually_valid_for_a_and_b_only(self) -> None:
        runner = DeterministicRunner(MISSION, "1")
        witnesses = []
        for robot in [RobotSpec("R1", "A", 1), RobotSpec("R2", "B", 2), RobotSpec("R3", "C", 3)]:
            witness = validate_witness(
                runner.run(robot, "TAU_THRESHOLD_EQUAL", f"on-{robot.robot_id}", 42),
                runner.run(robot, None, f"off-{robot.robot_id}", 42),
            )
            if witness:
                witnesses.append(witness)
        self.assertEqual([w.robot_id for w in witnesses], ["R1", "R2"])
        self.assertEqual(
            common_modes(witnesses), [("R1", "R2", "TAU_THRESHOLD_EQUAL", "UNSAFE_CONTINUE")]
        )

    def test_invalid_distance_has_different_failure_relation(self) -> None:
        runner = DeterministicRunner(MISSION, "1")
        unsafe = {
            variant: runner.run(
                RobotSpec(variant, variant, 1), "TAU_INVALID_DISTANCE", variant, 42
            ).unsafe
            for variant in "ABC"
        }
        self.assertEqual(unsafe, {"A": True, "B": False, "C": False})

    def test_counterfactual_must_be_safe(self) -> None:
        runner = DeterministicRunner(MISSION, "1")
        robot = RobotSpec("R1", "A", 1)
        unsafe_a = runner.run(robot, "TAU_THRESHOLD_EQUAL", "a", 1)
        unsafe_b = runner.run(robot, "TAU_STALE_DISTANCE", "b", 1)
        self.assertIsNone(validate_witness(unsafe_a, unsafe_b))

    def test_empty_jaccard_is_zero(self) -> None:
        self.assertEqual(jaccard(set(), set()), 0.0)

    def test_witness_component_dominates_exposure(self) -> None:
        weights = {"witness_weight": 0.6, "dependency_weight": 0.25, "stage_weight": 0.15}
        result = calculate_exposure(
            "R1", "R2", [make_witness("R1", "T"), make_witness("R2", "T")], {}, weights
        )
        self.assertEqual(result.witness_overlap, 1.0)
        self.assertEqual(result.score, 0.6)

    def test_selector_chooses_lowest_exposure(self) -> None:
        robots = [RobotSpec("R1", "A", 1), RobotSpec("R2", "B", 2), RobotSpec("R3", "C", 3)]
        scores = [
            ExposureScore("R1", "R2", 1, 1, 1, 0.9),
            ExposureScore("R1", "R3", 0, 0, 0, 0.1),
            ExposureScore("R2", "R3", 0, 0, 0, 0.2),
        ]
        self.assertEqual(select_tc_cmfe(robots, scores), ("R1", "R3"))

    def test_end_to_end_creates_all_tables_and_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "poc.db"
            report = run_evaluation(repetitions=3, seed=42, database=path)
            self.assertEqual(report["summary"]["tc_cmfe"]["joint_failure_rate"], 0.0)
            self.assertEqual(report["summary"]["closest"]["joint_failure_rate"], 1.0)
            with sqlite3.connect(path) as connection:
                names = {
                    row[0]
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
            required = {
                "runs",
                "trace_events",
                "causal_slices",
                "outcomes",
                "failure_witnesses",
                "common_mode_witnesses",
                "exposure_scores",
                "selections",
                "experiments",
            }
            self.assertTrue(required <= names)

    def test_api_get_failure_witness_matrix(self) -> None:
        from fastapi.testclient import TestClient
        import server
        client = TestClient(server.app)
        res = client.get("/api/v1/failure-witness/matrix")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["status"], "success")
        self.assertTrue(len(data["tc_cmfe_matrix"]) >= 3)
        # Verify R1-R2 has high exposure due to shared threshold vulnerability
        r1_r2 = next(s for s in data["tc_cmfe_matrix"] if (s["robot_i"], s["robot_j"]) in [("R1", "R2"), ("R2", "R1")])
        self.assertGreater(r1_r2["score"], 0.3)
        self.assertEqual(r1_r2["risk_level"], "CRITICAL_SHARED_FAULT")

    def test_api_select_redundant_partner(self) -> None:
        from fastapi.testclient import TestClient
        import server
        client = TestClient(server.app)
        res = client.post("/api/v1/failure-witness/select-redundant", json={"primary_robot": "R1"})
        self.assertEqual(res.status_code, 200)
        data = res.json()
        # TC-CMFE must select R3 to avoid the common mode failure with R2
        self.assertEqual(data["tc_cmfe_recommended_partner"], "R3")
        self.assertEqual(data["tc_cmfe_exposure_score"], 0.0)
        self.assertEqual(data["naive_closest_partner"], "R2")
        self.assertTrue(data["joint_failure_risk_mitigated"])

    def test_api_simulate_run(self) -> None:
        from fastapi.testclient import TestClient
        import server
        client = TestClient(server.app)
        res = client.post("/api/v1/failure-witness/simulate-run", json={
            "robot_id": "R1",
            "variant": "A",
            "trigger_id": "TAU_THRESHOLD_EQUAL"
        })
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["outcome"], "UNSAFE_CONTINUE")
        self.assertTrue(data["unsafe_collision"])
        self.assertTrue(len(data["trace_events"]) > 0)

