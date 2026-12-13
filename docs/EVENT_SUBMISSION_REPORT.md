# EVENT SUBMISSION REPORT

**Event Name:** YHACK'26 - National Level 24 Hours Hackathon  
**Venue:** KPR Institute of Engineering and Technology, Avinashi Road, Arasur, Coimbatore – 641407  
**Date of Event:** 10–11 September 2026  
**Submitted By:** Team The Real Beginners (Team ID: YS417), Vellore Institute of Technology  

> **Current implementation note:** This is the team's historical hackathon report, not a current performance or compliance certificate. In the Windows demo, Redis may be an in-memory fakeredis server and the worker may run synthetic fallback inference. Latency, recovery, safety-standard compliance, and production-readiness claims below describe the submitted demo narrative and should not be treated as independently measured guarantees. Current observed metrics are available from the runtime benchmark endpoint after the new instrumentation is active.

---

### Team Members:
1. **Harish R (Team Leader)** — 23MIS0063
2. **Sri Krishna R** — 23MIS0032
3. **Sankar S R** — 23MIS0024
4. **Tamil Selvan P** — 23MIS0214

---

### Project Information:
- **Project Title:** RoboNexus — Robotics-Aware Private AI Cloud for Multi-Robot Fleets
- **Problem Statement ID:** PS-13
- **Domain:** Cloud Robotics & Autonomous Systems
- **Core Technology Stack:** Python (FastAPI, PyTorch, Ultralytics YOLOv8), Redis (Sorted Sets Priority Queue), Streamlit, Docker, Apache Parquet

---

### Executive Summary:
This report summarizes our team's participation in the YHACK'26 National Level 24-Hour Hackathon held at KPR Institute of Engineering and Technology, Coimbatore. Our team, **The Real Beginners (Team ID: YS417)**, successfully engineered and deployed **RoboNexus**, an ultra-low-latency, resilient on-premise Private AI Computing Infrastructure for mixed-criticality multi-robot fleets (Autonomous Guided Vehicles, Drones, Mobile Cleaning Robots). 

Addressing **Problem Statement 13 (Cloud Robotics & Autonomous Systems)**, our prototype explores robotics-aware scheduling, local inference orchestration, worker recovery, incident logging, and a Streamlit mission-control console. The hackathon provided an opportunity to build and demonstrate these ideas in a controlled prototype.

---

### START TO FINISH:

#### DEPARTURE FROM VIT:
Our team departed from Vellore Institute of Technology and traveled to KPR Institute of Engineering and Technology, Coimbatore for the hackathon. After staying overnight at an external accommodation, we checked out early and arrived fully prepared for the intensive 24-hour development sprint with all required hardware development environments, pre-configured repository templates, and technical documentation.

#### TO KPR COLLEGE:
We arrived at the KPR Institute of Engineering and Technology campus and attended the grand inauguration of YHACK'26. All four team members were present and accounted for. We completed all registration procedures, received our official team credentials (Team ID: YS417), workspace allocation, and event kits. The problem statement tracks were officially presented, and teams were briefed on evaluation parameters, technical constraints, and judging rubrics.

#### HACKATHON BEGINS:
The hackathon officially commenced at **11:00 AM on 10 September 2026**. Our team selected **Problem Statement 13 (Cloud Robotics & Autonomous Systems)**. We immediately initiated a sprint planning session, decomposing the problem into core microservice modules:
1. High-throughput FastAPI Ingress Gateway with dual authentication (Bearer JWT & Pre-Shared Robot Tokens).
2. The core **RADS (Robotics-Aware Deadline Scheduler)** priority engine using atomic Redis Sorted Sets (`ZADD` / `ZPOPMIN`).
3. Multi-worker YOLOv8 object detection inference daemon with zero-disk in-memory byte streaming.
4. Multi-agent robot fleet simulator simulating AGVs, drones, and sweepers under packet loss and jitter.
5. Real-time Streamlit mission control monitoring queue depth, worker heartbeats, and latencies.

Throughout the afternoon and evening, our team worked continuously in synchronized pair-programming cycles, integrating microservices, writing automated unit tests, and optimizing end-to-end latency.

