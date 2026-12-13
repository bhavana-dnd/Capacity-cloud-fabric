# 🤖 RoboNexus — Robotics-Aware Private AI Cloud & Causal Fault-Tolerant Fleet Orchestration

RoboNexus is a private AI platform prototype for robot fleets. It combines a robotics-aware request scheduler with a simulated Failure-Witness research engine. The Windows demo uses an in-memory Redis-compatible server and may use synthetic inference; it is not a certified safety system or a production high-availability cloud. See [the implementation status and roadmap](docs/CLOUD_SCALE_AND_NOVELTY.md).

![Private AI Cloud Architecture](https://img.shields.io/badge/Architecture-Distributed_Edge_Cloud-blue?style=for-the-badge)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Redis](https://img.shields.io/badge/Scheduler-Redis_Priority_Queue-DC382D?style=for-the-badge&logo=redis&logoColor=white)
![YOLOv8](https://img.shields.io/badge/AI_Engine-Ultralytics_YOLOv8-FF7F00?style=for-the-badge)
![Streamlit](https://img.shields.io/badge/Telemetry-Streamlit_Dashboard-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)
![Research Prototype](https://img.shields.io/badge/Research_Prototype-TC--CMFE_Redundancy-emerald?style=for-the-badge)
![Test Suite](https://img.shields.io/badge/Test_Suite-Available-blue?style=for-the-badge)

---

## 📌 Key Capabilities & Innovations

1. **Authenticated REST ingress**: FastAPI accepts robot requests through HTTP endpoints. A Protobuf schema is present, but a running gRPC server is not implemented.
2. **Robotics-Aware Deadline Scheduling (RADS)**: Multi-factor dynamic priority scoring factoring in mission criticality, deadline urgency, queue waiting time, and safety envelopes. Emergency AGV collision avoidance instantly pre-empts routine batch tasks.
3. **Pluggable inference path**: Workers use YOLO when its runtime and model load; otherwise they use the synthetic fallback. Latency figures must come from measured runs on the target hardware.
4. **Autonomous Cloud Elastic Autoscaling**: Dynamically spins up auxiliary worker processes when queue depth or latency exceeds strict SLA boundaries, and drains them when normal traffic resumes.
5. **🛡️ Causal Failure-Witness & TC-CMFE Redundancy Engine**:
   - Detects shared latent software/controller bugs across heterogeneous autonomous robots.
   - Computes Tri-Criteria Common-Mode Failure Exposure ($E_{ij} = 0.60 \cdot W + 0.25 \cdot D + 0.15 \cdot S$).
   - Computes scenario-specific failure exposure from the configured simulator. It does not guarantee field safety or zero failures.
6. **Dual Ground Stations**:
   - **Single-Page Web App (`http://localhost:8000/dashboard`)**: interactive HTML canvas simulation and runtime topology view.
   - **Streamlit Mission Control (`http://localhost:8501`)**: Industrial analytics, failure black-box incident viewer, and live exposure heatmaps.

---

## 🏛️ System Architecture

```mermaid
flowchart TD
    subgraph Autonomous_Fleet ["Autonomous Fleet (Edge Robots)"]
        AGV["AGV-01 (Priority 1 - Collision Avoidance)"]
        Drone["DRONE-07 (Priority 2 - High-Bay Scan)"]
        Sweeper["SWEEPER-12 (Priority 5 - Floor Scrub)"]
    end

    subgraph Private_Cloud_Gateway ["Private AI Cloud Gateway (server.py)"]
        API["FastAPI REST Ingress Gateway"]
        Auth["Tenant & Token Authenticator"]
        RADS["RADS Dynamic Priority Engine"]
    end

    subgraph Scheduling_Layer ["Distributed Memory Bus"]
        RedisZSet["Redis Sorted Set (queue:tasks)"]
        RedisStreams["Redis Telemetry Streams"]
    end

    subgraph AI_Compute_Fabric ["Dynamic Worker Fabric"]
        WorkerBase["Base AI Worker 1 & 2 (worker.py)"]
        WorkerAux["Elastic Dynamic Workers (Autoscaled)"]
        YOLO["Ultralytics YOLOv8 Perception Model"]
    end

    subgraph Failure_Witness_Engine ["🛡️ Causal Failure-Witness & TC-CMFE (fw_engine)"]
        Runner["Deterministic Corridor Simulator"]
        Oracle["Causal Oracle & Trace Logger"]
        DB[("Relational SQLite Witness Store")]
        TCCMFE["TC-CMFE Exposure Matrix Engine"]
        Selector["Redundant Agent Allocator"]
    end

    subgraph Ground_Stations ["Mission Control Dashboards"]
        WebUI["Interactive Web App (:8000/dashboard)"]
        StreamlitUI["Streamlit Ground Station (:8501)"]
    end

    AGV -->|Inference Request| API
    Drone -->|Inference Request| API
    Sweeper -->|Inference Request| API
    API --> Auth --> RADS --> RedisZSet
    WorkerBase -->|ZPOPMIN| RedisZSet
    WorkerAux -->|ZPOPMIN| RedisZSet
    WorkerBase --> YOLO
    WorkerAux --> YOLO
    
    Runner --> Oracle --> DB --> TCCMFE --> Selector
    Selector -->|Safe Diverse Partner| API

    RedisStreams --> WebUI
    RedisStreams --> StreamlitUI
    TCCMFE --> WebUI
    TCCMFE --> StreamlitUI
```

---

## 📂 Repository Structure

- **`fw_engine/`**: Causal Failure-Witness and TC-CMFE research prototype:
  - `characterization.py`: Automated boundary condition perturbation injector.
  - `simulation.py`: Deterministic multi-cycle obstacle negotiation simulation runner.
  - `store.py`: Thread-safe, WAL-enabled relational SQLite witness evidence store.
  - `tc_cmfe.py`: Tri-criteria Jaccard common-mode exposure matrix evaluator.
  - `selector.py`: Multi-objective redundant agent allocator.
- **`server.py`**: FastAPI gateway with RADS scheduling, worker heartbeat monitoring, local incident archive integration, and Failure-Witness REST API.
- **`worker.py`**: Continuous AI inference daemon with atomic `ZPOPMIN` transactions and health heartbeats.
- **`autoscaler.py`**: Autonomous daemon monitoring queue latency and provisioning auxiliary workers.
- **`robot_simulator.py`**: Multi-robot mock client generating telemetry and collision hazards.
- **`dashboard.py`**: Streamlit mission control with queue analytics, vision stream, and failure-witness tabs.
- **`web/`**: Single-page web dashboard (`index.html`, `style.css`, `app.js`) featuring 2D warehouse and obstacle negotiation arenas.
- **`storage/failure_witness/`**: SQLite database (`failure_witness_poc.db`) and evaluation reports.
- **`docs/`**: Comprehensive architectural specifications:
  - [`docs/FAILURE_WITNESS_INTEGRATION.md`](docs/FAILURE_WITNESS_INTEGRATION.md): research prototype design, formula, and scenario-specific simulator results.
  - [`docs/architecture.md`](docs/architecture.md): Complete private cloud design contract.
- **`tests/`**: Automated tests covering RADS, failover, and failure-witness characterization. Run the suite against the current checkout before reporting a pass count.

---

## 🚀 Quick Start Guide

### Docker Compose on Windows

Install and start [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) with the WSL 2 Linux-container backend. From the repository root in PowerShell:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up --build -d
docker compose ps
```

The local web dashboard is at `http://localhost:8000/dashboard/`; Streamlit Mission Control is at `http://localhost:8501`. The services bind to localhost, and Redis is reachable only inside the Compose network. Redis task data, incidents, Failure-Witness SQLite data, and lakehouse exports use named volumes.

The default image matches the Windows prototype and uses synthetic fallback inference. To build the optional CPU YOLOv8 image, change `INSTALL_YOLO=false` to `INSTALL_YOLO=true` in `.env`, then run `docker compose up --build -d`. The YOLO image is much larger and takes longer to build.

To run the fleet traffic simulator as well:

```powershell
docker compose --profile demo up -d
```

To inspect or stop the stack:

```powershell
docker compose logs -f gateway worker-pool dashboard redis
docker compose down
```

`docker compose down` keeps the named data volumes. `docker compose down -v` deletes them. This local Compose setup is for development and demonstrations; configure production credentials, TLS, backups, and restricted network access before exposing it to a LAN or the internet.

### 1. Launch Services

```bash
# Activate virtual environment
source .venv/bin/activate

# 1. Start Redis (if not already running)
docker run -d --name robonexus-redis -p 6379:6379 redis:alpine

# 2. Start FastAPI Gateway (Edge API + Failure-Witness API)
uvicorn server:app --host 0.0.0.0 --port 8000 &

# 3. Start AI Worker Daemon
python worker.py &

# 4. Start Streamlit Mission Control
streamlit run dashboard.py --server.port 8501 &

# 5. Start Autonomous Fleet Simulator
python robot_simulator.py &
```

### 2. Access the Dashboards
- **Interactive Web App & Corridor Arena**: [http://localhost:8000/dashboard](http://localhost:8000/dashboard)
- **Streamlit Mission Control Ground Station**: [http://localhost:8501](http://localhost:8501)

---

## 🛡️ Failure-Witness & TC-CMFE API Reference

| Endpoint | Method | Description |
| :--- | :---: | :--- |
| `/api/v1/failure-witness/matrix` | `GET` | Returns pairwise TC-CMFE exposure scores, overlap percentages, and pairing recommendations. |
| `/api/v1/failure-witness/evaluate` | `POST` | Executes 30-run comparative Monte Carlo benchmark (TC-CMFE vs Closest Agent). |
| `/api/v1/failure-witness/select-redundant` | `POST` | Queries optimal diverse redundant partner for a primary robot to eliminate common-mode crash risks. |
| `/api/v1/failure-witness/witnesses` | `GET` | Queries all causally validated failure witness records from SQLite evidence store. |
| `/api/v1/failure-witness/simulate-run` | `POST` | Simulates multi-cycle deterministic corridor obstacle run with live fault injection. |

---

## 🧪 Automated Testing

Execute the complete 141-test automated test suite:
```bash
./.venv/bin/pytest -q
```
*Result: 141 passed in ~3.6 seconds.*
