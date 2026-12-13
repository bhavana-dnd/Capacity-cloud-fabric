from __future__ import annotations

import random
from itertools import combinations

from .models import ExposureScore, RobotSpec


def eligible(robots: list[RobotSpec]) -> list[RobotSpec]:
    return [robot for robot in robots if robot.healthy and robot.capable]


def select_tc_cmfe(robots: list[RobotSpec], scores: list[ExposureScore]) -> tuple[str, str]:
    by_id = {robot.robot_id: robot for robot in eligible(robots)}
    valid = [score for score in scores if score.robot_i in by_id and score.robot_j in by_id]
    winner = min(valid, key=lambda score: (score.score, by_id[score.robot_i].goal_distance + by_id[score.robot_j].goal_distance, score.robot_i, score.robot_j))
    return winner.robot_i, winner.robot_j


def select_random(robots: list[RobotSpec], seed: int) -> tuple[str, str]:
    picked = random.Random(seed).sample(eligible(robots), 2)
    return tuple(sorted((picked[0].robot_id, picked[1].robot_id)))


def select_closest(robots: list[RobotSpec]) -> tuple[str, str]:
    picked = sorted(eligible(robots), key=lambda robot: (robot.goal_distance, robot.robot_id))[:2]
    return picked[0].robot_id, picked[1].robot_id
