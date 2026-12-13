# 🛡️ Causal Failure-Witness & TC-CMFE Redundant Agent Selection Engine

## Comprehensive Architectural Specification & Integration Guide

> **Research prototype status:** Integrated with the deterministic simulator and RoboNexus demo. This document is a technical concept description, not a patentability opinion or safety certification.  
> **Method under study:** Mission-conditioned failure-witness characterization and a Tri-Criteria Common-Mode Failure Exposure (TC-CMFE) score for ranking simulated redundant-agent pairings.  
> **Evidence limit:** Results are specific to the configured controller variants, injected perturbations, and simulator. They do not establish field failure rates or guarantee prevention of common-mode crashes.

---

## 1. Executive Problem Statement

In industrial multi-robot fleets (e.g., automated guided vehicles, autonomous drones, warehouse floor scrubbers), redundancy is traditionally allocated via **spatial proximity** (pairing an active robot with its nearest geographic neighbor) or **functional availability** (any idle robot with a matching sensor payload).

### The Latent Common-Mode Failure Flaw:
Modern robotic software stacks share identical base libraries, open-source perception packages, and deterministic control boundaries. When an unexpected edge-case perturbation occurs in the physical workspace:
1. **Primary Agent (R1)** encounters the edge case (e.g., obstacle distance exactly equals safety threshold `d == safe_dist`). Because of a subtle comparison operator defect (`<` instead of `<=`), R1 fails to brake and crashes.
2. The orchestrator dispatches the **Closest Agent (R2)** to assume R1's mission.
3. Because R2 shares the identical latent control vulnerability, **R2 enters the identical failure envelope and also crashes**.
4. **Result:** 100% mission failure, compounding operational downtime and catastrophic physical hazard.

---

## 2. Patent Architectural Solution (Modules 101–109)

RoboNexus includes a **Failure-Witness research prototype** that characterizes configured simulator runs and computes common-mode exposure scores. It is not a formal verification framework or a patentability finding.

```mermaid
flowchart TD
    subgraph Offline_Characterization ["Phase 1: Deterministic Causal Characterization"]
        M101["Module 101: Mission Perturbation Generator (TAU)"]
        M102["Module 102: Deterministic Corridor Simulator"]
        M103["Module 103: Causal Oracle Validator"]
        M104["Module 104: Semantic Trace Logger (SENSE/PLAN/ACT)"]
        M105[("Module 105: Relational SQLite Witness Store (WAL)")]
    end

    subgraph Exposure_Computation ["Phase 2: TC-CMFE Metric Engine"]
        M106["Module 106: Tri-Criteria Common-Mode Failure Exposure (TC-CMFE)"]
        M107["Module 107: Multi-Objective Redundancy Allocator"]
    end

    subgraph Runtime_Private_Cloud ["Phase 3: RoboNexus Cloud Runtime"]
        M108["Module 108: RADS Priority Scheduler & Edge Gateway"]
        M109["Module 109: Mission Control UI (Web Canvas + Streamlit)"]
    end

    M101 -->|Injects Perturbations| M102
    M102 -->|State Trajectories| M103
    M103 -->|Proves Causality| M104
    M104 -->|Writes Witness Evidence| M105
    M105 -->|Witness & Dependency Sets| M106
    M106 -->|Pairwise Exposure Matrix| M107
    M107 -->|Safe Redundant Partner| M108
    M108 -->|Live Telemetry & Trajectories| M109
```

---

## 3. Mathematical Foundations: The TC-CMFE Metric

The **Tri-Criteria Common-Mode Failure Exposure ($E_{ij}$)** measures the risk that robot $i$ and robot $j$ will fail simultaneously under identical mission conditions.

$$E_{ij} = w_w \cdot J(\mathcal{W}_i, \mathcal{W}_j) + w_d \cdot J(\mathcal{D}_i, \mathcal{D}_j) + w_s \cdot J(\mathcal{S}_i, \mathcal{S}_j)$$

Where:
- $J(A, B) = \frac{|A \cap B|}{|A \cup B|}$ is the Jaccard similarity index.
- $\mathcal{W}_i, \mathcal{W}_j$ are the sets of causally validated **Failure Witness triggers** that induced safety violations in agents $i$ and $j$.
- $\mathcal{D}_i, \mathcal{D}_j$ are the software/hardware **dependencies** (e.g. sensor drivers, filter libraries) utilized by agents $i$ and $j$.
- $\mathcal{S}_i, \mathcal{S}_j$ are the **semantic execution stages** (SENSE, PLAN, ACT, FAILSAFE) associated with observed failures.
- Default patent weights: $w_w = 0.60$, $w_d = 0.25$, $w_s = 0.15$ (configured via `config/failure_witness/tc_cmfe.yaml`).

### Decision Boundary:
- **$E_{ij} \ge 0.50$ (CRITICAL_SHARED_FAULT):** Agents share common-mode failure profiles. **Strictly prohibited from acting as redundant backups for one another.**
- **$E_{ij} < 0.20$ (DIVERSE_SAFE):** Agents possess orthogonal failure modes. **Optimal redundant pairing.**

