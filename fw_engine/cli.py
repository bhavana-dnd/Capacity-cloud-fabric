from __future__ import annotations

import argparse
import json
import logging

from .experiment import run_evaluation


def main() -> None:
    parser = argparse.ArgumentParser(description="Failure-witness robotics patent PoC")
    parser.add_argument("command", choices=["demo", "evaluate"])
    parser.add_argument("--repetitions", type=int, default=30)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    report = run_evaluation(args.repetitions if args.command == "evaluate" else 3, args.seed)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
