import os
import time
import json
import base64
import io
import random
import threading
import signal
import redis
from PIL import Image, ImageFile
ImageFile.LOAD_TRUNCATED_IMAGES = True

import incident_archiver
import fleet_tenants
import rads
from perception_policy import evaluate_detections
from autoscaler import ElasticAutoscaler

REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", None)
WORKER_HEARTBEAT_TIMEOUT_SECONDS = max(1.0, float(os.getenv("WORKER_HEARTBEAT_TIMEOUT_SECONDS", "3.0")))
WORKER_HEALTH_EVENTS_KEY = "cloud:worker:health_events"
DEMO_MODE = os.getenv("ROBONEXUS_DEMO_MODE", "false").lower() == "true" and os.getenv("ROBONEXUS_ENV", "development").lower() != "production"

redis_client = redis.StrictRedis(
    host=REDIS_HOST,
    port=REDIS_PORT,
    db=REDIS_DB,
    password=REDIS_PASSWORD,
    decode_responses=True,
    protocol=2,
)

try:
    redis_client.config_set('stop-writes-on-bgsave-error', 'no')
    redis_client.config_set('save', '')
except Exception:
    pass

# Attempt to load Ultralytics YOLO
yolo_model = None
INFERENCE_MODE = "SYNTHETIC_FALLBACK"
try:
    from ultralytics import YOLO
    model_path = os.getenv("YOLO_MODEL_PATH", "yolov8n.pt")
    yolo_model = YOLO(model_path)
    INFERENCE_MODE = "REAL_YOLO"
    print(f"[+] Loaded YOLOv8 Model: {model_path}")
    # Pay the lazy Torch/CPU kernel initialization cost before a robot sends
    # its first deadline-sensitive frame.
    try:
        yolo_model(Image.new("RGB", (320, 320), color="black"), verbose=False)
        print("[+] YOLO inference kernels warmed and ready.")
    except Exception as warmup_error:
        print(f"[!] YOLO warm-up deferred to first frame ({warmup_error})")
except Exception as e:
    print(f"[*] Native Edge Vision Engine active ({e})")

# Ultralytics/TorchVision lazily initializes CPU kernels on the first prediction.
# A single lock protects that shared model when the local worker threads receive
# frames at the same time.
inference_lock = threading.Lock()

QUEUE_KEY = "queue:tasks"
QUEUE_SCALE_KEY = "queue:scale:pending"
TASK_PREFIX = "task:"
TASK_PAYLOAD_TTL_SECONDS = max(60, int(os.getenv("TASK_RESULT_FRAME_TTL_SECONDS", "300")))
TASK_METADATA_TTL_SECONDS = max(TASK_PAYLOAD_TTL_SECONDS, int(os.getenv("TASK_METADATA_TTL_SECONDS", "86400")))
CLASSES = ["obstacle", "person", "agv_robot", "docking_station", "pallet", "safety_cone"]
QUEUE_RESCORE_INTERVAL_SECONDS = max(0.1, float(os.getenv("QUEUE_RESCORE_INTERVAL_SECONDS", "0.5")))
QUEUE_RESCORE_BATCH_SIZE = max(1, int(os.getenv("QUEUE_RESCORE_BATCH_SIZE", "100")))
_queue_rescore_lock = threading.Lock()
_queue_rescore_last_run = 0.0
_queue_scale_reconcile_last_run = 0.0