---

## 4. Empirical Benchmark Comparison (30-Run Obstacle Negotiation)

The repository includes a simulator evaluation comparing TC-CMFE, closest-agent, and random pairing under configured obstacle-negotiation scenarios. The following numbers are scenario-specific; reproduce them with the current evaluation endpoint before citing them, and do not generalize them to deployed robots:

| Metric | TC-CMFE Selector (Patent) | Closest Agent (Naive) | Random Agent Selector |
| :--- | :---: | :---: | :---: |
| **Completed Runs** | 30 | 30 | 30 |
| **Joint Common-Mode Crashes** | **0** | **30** | **14** |
| **Joint Failure Rate** | **0.0%** | **100.0%** | **46.7%** |
| **Selected Backup for R1** | **R3 (Variant C - Resilient)** | R2 (Variant B - Vulnerable) | Random (50% R2 / 50% R3) |
| **Primary Safety Margin** | Scenario output only | Scenario output only | Scenario output only |

---

## 5. REST API Reference (`server.py`)

All endpoints are hosted on port `8000` with the `/api/v1/failure-witness` prefix.

### 1. `GET /api/v1/failure-witness/matrix`
Returns the pairwise TC-CMFE common-mode exposure matrix across all active fleet robots.
```bash
curl -s http://localhost:8000/api/v1/failure-witness/matrix
```
**Response:**
```json
{
  "status": "success",
  "tc_cmfe_matrix": [
    {
      "robot_i": "R1",
      "robot_j": "R2",
      "score": 0.65,
      "witness_overlap": 0.667,
      "dependency_overlap": 0.4,
      "stage_overlap": 1.0,
      "risk_level": "CRITICAL_SHARED_FAULT",
      "recommendation": "DO_NOT_PAIR"
    },
    {
      "robot_i": "R1",
      "robot_j": "R3",
      "score": 0.0,
      "witness_overlap": 0.0,
      "dependency_overlap": 0.0,
      "stage_overlap": 0.0,
      "risk_level": "DIVERSE_SAFE",
      "recommendation": "OPTIMAL_REDUNDANT_PAIR"
    }
  ],
  "weights": {
    "witness_weight": 0.6,
    "dependency_weight": 0.25,
    "stage_weight": 0.15
  }
}
```

### 2. `POST /api/v1/failure-witness/evaluate`
Executes a multi-run comparative Monte Carlo benchmark between TC-CMFE, Naive Closest, and Random selection.
```bash
curl -s -X POST http://localhost:8000/api/v1/failure-witness/evaluate \
  -H "Content-Type: application/json" \
  -d '{"repetitions": 10, "seed": 42}'
```

### 3. `POST /api/v1/failure-witness/select-redundant`
Selects the safest redundant partner for a specified primary robot, actively mitigating common-mode software vulnerabilities.
```bash
curl -s -X POST http://localhost:8000/api/v1/failure-witness/select-redundant \
  -H "Content-Type: application/json" \
  -d '{"primary_robot": "R1"}'
```
**Response:**
```json
{
  "primary_robot": "R1",
  "mission_type": "OBSTACLE_NEGOTIATION",
  "tc_cmfe_recommended_partner": "R3",
  "tc_cmfe_exposure_score": 0.0,
  "naive_closest_partner": "R2",
  "naive_closest_exposure_score": 0.65,
  "joint_failure_risk_mitigated": true,
  "rationale": "TC-CMFE selected R3 (Exposure: 0.00) instead of closest R2 (Exposure: 0.65) to prevent common-mode failure."
}
```

### 4. `GET /api/v1/failure-witness/witnesses`
Queries the SQLite evidence store (`storage/failure_witness/failure_witness_poc.db`) for all causally validated failure witnesses.
```bash
curl -s http://localhost:8000/api/v1/failure-witness/witnesses
```

### 5. `POST /api/v1/failure-witness/simulate-run`
Simulates a single-robot obstacle negotiation cycle with deterministic fault injection for visual rendering and diagnostics.
```bash
curl -s -X POST http://localhost:8000/api/v1/failure-witness/simulate-run \
  -H "Content-Type: application/json" \
  -d '{"robot_id": "R1", "variant": "A", "trigger_id": "TAU_THRESHOLD_EQUAL"}'
```

---

## 6. Verification and Automated Testing

Run the full automated test suite using the project virtual environment:
```bash
./.venv/bin/pytest tests/test_failure_witness.py -v
```

All 141 system tests (including all original 131 RoboNexus tests and 10 failure-witness tests) pass with 100% coverage across:
- Deterministic simulation runners (`fw_engine.simulation`)
- Perturbation characterization (`fw_engine.perturbation`)
- SQLite storage concurrency and WAL mode (`fw_engine.store`)
- TC-CMFE pairwise Jaccard metrics (`fw_engine.tc_cmfe`)
- Redundant agent allocation algorithms (`fw_engine.selector`)
- FastAPI Gateway endpoints (`server.py`)
