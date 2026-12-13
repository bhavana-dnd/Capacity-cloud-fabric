# RoboNexus cloud scale and novelty plan

## Honest current position

The Windows demo is a single-host private AI platform prototype. It has a FastAPI gateway, Redis-compatible queue, workers, simulator, and dashboards. In the described run, the queue is in-memory and inference uses a synthetic fallback. It is not yet a highly available or production private cloud.

## Payload retention update

New requests store image data at `task:payload:<id>` instead of in the task metadata hash. Workers fetch the separate payload to run inference. Completed payloads are retained for a short dashboard window; task metadata/results expire later. Defaults are 900 seconds for queued payloads, 300 seconds for completed frames, and 86,400 seconds for metadata. Configure `TASK_PAYLOAD_TTL_SECONDS`, `TASK_RESULT_FRAME_TTL_SECONDS`, and `TASK_METADATA_TTL_SECONDS` to tune these windows. The web and Streamlit feeds request the payload only for a completed frame they display. Incident packets may still persist an image on disk when an incident is archived; that requires a separate retention policy.

## Queue fairness and aging update

RADS now has a live queue scoring helper with capped tenant pressure and linear age-overflow boost. Workers periodically rescore a rotating bounded slice of queued task IDs and update their sorted-set scores; this lets waiting age affect work already in the queue without a full queue scan per request. Completed work is counted in expiring minute buckets. Default tenant scheduling weights are 4:2:1 for AGV, drone, and sweeper tiers. Tune the refresh cadence and slice with `QUEUE_RESCORE_INTERVAL_SECONDS` and `QUEUE_RESCORE_BATCH_SIZE`. This is a prototype fairness heuristic, not strict weighted-fair queuing; very large backlogs may wait several refresh cycles for a rescore.

## Autoscaling and recovery update

The local autoscaler now scales on oldest queued wait age and predicted wait (`queue_depth * measured_average_service_time / worker_count`) rather than queue depth alone. Workers record measured service time and maintain an enqueue timestamp index. KEDA's native Redis scaler reads a list, whereas the actual priority queue is a sorted set; gateway/worker code maintains `queue:scale:pending` as a reconciled scaling mirror while workers continue selecting work from `queue:tasks`. The Kubernetes worker deployment disables its in-process autoscaler and uses unique pod-derived worker IDs so KEDA owns replica scaling. Worker shutdown drains in-flight work, and supervisors scan shared worker heartbeats to recover stale in-flight tasks. Kubernetes now has Redis AOF + PVC, gateway and worker probes, and a scale-down stabilization window. KEDA currently scales from pending count because its built-in Redis list scaler cannot directly consume the sorted-set age/service-time signals; the local process autoscaler uses those measured signals. Redis remains a single replica, so the PVC provides restart persistence, not high availability.

## Measured benchmark update

The benchmark endpoint now reads bounded runtime samples for end-to-end latency, inference time, queue wait, failover detection, and successful failover recovery, and calculates p50/p95/p99 from those samples. Deadline success is reported as observed completed requests meeting their declared deadlines. Tenant throughput shares are reported beside the configured weighted target shares. No-data values remain null/"No samples yet"; FIFO gains are omitted until a controlled FIFO workload replay is recorded. Sample lists retain at most 10,000 recent values per metric.

## Documentation alignment update

The README and operator UI now identify the running ingress as REST-only, distinguish YOLO from synthetic fallback, report no-data states without invented figures, and label Failure-Witness results as simulator-specific. ISO/ASIL compliance and hard safety guarantees are explicitly not claimed. Architecture documents that describe gRPC, certification, physical robots, or performance targets are marked as aspirational or historical; confirm deployment evidence before reusing those statements externally.

## Mission-control dashboard update

The Streamlit console now shows gateway/Redis/worker health, the latest observed inference mode, current workers, robots seen in the last five minutes, queue depth, and observed deadline compliance. Robot presence is a recent-request proxy; the simulator does not yet send robot heartbeats. Worker, fleet, and reset data use the gateway's cloud-status, tenant, and system-reset interfaces where available, with local Redis reads retained for demo-only data that has no fleet-wide API. In production, set `DASHBOARD_API_TOKEN` to a provisioned operator credential. Rate-limit violations are counted in short-lived per-fleet minute buckets. The incident panel reports the local filesystem archive; its S3 URI is a logical reference and does not mean the record was uploaded to MinIO.

## Worker health monitoring update

Workers publish heartbeat timestamps and health state. The supervisor uses `WORKER_HEARTBEAT_TIMEOUT_SECONDS` (default 3 seconds, minimum 1 second) to mark stale workers unhealthy; the gateway uses the same timeout when calculating cloud and health status. A worker health transition is recorded in the bounded Redis list `cloud:worker:health_events` and exposed by `/api/v1/cloud/status` and `/health`; Streamlit shows the recent events with worker state. `/health` now reports degraded status and zero healthy workers when Redis is unavailable instead of failing while reading worker records. In the Windows demo, these events are held in fakeredis memory and disappear when that server restarts.

## Demo-only chaos controls

Failure injection, queue surge, slow processing, simulated priority escalation, edge fallback, and demo reset require `ROBONEXUS_DEMO_MODE=true`. The server and worker additionally refuse demo mode when `ROBONEXUS_ENV=production`. Set the variable before starting **all** local processes so the gateway, workers, and dashboard agree. When the variable is absent or false, chaos endpoints return 404 and the related dashboard controls remain hidden.