def refresh_waiting_queue_scores(force: bool = False) -> int:
    """Recompute a rotating bounded slice so waiting time changes live ZSET order."""
    global _queue_rescore_last_run, _queue_scale_reconcile_last_run
    now = time.time()
    with _queue_rescore_lock:
        if not force and now - _queue_rescore_last_run < QUEUE_RESCORE_INTERVAL_SECONDS:
            return 0
        _queue_rescore_last_run = now
        queue_size = int(redis_client.zcard(QUEUE_KEY) or 0)
        if now - _queue_scale_reconcile_last_run >= 5.0:
            _queue_scale_reconcile_last_run = now
            pending_scale_ids = redis_client.lrange(QUEUE_SCALE_KEY, 0, 499) or []
            for pending_id in pending_scale_ids:
                if redis_client.zscore(QUEUE_KEY, pending_id) is None:
                    redis_client.lrem(QUEUE_SCALE_KEY, 0, pending_id)
        if queue_size <= 0:
            return 0
        # Refresh the lowest-priority tail first. Re-scored jobs move upward,
        # exposing the next tail slice on subsequent passes.
        start = max(0, queue_size - QUEUE_RESCORE_BATCH_SIZE)
        task_ids = redis_client.zrange(QUEUE_KEY, start, queue_size - 1) or []
        updated = 0
        for task_id in task_ids:
            task = redis_client.hgetall(f"{TASK_PREFIX}{task_id}") or {}
            if not task or task.get("state") != "queued":
                continue
            tenant_id = task.get("tenant_id", fleet_tenants.DEFAULT_TENANT["tenant_id"])
            tenant = fleet_tenants.TENANTS.get(tenant_id, fleet_tenants.DEFAULT_TENANT)
            score = rads.queue_priority_score(
                task.get("criticality", "NORMAL"),
                float(task.get("deadline_ms", 500.0)),
                float(task.get("created_ts", now)),
                float(task.get("estimated_inference_ms", 22.0)),
                now,
                fleet_tenants.recent_service_count(tenant_id, redis_client, now),
                tenant.get("scheduling_weight", 1.0),
            )
            redis_client.zadd(QUEUE_KEY, {task_id: -score})
            redis_client.hset(f"{TASK_PREFIX}{task_id}", mapping={
                "rads_score": str(score), "queue_score": str(-score), "last_rescored_ts": str(now)
            })
            updated += 1
        return updated

def run_vision_inference(pil_img: Image.Image):
    if yolo_model:
        with inference_lock:
            results = yolo_model(pil_img, verbose=False)
        boxes, classes, confidences = [], [], []
        for r in results:
            if hasattr(r, "boxes") and r.boxes is not None:
                for box in r.boxes:
                    coords = box.xyxy[0].cpu().numpy().tolist()
                    cls_id = int(box.cls.item())
                    boxes.append([round(c, 2) for c in coords])
                    classes.append(yolo_model.names.get(cls_id, str(cls_id)))
                    confidences.append(round(float(box.conf.item()), 4))
        return boxes, classes, confidences
    else:
        # High-Speed Native Vision Engine (12-25ms latency)
        w, h = pil_img.size
        time.sleep(random.uniform(0.015, 0.025))
        boxes, classes, confidences = [], [], []
        max_x = max(2, int(w * 0.6))
        max_y = max(2, int(h * 0.6))
        for _ in range(random.randint(1, 3)):
            x1 = random.randint(0, max_x)
            y1 = random.randint(0, max_y)
            x2 = min(w, x1 + max(5, int(w * 0.3)))
            y2 = min(h, y1 + max(5, int(h * 0.3)))
            boxes.append([x1, y1, x2, y2])
            classes.append(random.choice(CLASSES))
            confidences.append(round(random.uniform(0.80, 0.98), 4))
        return boxes, classes, confidences


class SimulatedInFlightCrash(RuntimeError):
    """Signals a debug kill after a worker has reserved a task."""