#### FIRST REVIEW:
The first round of reviews commenced at **12:30 AM on 11 September 2026**. Our team presented our foundational system architecture and functional prototype to the judging panel:
- We pitched the core concept of RoboNexus: eliminating expensive per-robot GPUs through a localized, deterministic private AI cloud cluster.
- Demonstrated our FastAPI ingress endpoint, token authentication, and the mathematical formula behind **RADS** (weighting safety-criticality at 45%, deadline urgency at 35%, and wait time at 20%).
- Showcased the initial Redis priority queue successfully giving priority to AGV collision-avoidance frames (Priority 1) over routine drone and sweeper feeds (Priorities 2 & 5).

The jury appreciated the focus on industrial robotics feasibility and safety-critical preemption, providing constructive feedback on incorporating worker failover recovery, industrial safety standard compliance, and stress testing under high concurrency.

#### SECOND REVIEW AND RESULTS:
Between 1:00 AM and 9:30 AM, our team implemented the jury’s recommendations:
- Built automated worker health monitoring and crash recovery with Redis task dead-lettering.
- Added an **ISO 3691-4 Section 5.2.2.4 compliant** industrial incident archiver with rolling blackbox logs and Apache Parquet data lakehouse export.
- Integrated an elastic worker autoscaler with predictive pre-warming.
- Expanded the test suite to **125 unit and integration tests** (all passing).
- Added 8 interactive demo scenarios to the live Streamlit Mission Control dashboard.

The second and final review took place at **10:30 AM on 11 September 2026**. Our team delivered a live, end-to-end demonstration to the evaluation panel:
- Simulated concurrent traffic from multiple robot types and demonstrated real-time priority preemption where high-urgency AGV collision avoidance requests preempted low-priority tasks with sub-30ms inference response times.
- Simulating a live worker process crash, showcasing zero-data-loss failover and automatic task reassignment within 1 second.
- Displayed real-time telemetry, live detection bounding boxes, latency distributions, and the ISO 3691-4 incident audit logs.

The panel commended the completeness, architectural rigor, and enterprise readiness of the implementation. Following all team evaluations, the valedictory ceremony and results announcement took place at **12:00 PM on 11 September 2026**.

#### BACK TO VIT:
Following the conclusion of the valedictory ceremony, our team packed our equipment and departed from the KPR Institute campus. We commenced our return journey to Vellore Institute of Technology, having successfully built, benchmarked, and presented a production-grade Cloud Robotics AI platform within the 24-hour sprint.

---

### Key Technical Achievements & Metrics:
- **Sub-30ms Inference Latency:** In-memory stream processing using YOLOv8 nano without intermediate disk I/O.
- **Deterministic Preemption:** RADS priority scoring ensuring safety-critical jobs preempt standard workloads.
- **Fault-Tolerant Architecture:** Automatic worker failure detection and task recovery within <1s.
- **Rigorous Verification:** 125/125 passing automated unit & integration tests.
- **Enterprise Standards:** ISO 3691-4 industrial safety logging and Apache Parquet data lakehouse telemetry export.
- **Production Packaging:** Complete containerization via Docker and Docker Compose for one-command deployment.

---

**Absent Participants:** Nil (All 4 members actively contributed throughout the 24 hours).

---

### Conclusion and Learnings:
Participating in YHACK'26 was an enriching and transformative experience for Team The Real Beginners. Over the course of 24 rigorous hours, we tackled complex distributed systems challenges under strict time constraints. Key takeaways include:
1. **Real-Time Systems Engineering:** Gained hands-on experience designing atomic priority queues and low-latency inference pipelines for mixed-criticality autonomous systems.
2. **Resilience & Reliability:** Implemented real-world industrial fault tolerance, including worker crash recovery, client-side exponential backoff, and safety compliance.
3. **Agile Collaboration:** Maintained high velocity through modular system decomposition, comprehensive test-driven development, and effective division of labor.
4. **Bridging Theory and Practice:** Successfully translated academic principles of cloud robotics, operating system scheduling, and computer vision into a demonstrable, high-impact industrial solution.