The worker-failure control sets a short-lived failure flag; the worker stops accepting work and the real heartbeat supervisor detects its unhealthy state. It does not terminate the Windows Python process or write a fake `DEAD` state. Slow-processing delay is bounded to 5 seconds and expires after 60 seconds. Critical AGV and unauthorized sweeper requests use the normal inference API. Demo reset removes only tasks tagged with a `demo_chaos` source, clears demo failure/delay state, preserves in-flight demo tasks, and leaves shared tasks, shared audit history, and global metrics intact.

Local demo sequence:

1. In PowerShell, run `$env:ROBONEXUS_DEMO_MODE = "true"` before launching the gateway, workers, and Streamlit dashboard; restart already-running processes so they inherit it.
2. In the Streamlit sidebar's **DEMO Chaos Controls**, apply a 500 ms worker delay and submit a critical AGV task with a 100 ms deadline. Confirm the observed deadline outcome in the execution panel.
3. Generate a queue surge, select a worker, confirm the failure injection, and watch its health transition and any in-flight task recovery in the worker/event panels.
4. Run the sweeper escalation control; it should show the normal API's HTTP 403 response.
5. Restore failed workers, then use the confirmed **DEMO: Reset demo state** control to remove only demo-tagged requests and temporary controls.

This demonstrates the local worker-thread failure path and supervisor recovery. A hard Windows process termination remains a separate test and requires restarting that worker process externally.

## Implemented in this change

- Added a production mode that requires configured robot credentials and removes the empty-token development bypass.
- Removed API startup commands that disabled Redis persistence or deleted shared debug keys.
- Bound tenant identity to the authenticated credential; a caller cannot use a tenant header to change quota identity.
- Restricted browser origins to an explicit allowlist (local dashboard origins by default).
- Made tenant quotas fail closed in production when Redis is unavailable; development keeps its demo fallback.
- JWT bearer credentials now pass through credential lookup, revocation, tenant binding, and audit checks. Production control-plane routes require an operator/admin role from the provisioned credential record.
- Protected reset, traffic control, scaling/debug, export, fleet-wide metrics/status, mission controls, and Failure-Witness administration. Perception feeds and incident reads are authenticated and tenant-filtered; new archived incidents carry a tenant ID.

Production must set `ROBONEXUS_ENV=production`, `ROBOT_TOKENS` to provisioned credential IDs, `ROBOT_CREDENTIALS_JSON` to tenant/robot bindings, and `ROBONEXUS_ALLOWED_ORIGINS` to actual dashboard origins. Operator records need `"role":"operator"` or `"admin"`. A JWT `sub` or `credential_id` must match a provisioned credential ID; the JWT role claim is ignored. Use a strong `JWT_SECRET` and TLS or mTLS termination. Identity remains configuration-backed rather than a full credential management service.

## Cloud evolution in stages

1. **Private single-site cluster:** run separate gateway and worker deployments, durable Redis with AOF and backups, persistent object storage for large artifacts, TLS ingress, secrets management, and health/readiness probes. Keep the robot control safety loop onboard.
2. **Multi-tenant service:** provision tenant and robot credentials centrally, use per-tenant queue partitions or fair scheduling, enforce quotas atomically, scope result reads by tenant, audit access, and define retention/deletion policy.
3. **Scale-out:** use queue age and estimated service time (not queue length alone) to scale workers; enforce per-model worker pools and GPU/CPU resource limits; add idempotent task IDs, bounded retries, dead-letter handling, and back-pressure.
4. **Availability and observability:** deploy gateway replicas behind a load balancer, use highly available state/storage, define SLOs, export metrics/traces/logs, and test worker, broker, gateway, and network failure recovery.
5. **Evidence:** benchmark real models and realistic image sizes; report p50/p95/p99 end-to-end latency, deadline success, throughput, fairness, recovery time, and cost per completed request under reproducible loads.

Kubernetes is an optional deployment target, not the definition of private cloud. The existing Kubernetes manifest is a starting point only: its Redis pod is single-instance and disables persistence, credentials/TLS are not wired, and its scaler trigger should be validated against the actual sorted-set queue semantics before relying on it.

## Candidate research contribution (not a patentability conclusion)

The most focused candidate is **mission-conditioned causal failure-witness allocation**: perturb a mission context, compare triggered and counterfactual executions, record the causal trace/dependencies behind validated unsafe outcomes, update pairwise exposure, and use exposure plus capability/health constraints when choosing a backup robot. A stronger implementation would connect online incidents to versioned controller/model/dependency fingerprints, weight evidence by confidence and recency, and abstain when evidence is sparse rather than claiming zero risk.

The current prototype's deterministic simulator and weighted Jaccard overlap are insufficient to support a general safety guarantee or a broad novelty claim. Before public patent claims, document a precise technical mechanism, run reproducible tests with multiple controller implementations and real/simulated trace sources, compare against published papers and patent claims, and obtain jurisdiction-specific advice from a patent professional. Patentability depends on the claimed invention and prior art, not the project label.

## Trade-offs

- Durable queues and replicated storage improve recovery but add latency, operational work, and cost.
- Strict production authentication and quotas improve isolation but make local setup less convenient and may reject traffic during control-plane outages.
- Fair per-tenant scheduling improves isolation but can reduce peak throughput for a single fleet.
- More predictive scaling can lower queue delay but risks over-provisioning; measured queue age/service time is a better signal than a fixed queue-depth threshold.
- Failure diversity can improve backup selection only when the evidence reflects real deployed software and operating conditions; stale or sparse evidence should trigger conservative fallback.