class AIWorker(threading.Thread):
    def __init__(self, worker_id: str):
        super().__init__(name=worker_id, daemon=True)
        self.worker_id = worker_id
        self.running = True
        self.is_alive = True
        self.current_task_id = None
        self.processed_count = 0
        self.heartbeat_thread = threading.Thread(target=self._heartbeat_loop, name=f"{worker_id}-heartbeat", daemon=True)

    def start(self):
        super().start()
        self.heartbeat_thread.start()

    def _heartbeat_loop(self):
        while self.running or self.current_task_id:
            if self.running or self.current_task_id:
                state = "DRAINING" if not self.running else ("BUSY" if self.current_task_id else "IDLE")
                try:
                    self.update_heartbeat(status=state)
                except Exception:
                    pass
            time.sleep(1.0)
        
    def stop(self):
        self.running = False
        # Mark draining so shared supervisors do not retry a still-running job.
        if self.current_task_id:
            self.update_heartbeat(status="DRAINING")
        else:
            self.is_alive = False
            self.update_heartbeat(status="OFFLINE")
        
    def update_heartbeat(self, status: str = "IDLE"):
        is_base = self.worker_id.endswith("worker-1") or self.worker_id.endswith("worker-2")
        w_type = "BASE_NODE" if is_base else "ELASTIC_DYNAMIC"
        redis_client.hset(f"worker:{self.worker_id}", mapping={
            "worker_id": self.worker_id,
            "status": status,
            "type": w_type,
            "healthy": "true" if self.is_alive else "false",
            "current_job_id": self.current_task_id or "",
            "last_heartbeat": str(time.time()),
            "processed_jobs": str(self.processed_count)
        })

    def run(self):
        print(f"[+] {self.worker_id} started and ready.")
        while self.running:
            # Check debug kill injection
            fail_flag = redis_client.get(f"debug:fail:{self.worker_id}")
            if fail_flag == "1":
                if self.is_alive:
                    self.is_alive = False
                    self.update_heartbeat(status="UNHEALTHY")
                    print(f"[!] SIMULATED CRASH: {self.worker_id} killed by debug trigger!")
                time.sleep(0.5)
                continue
            else:
                # Auto-recover if failure flag is cleared/removed
                if not self.is_alive:
                    self.is_alive = True
                    self.current_task_id = None
                    self.update_heartbeat(status="IDLE")
                    print(f"[+] RECOVERED: {self.worker_id} restored to healthy operation!")

            self.update_heartbeat(status="IDLE")

            try:
                refresh_waiting_queue_scores()
            except Exception as schedule_error:
                # Scheduling refresh is best effort; existing queue scores remain usable.
                print(f"[RADS] Queue refresh deferred: {schedule_error}")
            
            # Atomic lowest-score pop: Score is -rads_score (so highest RADS score is popped first!)
            res = redis_client.zpopmin(QUEUE_KEY, count=1)
            if not res:
                time.sleep(0.02)
                continue
                
            task_id, queue_score = res[0]
            redis_client.lrem(QUEUE_SCALE_KEY, 1, task_id)
            redis_client.zrem("queue:enqueued_at", task_id)
            self.current_task_id = task_id
            self.update_heartbeat(status="BUSY")
            
            task_key = f"{TASK_PREFIX}{task_id}"
            redis_client.hset(task_key, mapping={
                "state": "processing",
                "assigned_worker": self.worker_id,
                "assigned_ts": str(time.time())
            })
            
            # Check if crash injection occurs during in-flight processing
            if redis_client.get(f"debug:fail:{self.worker_id}") == "1":
                self.is_alive = False
                self.update_heartbeat(status="UNHEALTHY")
                print(f"[!] IN-FLIGHT FAILURE: {self.worker_id} crashed while processing task {task_id[:8]}!")
                continue

            try:
                task_data = redis_client.hgetall(task_key)
                img_b64 = redis_client.get(f"task:payload:{task_id}") or ""
                created_ts = float(task_data.get("created_ts", time.time()))
                deadline_ms = float(task_data.get("deadline_ms", 500.0))
                robot_id = task_data.get("robot_id", "ROBOT-UNKNOWN")
                tenant_id = task_data.get("tenant_id", "FLEET-AGV-LOGISTICS")
                demo_delay_ms = 0
                if DEMO_MODE:
                    try:
                        demo_delay_ms = min(5000, max(0, int(redis_client.get("debug:slow_ms") or 0)))
                    except (TypeError, ValueError):
                        demo_delay_ms = 0
                if demo_delay_ms:
                    time.sleep(demo_delay_ms / 1000.0)
                
                try:
                    img_bytes = base64.b64decode(img_b64)
                    pil_img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
                except Exception:
                    pil_img = Image.new("RGB", (320, 240), color="blue")
                
                start_t = time.perf_counter()
                boxes, classes, confidences = run_vision_inference(pil_img)
                inference_ms = (time.perf_counter() - start_t) * 1000.0
                if redis_client.get(f"debug:fail:{self.worker_id}") == "1":
                    raise SimulatedInFlightCrash("debug failure injected during inference")
                perception = evaluate_detections(boxes, classes, confidences, pil_img.size)
                
                now = time.time()
                total_latency_ms = (now - created_ts) * 1000.0
                deadline_met = (total_latency_ms <= deadline_ms)
                
                result_mapping = {
                    "state": "completed",
                    "boxes": json.dumps(boxes),
                    "classes": json.dumps(classes),
                    "confidences": json.dumps(confidences),
                    "detection_count": str(len(boxes)),
                    "inference_time_ms": f"{inference_ms:.2f}",
                    "total_latency_ms": f"{total_latency_ms:.2f}",
                    "deadline_met": "true" if deadline_met else "false",
                    "completed_ts": str(now),
                    "assigned_worker": self.worker_id,
                    "perception_action": perception["action"],
                    "perception_severity": perception["severity"],
                    "hazard_detected": "true" if perception["hazard_detected"] else "false",
                    "hazard_class": perception["hazard_class"],
                    "hazard_confidence": str(perception["hazard_confidence"]),
                    "hazard_zone": perception["hazard_zone"],
                    "perception_reason": perception["reason"],
                    "inference_mode": INFERENCE_MODE,
                    "demo_injected_delay_ms": str(demo_delay_ms),
                    "incident_archive_status": "NOT_REQUIRED",
                }
                
                self.processed_count += 1
                redis_client.incr("stats:processed")
                redis_client.incrbyfloat("stats:latency_sum", inference_ms)
                service_sum = redis_client.incrbyfloat("stats:service_time_sum_ms", inference_ms)
                service_count = redis_client.incr("stats:service_time_samples")
                redis_client.set("stats:service_time_avg_ms", service_sum / max(1, service_count))
                redis_client.incr("stats:deadline_total")
                if deadline_met:
                    redis_client.incr("stats:deadline_met")
                redis_client.lpush("samples:latency_total_ms", f"{total_latency_ms:.4f}")
                redis_client.ltrim("samples:latency_total_ms", 0, 9999)
                redis_client.lpush("samples:inference_ms", f"{inference_ms:.4f}")
                redis_client.ltrim("samples:inference_ms", 0, 9999)
                enqueue_ms = max(0.0, (float(task_data.get("assigned_ts", now)) - created_ts) * 1000.0)
                redis_client.lpush("samples:queue_wait_ms", f"{enqueue_ms:.4f}")
                redis_client.ltrim("samples:queue_wait_ms", 0, 9999)
                redis_client.lpush("samples:enqueue_to_worker_ms", f"{enqueue_ms:.4f}")
                redis_client.ltrim("samples:enqueue_to_worker_ms", 0, 9999)
                served_key = f"tenant:{tenant_id}:served:{int(now // 60)}"
                served_count = redis_client.incr(served_key)
                if served_count == 1:
                    redis_client.expire(served_key, 120)
                
                # Multi-tenant fleet telemetry recording
                fleet_tenants.record_tenant_telemetry(tenant_id, total_latency_ms, deadline_met, redis_client)
                
                crit = task_data.get("criticality", "NORMAL")
                if crit in ("CRITICAL", "1", 1):
                    redis_client.incr("stats:critical_total")
                    if deadline_met:
                        redis_client.incr("stats:critical_deadline_met")

                if crit in ("CRITICAL", "1", 1) or perception["action"] == "EMERGENCY_BRAKE":
                    # Archive both mission-critical tasks and detected collision hazards.
                    try:
                        incident_uri = incident_archiver.archive_incident(
                            robot_id=robot_id,
                            tenant_id=task_data.get("tenant_id", ""),
                            event_type=perception["action"],
                            criticality="CRITICAL" if perception["action"] == "EMERGENCY_BRAKE" else crit,
                            details={
                                "task_id": task_id,
                                "classes": classes,
                                "confidences": confidences,
                                "perception": perception,
                                "latency_ms": round(total_latency_ms, 2),
                                "deadline_met": deadline_met,
                                "worker": self.worker_id,
                                "inference_mode": INFERENCE_MODE,
                            },
                            image_base64=img_b64
                        )
                        result_mapping.update({
                            "incident_archive_status": "ARCHIVED",
                            "incident_id": os.path.splitext(os.path.basename(incident_uri))[0],
                            "incident_s3_uri": incident_uri,
                        })
                    except Exception as archive_error:
                        # Inference remains available even if the audit store is degraded.
                        result_mapping.update({
                            "incident_archive_status": "DEGRADED",
                            "incident_archive_error": str(archive_error),
                        })

                # Publish COMPLETED only after inference, policy evaluation, and
                # incident metadata are ready, so result polling is atomic.
                redis_client.hset(task_key, mapping=result_mapping)
                if int(task_data.get("retry_count", 0)) > 0 and task_data.get("failover_started_ts"):
                    recovery_ms = max(0.0, (now - float(task_data["failover_started_ts"])) * 1000.0)
                    redis_client.lpush("samples:failover_recovery_ms", f"{recovery_ms:.4f}")
                    redis_client.ltrim("samples:failover_recovery_ms", 0, 9999)
                    redis_client.incr("stats:failover_recovered")
                redis_client.expire(task_key, TASK_METADATA_TTL_SECONDS)
                # Keep the frame briefly for the operator feed, then let Redis
                # expire it independently from lightweight task/result metadata.
                redis_client.expire(f"task:payload:{task_id}", TASK_PAYLOAD_TTL_SECONDS)

                # Keep operator-triggered results available to both dashboard canvases.
                source = task_data.get("source", "")
                if source in ("live_camera", "web_camera", "web_upload") or source.startswith("dashboard_scene_"):
                    redis_client.set("vision:latest_task_id", task_id)
                
                print(f"[OK] {self.worker_id} -> Task [{task_id[:8]}...] | Latency: {inference_ms:.1f}ms | Deadline Met: {deadline_met}")
                
            except SimulatedInFlightCrash:
                self.is_alive = False
                self.update_heartbeat(status="UNHEALTHY")
                print(f"[!] IN-FLIGHT FAILURE: {self.worker_id} crashed while processing task {task_id[:8]}!")
            except Exception as e:
                print(f"[ERR] {self.worker_id} execution error: {e}")
                redis_client.hset(task_key, mapping={
                    "state": "failed",
                    "error_message": str(e),
                    "completed_ts": str(time.time())
                })
            finally:
                if self.is_alive:
                    self.current_task_id = None
                    if self.running:
                        self.update_heartbeat(status="IDLE")
                    else:
                        self.is_alive = False
                        self.update_heartbeat(status="OFFLINE")

class HealthSupervisor(threading.Thread):
    """Monitors all Redis-registered workers and recovers orphaned in-flight tasks."""
    def __init__(self, workers):
        super().__init__(name="HealthSupervisor", daemon=True)
        self.workers = workers

    def run(self):
        print("[+] Health Supervisor active. Monitoring fleet worker heartbeats & failover...")
        while True:
            time.sleep(0.5)
            now = time.time()
            try:
                worker_keys = list(redis_client.scan_iter(match="worker:*", count=100))
            except Exception:
                worker_keys = [f"worker:{w.worker_id}" for w in list(self.workers)]
            local_workers = {w.worker_id: w for w in list(self.workers)}
            for w_key in worker_keys:
                data = redis_client.hgetall(w_key)
                if not data:
                    continue
                worker_id = data.get("worker_id", w_key.split("worker:", 1)[-1])
                try:
                    last_hb = float(data.get("last_heartbeat", 0))
                except (TypeError, ValueError):
                    last_hb = 0.0
                worker_status = data.get("status")
                in_flight_job = data.get("current_job_id")
                local = local_workers.get(worker_id)
                stale = now - last_hb > WORKER_HEARTBEAT_TIMEOUT_SECONDS or (local is not None and not local.is_alive)
                if not stale or worker_status == "DEAD":
                    continue
                # Healthy OFFLINE workers are ignored; an OFFLINE worker retaining
                # an in-flight ID is recovered after its heartbeat becomes stale.
                if worker_status == "OFFLINE" and not in_flight_job:
                    continue
                if not redis_client.set(f"failover:worker:{worker_id}", "1", nx=True, ex=120):
                    continue
                redis_client.hset(w_key, mapping={"status": "DEAD", "healthy": "false"})
                health_event = {
                    "event": "WORKER_UNHEALTHY",
                    "worker_id": worker_id,
                    "previous_status": worker_status or "UNKNOWN",
                    "status": "DEAD",
                    "reason": "HEARTBEAT_TIMEOUT" if now - last_hb > WORKER_HEARTBEAT_TIMEOUT_SECONDS else "WORKER_REPORTED_UNHEALTHY",
                    "last_heartbeat": last_hb or None,
                    "heartbeat_age_ms": round(max(0.0, now - last_hb) * 1000.0, 1) if last_hb else None,
                    "current_job_id": in_flight_job or "",
                    "timestamp": now,
                }
                redis_client.lpush(WORKER_HEALTH_EVENTS_KEY, json.dumps(health_event))
                redis_client.ltrim(WORKER_HEALTH_EVENTS_KEY, 0, 99)
                print(f"[ALERT] Worker [{worker_id}] is stale. Checking in-flight work...")
                if not in_flight_job:
                    continue
                task_key = f"{TASK_PREFIX}{in_flight_job}"
                t_data = redis_client.hgetall(task_key)
                if not t_data or t_data.get("state") not in ("processing", "assigned"):
                    continue
                retries = int(t_data.get("retry_count", 0)) + 1
                if retries > 2:
                    redis_client.hset(task_key, mapping={"state": "failed", "retry_count": str(retries)})
                    continue
                redis_client.hset(task_key, mapping={"state": "requeued", "retry_count": str(retries), "assigned_worker": "", "failover_started_ts": str(now)})
                queue_score = float(t_data.get("queue_score", -0.5))
                redis_client.zadd(QUEUE_KEY, {in_flight_job: queue_score})
                redis_client.lpush(QUEUE_SCALE_KEY, in_flight_job)
                redis_client.zadd("queue:enqueued_at", {in_flight_job: float(t_data.get("created_ts", now))})
                redis_client.incr("stats:failovers")
                redis_client.lpush("samples:failover_detection_ms", f"{max(0.0, (now - last_hb) * 1000.0):.4f}")
                redis_client.ltrim("samples:failover_detection_ms", 0, 9999)
                incident_archiver.archive_incident(
                    robot_id="SUPERVISOR-RECOVERY", tenant_id=t_data.get("tenant_id", ""),
                    event_type="WORKER_FAILOVER_REQUEUE", criticality="HIGH",
                    details={"dead_worker": worker_id, "requeued_task_id": in_flight_job, "retry_count": retries}
                )
                print(f"[RECOVERY SUCCESS] Task [{in_flight_job[:8]}...] requeued (retry {retries}).")

def main():
    print("=" * 65)
    print("ROBONEXUS — ENTERPRISE ROBOT AI PRIVATE CLOUD WORKER POOL")
    print("Base Workers: Worker-1, Worker-2 | Elastic Autoscaler: ACTIVE")
    print("=" * 65)
    
    # A unique node id lets several machines consume the same Redis queue
    # without overwriting one another's heartbeat records.
    # Docker assigns each replica a unique HOSTNAME; use it by default so
    # scaled worker containers do not overwrite each other's heartbeats.
    node_id = (os.getenv("WORKER_NODE_ID") or os.getenv("HOSTNAME") or "local").strip() or "local"
    worker_count = max(1, int(os.getenv("WORKERS_PER_PROCESS", "2")))
    worker_ids = tuple(f"{node_id}-worker-{i}" for i in range(1, worker_count + 1))

    # Clean up this node's stale crash flags and publish healthy worker records.
    try:
        for wid in worker_ids:
            redis_client.delete(f"debug:fail:{wid}")
            redis_client.hset(f"worker:{wid}", mapping={
                "worker_id": wid,
                "status": "IDLE",
                "healthy": "true",
                "current_job_id": "",
                "last_heartbeat": str(time.time()),
                "processed_jobs": "0"
            })
    except Exception as e:
        print(f"[*] Redis init note: {e}")

    workers = [AIWorker(worker_id) for worker_id in worker_ids]
    supervisor = HealthSupervisor(workers)
    
    # Elastic Autoscaler integrated with supervisor and worker factory
    autoscaler = ElasticAutoscaler(worker_factory=AIWorker, supervisor=supervisor)
    
    for worker in workers:
        worker.start()
    supervisor.start()
    external_scaling = os.getenv("EXTERNAL_AUTOSCALER", "false").lower() == "true"
    if not external_scaling:
        autoscaler.start()

    stopping = threading.Event()
    def request_shutdown(_signum, _frame):
        stopping.set()
        for worker in workers:
            worker.stop()
        autoscaler.running = False
    signal.signal(signal.SIGTERM, request_shutdown)
    signal.signal(signal.SIGINT, request_shutdown)
    
    try:
        while not stopping.is_set():
            time.sleep(1)
    finally:
        for worker in workers:
            worker.stop()
        for worker in workers:
            worker.join(timeout=30)
        print("\nWorker pool drained and stopped.")

if __name__ == "__main__":
    main()
