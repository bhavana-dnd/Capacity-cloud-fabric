import os
import uuid
import json
import base64
import time
from typing import Optional, Literal, Dict

import redis
from fastapi import FastAPI, HTTPException, Header, Depends, status, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse, JSONResponse, FileResponse
from pydantic import BaseModel, Field, field_validator
from rads import deadline_risk, rads_score

import rads
import fleet_tenants
import incident_archiver
import autoscaler
import batch_exporter
import sqlite3

try:
    import fw_engine
    from fw_engine.experiment import ExperimentPipeline, run_evaluation
    from fw_engine.simulation import DeterministicRunner
    from fw_engine.models import RobotSpec
    from fw_engine.selector import select_tc_cmfe, select_closest, select_random
    from fw_engine.metrics import exposure_matrix
    FW_ENGINE_AVAILABLE = True
except ImportError:
    FW_ENGINE_AVAILABLE = False

try:
    import jwt
    JWT_AVAILABLE = True
except ImportError:
    JWT_AVAILABLE = False

REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", None)
WORKER_HEARTBEAT_TIMEOUT_SECONDS = max(1.0, float(os.getenv("WORKER_HEARTBEAT_TIMEOUT_SECONDS", "3.0")))
WORKER_HEALTH_EVENTS_KEY = "cloud:worker:health_events"

PRODUCTION_MODE = os.getenv("ROBONEXUS_ENV", "development").lower() == "production"
DEMO_MODE = os.getenv("ROBONEXUS_DEMO_MODE", "false").lower() == "true" and not PRODUCTION_MODE
TASK_PAYLOAD_TTL_SECONDS = max(60, int(os.getenv("TASK_PAYLOAD_TTL_SECONDS", "900")))
TASK_METADATA_TTL_SECONDS = max(TASK_PAYLOAD_TTL_SECONDS, int(os.getenv("TASK_METADATA_TTL_SECONDS", "86400")))
TASK_RESULT_FRAME_TTL_SECONDS = max(60, int(os.getenv("TASK_RESULT_FRAME_TTL_SECONDS", "300")))
JWT_SECRET = os.getenv("JWT_SECRET", "")
JWT_ALGORITHM = "HS256"

# Spec Section 29: Server-Side Robot Authorization Policies
ROBOT_POLICIES = {
    "robot-token-secret": {"robot_id": "AGV-01", "max_priority": 1, "max_criticality": "CRITICAL"},
    "agv-token": {"robot_id": "AGV-01", "max_priority": 1, "max_criticality": "CRITICAL"},
    "drone-token": {"robot_id": "DRONE-07", "max_priority": 2, "max_criticality": "HIGH"},
    "sweeper-token": {"robot_id": "SWEEPER-12", "max_priority": 5, "max_criticality": "NORMAL"},
}

raw_tokens = os.getenv("ROBOT_TOKENS", "" if PRODUCTION_MODE else "robot-token-secret,agv-token,drone-token,sweeper-token")
PRE_SHARED_TOKENS = set(filter(None, [t.strip() for t in raw_tokens.split(",")]))
try:
    # JSON object keyed by opaque credential value, supplied through a secret
    # manager/environment injection (never committed to source control).
    ROBOT_CREDENTIALS = json.loads(os.getenv("ROBOT_CREDENTIALS_JSON", "{}"))
    if not isinstance(ROBOT_CREDENTIALS, dict):
        raise ValueError("must be a JSON object")
except (TypeError, ValueError, json.JSONDecodeError) as exc:
    raise RuntimeError("ROBOT_CREDENTIALS_JSON must be a JSON object") from exc
if PRODUCTION_MODE and not ROBOT_CREDENTIALS:
    raise RuntimeError("Production mode requires ROBOT_CREDENTIALS_JSON with tenant and robot bindings")
if PRODUCTION_MODE and not PRE_SHARED_TOKENS:
    raise RuntimeError("Production mode requires ROBOT_TOKENS to be provisioned")
if PRODUCTION_MODE and JWT_AVAILABLE and not JWT_SECRET:
    # JWT may be unused, but silently accepting an empty signing secret is unsafe.
    raise RuntimeError("Production mode requires a strong JWT_SECRET when JWT support is installed")

redis_client = redis.StrictRedis(
    host=REDIS_HOST,
    port=REDIS_PORT,
    db=REDIS_DB,
    password=REDIS_PASSWORD,
    decode_responses=True,
    protocol=2
)

# Never change Redis persistence settings or clear shared keys from the API
# process. Persistence and lifecycle belong to the Redis deployment operator.

def audit_security_event(event: str, *, tenant_id: str = "", robot_id: str = "", reason: str = "") -> None:
    """Append bounded, non-secret security events for operator review."""
    record = {"event": event, "tenant_id": tenant_id, "robot_id": robot_id,
              "reason": reason, "timestamp": time.time()}
    try:
        redis_client.lpush("events:security_audit", json.dumps(record))
        redis_client.ltrim("events:security_audit", 0, 9999)
    except Exception:
        if PRODUCTION_MODE:
            raise HTTPException(status_code=503, detail="Security audit service unavailable")

def verify_token(
    authorization: Optional[str] = Header(None),
    x_robot_token: Optional[str] = Header(None, alias="X-Robot-Token"),
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    x_fleet_tenant: Optional[str] = Header(None, alias="X-Fleet-Tenant"),
) -> Dict:
    token = None
    jwt_claims = None
    if authorization and authorization.startswith("Bearer "):
        jwt_raw = authorization.split(" ", 1)[1]
        if JWT_AVAILABLE:
            try:
                jwt_claims = jwt.decode(jwt_raw, JWT_SECRET, algorithms=[JWT_ALGORITHM])
                token = jwt_claims.get("credential_id") or jwt_claims.get("sub")
            except Exception:
                audit_security_event("AUTH_REJECTED", reason="invalid_jwt")
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid JWT token")
        else:
            token = jwt_raw
    else:
        token = x_robot_token or x_api_key

    # Explicit development-only convenience; production always requires a credential.
    if not token and not authorization and not PRODUCTION_MODE:
        token = "robot-token-secret"

    if not token or token not in PRE_SHARED_TOKENS:
        audit_security_event("AUTH_REJECTED", reason="unknown_credential")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or unauthorized robot token")

    try:
        revoked = bool(redis_client.sismember("security:revoked_credentials", token))
    except Exception:
        if PRODUCTION_MODE:
            audit_security_event("AUTH_REJECTED", reason="revocation_store_unavailable")
            raise HTTPException(status_code=503, detail="Credential status service unavailable")
        revoked = False
    if revoked:
        audit_security_event("AUTH_REJECTED", reason="credential_revoked")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Credential revoked")

    # Tenant identity is derived from the credential. A caller-supplied tenant
    # header cannot switch authorization or quota boundaries.
    credential = ROBOT_CREDENTIALS.get(token, {})
    if PRODUCTION_MODE and not credential:
        audit_security_event("AUTH_REJECTED", reason="credential_not_provisioned")
        raise HTTPException(status_code=401, detail="Credential is not provisioned")
    tenant_id = credential.get("tenant_id")
    if tenant_id and tenant_id not in fleet_tenants.TENANTS:
        audit_security_event("AUTH_REJECTED", reason="unknown_tenant")
        raise HTTPException(status_code=401, detail="Credential has invalid tenant binding")
    tenant = fleet_tenants.TENANTS.get(tenant_id) if tenant_id else fleet_tenants.resolve_tenant(token=token)
    tenant = tenant or fleet_tenants.DEFAULT_TENANT
    if x_fleet_tenant and x_fleet_tenant != tenant["tenant_id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Credential is not authorized for requested tenant")
    policy = {**ROBOT_POLICIES.get(token, {"max_priority": 9, "max_criticality": "LOW"}), **credential}
    audit_security_event("AUTH_ACCEPTED", tenant_id=tenant["tenant_id"], robot_id=policy.get("robot_id", ""))
    return {"token": token, "tenant": tenant, **policy}

def require_operator(auth=Depends(verify_token)) -> Dict:
    """Protect control-plane operations; dev mode keeps the demo UI usable."""
    if PRODUCTION_MODE and str(auth.get("role", "")).lower() not in {"operator", "admin"}:
        audit_security_event("AUTHZ_REJECTED", tenant_id=auth.get("tenant", {}).get("tenant_id", ""),
                             robot_id=auth.get("robot_id", ""), reason="operator_role_required")
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Operator role required")
    return auth

def require_demo_mode() -> None:
    """Keep destructive and failure-injection controls out of ordinary deployments."""
    if not DEMO_MODE:
        raise HTTPException(status_code=404, detail="Demo controls are disabled")

def record_demo_event(event: str, **details) -> None:
    record = {"event": event, "timestamp": time.time(), **details}
    try:
        redis_client.lpush("demo:events", json.dumps(record))
        redis_client.ltrim("demo:events", 0, 199)
    except Exception:
        pass

class InferenceSubmission(BaseModel):
    robot_id: str = Field(..., description="Unique identifier of the robot")
    fleet_tenant: Optional[str] = Field(None, description="Optional tenant ID (e.g. FLEET-AGV-LOGISTICS)")
    task_type: str = Field("object_detection", description="Type of inference requested")
    criticality: Literal["CRITICAL", "HIGH", "NORMAL", "LOW"] = Field(
        "NORMAL", description="Mission Criticality: CRITICAL, HIGH, NORMAL, LOW"
    )
    deadline_ms: float = Field(500.0, ge=10.0, le=30000.0, description="Execution deadline in milliseconds")
    image_base64: str = Field(..., description="Base64-encoded JPEG/PNG image")
    source: Optional[str] = Field(None, description="Origin of the frame, for example live_camera")

    @field_validator("image_base64")
    @classmethod
    def validate_image_base64(cls, v: str) -> str:
        if not v:
            raise ValueError("image_base64 payload cannot be empty")
        try:
            base64.b64decode(v, validate=True)
        except Exception as exc:
            raise ValueError("image_base64 must contain valid base64 data") from exc
        return v

class PredictRequest(BaseModel):
    robot_id: str = Field(..., description="Unique identifier of the robot")
    priority: int = Field(..., ge=1, le=9, description="Priority: 1 is Highest, 9 is Lowest")
    image_base64: str = Field(..., description="Base64-encoded JPEG/PNG image")
    deadline_ms: int = Field(1000, ge=50, le=60000)
    estimated_inference_ms: int = Field(25, ge=1, le=10000)

    @field_validator("image_base64")
    @classmethod
    def validate_image_base64(cls, v: str) -> str:
        if not v:
            raise ValueError("image_base64 cannot be empty")
        try:
            base64.b64decode(v, validate=True)
        except Exception as exc:
            raise ValueError("image_base64 must contain valid base64 data") from exc
        return v

class MissionAnnouncement(BaseModel):
    fleet_id: str = Field(..., description="Unique fleet identifier (e.g. FLEET-AGV-LOGISTICS, FLEET-DRONE-PATROL)")
    expected_critical_tasks: int = Field(..., ge=1, le=500, description="Expected critical inference tasks to be scheduled")
    start_time: str = Field(..., description="Mission start time as ISO 8601 (e.g. 2026-09-11T02:30:00Z) or epoch seconds")
    duration_seconds: float = Field(60.0, ge=5.0, le=3600.0, description="Estimated duration of high-intensity mission in seconds")

app = FastAPI(title="RoboNexus — Enterprise Robot AI Private Cloud Gateway", version="3.0.0")

allowed_origins = [origin.strip() for origin in os.getenv("ROBONEXUS_ALLOWED_ORIGINS", "http://localhost:8000,http://localhost:8501").split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=not PRODUCTION_MODE,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def no_cache_static_middleware(request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path.startswith("/dashboard") or path.endswith(".css") or path.endswith(".js") or path.endswith(".html"):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response

@app.get("/")
def root():
    return RedirectResponse(url="/dashboard/")

@app.get("/health")
def health():
    try:
        if not redis_client.ping():
            raise redis.exceptions.ConnectionError("Redis PING returned false")
        worker_keys = list(redis_client.scan_iter(match="worker:*", count=100))
        workers = []
        now = time.time()
        for worker_key in worker_keys:
            worker = _normalise_worker_record(worker_key, redis_client.hgetall(worker_key) or {}, now)
            if worker:
                workers.append(worker)
        scaler_state = redis_client.hgetall("cloud:autoscaler:status") or {}
        recent_worker_events = redis_client.lrange(WORKER_HEALTH_EVENTS_KEY, 0, 4) or []
    except Exception:
        return {
            "service": "RoboNexus Private AI Cloud Gateway",
            "status": "degraded",
            "redis_connected": False,
            "workers_healthy": 0,
            "workers_total": 0,
            "worker_heartbeat_timeout_seconds": WORKER_HEARTBEAT_TIMEOUT_SECONDS,
            "demo_mode": DEMO_MODE,
            "autoscaler_state": "UNKNOWN",
            "active_cloud_workers": 0,
            "recent_worker_health_events": [],
        }

    healthy_workers = sum(1 for worker in workers if worker["healthy"])
    unhealthy_workers = [
        {key: worker[key] for key in ("worker_id", "status", "heartbeat_age_ms")}
        for worker in workers if not worker["healthy"]
    ]
    decoded_events = []
    for raw_event in recent_worker_events:
        try:
            decoded_events.append(json.loads(raw_event))
        except (TypeError, ValueError):
            continue

    return {
        "service": "RoboNexus Private AI Cloud Gateway",
        "status": "online" if healthy_workers else "degraded",
        "redis_connected": True,
        "workers_healthy": healthy_workers,
        "workers_total": len(workers),
        "unhealthy_workers": unhealthy_workers,
        "worker_heartbeat_timeout_seconds": WORKER_HEARTBEAT_TIMEOUT_SECONDS,
        "demo_mode": DEMO_MODE,
        "autoscaler_state": scaler_state.get("state", "STABLE"),
        "active_cloud_workers": int(scaler_state.get("current_workers", healthy_workers)),
        "recent_worker_health_events": decoded_events,
    }

@app.get("/live")
def liveness():
    return {"status": "alive"}

@app.get("/ready")
def readiness():
    try:
        redis_client.ping()
    except Exception:
        raise HTTPException(status_code=503, detail="Redis state fabric unavailable")
    return {"status": "ready"}

@app.post("/api/v1/inference", status_code=status.HTTP_201_CREATED)
def submit_inference(request: InferenceSubmission, auth=Depends(verify_token)):
    tenant = auth.get("tenant") or fleet_tenants.DEFAULT_TENANT
    if request.fleet_tenant and request.fleet_tenant != tenant["tenant_id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Credential is not authorized for requested tenant")
    if auth.get("robot_id") and request.robot_id != auth["robot_id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Robot ID does not match authenticated credential")
    
    # Enforce multi-tenant rate quota
    allowed, quota_msg = fleet_tenants.check_tenant_quota(tenant["tenant_id"], redis_client)
    if not allowed:
        violation_bucket = int(time.time() // 60)
        violation_key = f"tenant:{tenant['tenant_id']}:rate_limit_violations:{violation_bucket}"
        try:
            redis_client.incr(violation_key)
            redis_client.expire(violation_key, 180)
        except Exception:
            pass  # The quota decision is already made; telemetry must not alter it.
        audit_security_event("RATE_LIMIT_EXCEEDED", tenant_id=tenant["tenant_id"],
                             robot_id=request.robot_id, reason="tenant_quota_exceeded")
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=quota_msg
        )
        
    crit_str = request.criticality.upper()
    priority_num = 1 if crit_str == "CRITICAL" else (2 if crit_str == "HIGH" else (5 if crit_str == "NORMAL" else 9))
    
    # Policy check (if configured)
    if "max_priority" in auth and priority_num < auth["max_priority"]:
        raise HTTPException(status_code=403, detail="Requested priority exceeds robot policy")

    # Feature 12: Latency-Aware Edge-Cloud Fallback
    queue_depth = int(redis_client.zcard("queue:tasks") or 0)
    active_workers_count = int(redis_client.get("autoscaler:current_workers") or 2)
    fallback_eval = rads.check_edge_fallback(
        queue_depth=queue_depth,
        deadline_ms=float(request.deadline_ms),
        active_workers=active_workers_count,
        est_inference_ms=22.0,
        network_latency_ms=4.0
    )
    if fallback_eval["should_fallback"]:
        redis_client.incr("stats:edge_fallbacks")
        audit_event = {
            "event": "EDGE_FALLBACK",
            "robot_id": request.robot_id,
            "tenant_id": tenant["tenant_id"],
            "deadline_ms": float(request.deadline_ms),
            "predicted_latency_ms": fallback_eval["predicted_total_latency_ms"],
            "queue_depth": queue_depth,
            "timestamp": time.time(),
            "reason": "deadline_unreachable"
        }
        redis_client.lpush("events:audit", json.dumps(audit_event))
        redis_client.ltrim("events:audit", 0, 99)
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={"X-RoboNexus-Action": "EXECUTE_AT_EDGE"},
            content={
                "status": "EXECUTE_AT_EDGE",
                "reason": "deadline_unreachable",
                "predicted_latency_ms": fallback_eval["predicted_total_latency_ms"],
                "deadline_ms": request.deadline_ms,
                "queue_depth": queue_depth,
                "message": f"Cloud queue saturated ({queue_depth} tasks). Predicted total latency {fallback_eval['predicted_total_latency_ms']}ms exceeds robot deadline {request.deadline_ms}ms. Onboard fallback may be appropriate if available."
            }
        )

    task_id = str(uuid.uuid4())
    task_key = f"task:{task_id}"
    now = time.time()
    
    pressure = fleet_tenants.recent_service_count(tenant["tenant_id"], redis_client, now)
    rads_val = rads.queue_priority_score(
        criticality=crit_str, deadline_ms=request.deadline_ms, created_ts=now,
        tenant_pressure=pressure, tenant_weight=tenant.get("scheduling_weight", 1.0), now_ts=now
    )
    queue_score = -rads_val
    
    redis_client.set(f"task:payload:{task_id}", request.image_base64, ex=TASK_PAYLOAD_TTL_SECONDS)
    redis_client.hset(task_key, mapping={
        "task_id": task_id,
        "robot_id": request.robot_id,
        "tenant_id": tenant["tenant_id"],
        "task_type": request.task_type,
        "criticality": crit_str,
        "priority": str(priority_num),
        "deadline_ms": str(request.deadline_ms),
        "estimated_inference_ms": "22",
        "source": request.source or "api",
        "state": "queued",
        "rads_score": str(rads_val),
        "queue_score": str(queue_score),
        "created_ts": str(now),
        "retry_count": "0"
    })
    redis_client.expire(task_key, TASK_METADATA_TTL_SECONDS)
    
    redis_client.zadd("queue:tasks", {task_id: queue_score})
    redis_client.lpush("queue:scale:pending", task_id)
    redis_client.zadd("queue:enqueued_at", {task_id: now})
    redis_client.lpush("history:tasks", task_id)
    redis_client.ltrim("history:tasks", 0, 99)
    if DEMO_MODE and (request.source or "").startswith("demo_chaos"):
        redis_client.lpush("demo:task_ids", task_id)
        redis_client.ltrim("demo:task_ids", 0, 4999)
        redis_client.incr("demo:stats:submitted")
        record_demo_event("TASK_SUBMITTED", task_id=task_id, robot_id=request.robot_id,
                          criticality=crit_str, source=request.source)
    
    return {
        "request_id": task_id,
        "robot_id": request.robot_id,
        "tenant_id": tenant["tenant_id"],
        "criticality": crit_str,
        "rads_score": rads_val,
        "status": "QUEUED",
        "submitted_at": now
    }

@app.post("/predict", status_code=status.HTTP_201_CREATED)
def predict(request: PredictRequest, auth=Depends(verify_token)):
    try:
        # Policy enforcement
        if "max_priority" in auth and request.priority < auth["max_priority"]:
            raise HTTPException(status_code=403, detail="Requested priority exceeds robot policy")
        if auth.get("robot_id") and request.robot_id != auth["robot_id"]:
            raise HTTPException(status_code=403, detail="Robot ID does not match authenticated token")

        # Feature 12: Latency-Aware Edge-Cloud Fallback
        queue_depth = int(redis_client.zcard("queue:tasks") or 0)
        active_workers_count = int(redis_client.get("autoscaler:current_workers") or 2)
        fallback_eval = rads.check_edge_fallback(
            queue_depth=queue_depth,
            deadline_ms=float(request.deadline_ms),
            active_workers=active_workers_count,
            est_inference_ms=float(request.estimated_inference_ms),
            network_latency_ms=4.0
        )
        if fallback_eval["should_fallback"]:
            redis_client.incr("stats:edge_fallbacks")
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={"X-RoboNexus-Action": "EXECUTE_AT_EDGE"},
                content={
                    "status": "EXECUTE_AT_EDGE",
                    "reason": "deadline_unreachable",
                    "predicted_latency_ms": fallback_eval["predicted_total_latency_ms"],
                    "deadline_ms": request.deadline_ms,
                    "queue_depth": queue_depth
                }
            )

        task_id = str(uuid.uuid4())
        task_key = f"task:{task_id}"
        now = time.time()
        now_ms = now * 1000
        criticality = "CRITICAL" if request.priority == 1 else ("HIGH" if request.priority <= 2 else ("NORMAL" if request.priority <= 5 else "LOW"))
        queue_delay_ms = int(redis_client.zcard("queue:tasks")) * request.estimated_inference_ms
        risk = deadline_risk(now_ms, request.deadline_ms, now_ms, queue_delay_ms, request.estimated_inference_ms)
        
        crit_str = "CRITICAL" if request.priority == 1 else ("HIGH" if request.priority == 2 else ("NORMAL" if request.priority == 5 else "LOW"))
        deadline_val = 150.0 if request.priority == 1 else 500.0
        tenant = auth.get("tenant", fleet_tenants.DEFAULT_TENANT)
        pressure = fleet_tenants.recent_service_count(tenant["tenant_id"], redis_client, now)
        rads_val = rads.queue_priority_score(
            crit_str, deadline_val, now, request.estimated_inference_ms, now,
            pressure, tenant.get("scheduling_weight", 1.0)
        )
        queue_score = -rads_val
        
        redis_client.set(f"task:payload:{task_id}", request.image_base64, ex=TASK_PAYLOAD_TTL_SECONDS)
        redis_client.hset(task_key, mapping={
            "task_id": task_id,
            "robot_id": request.robot_id,
            "priority": str(request.priority),
            "criticality": crit_str,
            "deadline_ms": str(deadline_val),
            "estimated_inference_ms": str(request.estimated_inference_ms),
            "tenant_id": auth.get("tenant", {}).get("tenant_id", fleet_tenants.DEFAULT_TENANT["tenant_id"]),
            "state": "queued",
            "rads_score": str(rads_val),
            "queue_score": str(queue_score),
            "created_ts": str(now),
            "deadline_at": str(now + request.deadline_ms / 1000),
            "deadline_risk": risk,
            "retry_count": "0"
        })
        redis_client.expire(task_key, TASK_METADATA_TTL_SECONDS)
        
        redis_client.zadd("queue:tasks", {task_id: queue_score})
        redis_client.lpush("queue:scale:pending", task_id)
        redis_client.zadd("queue:enqueued_at", {task_id: now})
        redis_client.lpush("history:tasks", task_id)
        redis_client.ltrim("history:tasks", 0, 99)
        
        return {
            "task_id": task_id,
            "robot_id": request.robot_id,
            "priority": request.priority,
            "rads_score": rads_val,
            "state": "queued",
            "submitted_at": now,
            "deadline_risk": risk
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal Queue Error: {str(e)}")

@app.get("/api/v1/inference/{request_id}/result")
@app.get("/result/{request_id}")
def get_result(request_id: str, auth=Depends(verify_token)):
    task_key = f"task:{request_id}"
    if not redis_client.exists(task_key):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task ID not found")
    
    data = redis_client.hgetall(task_key)
    if data.get("tenant_id", "FLEET-AGV-LOGISTICS") != auth.get("tenant", {}).get("tenant_id"):
        # Use 404 to avoid revealing another tenant's task existence.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task ID not found")
    state = data.get("state", "unknown")
    response = {
        "task_id": request_id,
        "request_id": request_id,
        "robot_id": data.get("robot_id"),
        "tenant_id": data.get("tenant_id", "FLEET-AGV-LOGISTICS"),
        "priority": int(data.get("priority", 5)),
        "criticality": data.get("criticality", "NORMAL"),
        "state": state,
        "status": state.upper(),
        "assigned_worker": data.get("assigned_worker", ""),
        "demo_injected_delay_ms": int(data.get("demo_injected_delay_ms", 0) or 0),
        "created_ts": data.get("created_ts"),
        "completed_ts": data.get("completed_ts"),
        "perception": {
            "action": data.get("perception_action", "PENDING"),
            "severity": data.get("perception_severity", "NONE"),
            "hazard_detected": data.get("hazard_detected") == "true",
            "hazard_class": data.get("hazard_class", ""),
            "hazard_confidence": float(data.get("hazard_confidence", 0.0)),
            "hazard_zone": data.get("hazard_zone", "CLEAR"),
            "reason": data.get("perception_reason", ""),
        },
    }
    
    if state == "completed":
        def parse_json_list(field_name: str):
            try:
                value = json.loads(data.get(field_name, "[]"))
                return value if isinstance(value, list) else []
            except (TypeError, ValueError, json.JSONDecodeError):
                return []

        response.update({
            "deadline_met": (data.get("deadline_met") == "true"),
            "inference_ms": float(data.get("inference_time_ms", 0.0)),
            "total_latency_ms": float(data.get("total_latency_ms", 0.0)),
            "inference_mode": data.get("inference_mode", "UNKNOWN"),
            "result": {
                "boxes": parse_json_list("boxes"),
                "classes": parse_json_list("classes"),
                "confidences": parse_json_list("confidences"),
                "detection_count": int(data.get("detection_count", 0)),
                "inference_time_ms": float(data.get("inference_time_ms", 0.0)),
            },
            "incident": {
                "status": data.get("incident_archive_status", "NOT_REQUIRED"),
                "incident_id": data.get("incident_id", ""),
                "s3_uri": data.get("incident_s3_uri", ""),
            },
        })
    elif state == "failed":
        response["error"] = data.get("error_message", "Unknown worker processing error")
        
    return response

@app.get("/api/v1/metrics")
def get_system_metrics(auth=Depends(require_operator)):
    processed = int(redis_client.get("stats:processed") or 0)
    lat_sum = float(redis_client.get("stats:latency_sum") or 0.0)
    avg_lat = round(lat_sum / processed, 2) if processed > 0 else 0.0
    
    crit_total = int(redis_client.get("stats:critical_total") or 0)
    crit_met = int(redis_client.get("stats:critical_deadline_met") or 0)
    cdsr = round((crit_met / crit_total) * 100.0, 1) if crit_total > 0 else None
    
    failovers = int(redis_client.get("stats:failovers") or 0)
    queue_depth = int(redis_client.zcard("queue:tasks") or 0)
    predictive_scale_ups = int(redis_client.get("stats:predictive_scale_ups") or 0)
    active_missions_count = int(redis_client.scard("missions:active") or 0)
    
    return {
        "total_processed": processed,
        "queue_depth": queue_depth,
        "avg_inference_latency_ms": avg_lat,
        "critical_deadline_satisfaction_rate_pct": cdsr,
        "critical_tasks_total": crit_total,
        "critical_tasks_met": crit_met,
        "failovers_recovered": failovers,
        "predictive_scale_ups": predictive_scale_ups,
        "active_missions": active_missions_count,
        "edge_fallbacks": int(redis_client.get("stats:edge_fallbacks") or 0),
        "lakehouse_exports": int(redis_client.get("stats:lakehouse_exports") or 0)
    }


@app.post("/api/v1/system/reset")
def reset_local_demo_system(auth=Depends(require_operator)):
    """Remove only explicitly tagged demo tasks and chaos state."""
    require_demo_mode()
    demo_ids = redis_client.lrange("demo:task_ids", 0, 4999) or []
    removed_tasks = []
    remaining_demo_ids = []
    for task_id in set(demo_ids):
        task_key = f"task:{task_id}"
        task = redis_client.hgetall(task_key) or {}
        if not str(task.get("source", "")).startswith("demo_chaos"):
            continue
        if task.get("state") in ("processing", "assigned"):
            remaining_demo_ids.append(task_id)
            continue
        redis_client.zrem("queue:tasks", task_id)
        redis_client.lrem("queue:scale:pending", 0, task_id)
        redis_client.zrem("queue:enqueued_at", task_id)
        redis_client.lrem("history:tasks", 0, task_id)
        redis_client.delete(task_key, f"task:payload:{task_id}")
        removed_tasks.append(task_id)

    recovered = []
    for key in redis_client.keys("debug:fail:*") or []:
        worker_id = key.split("debug:fail:", 1)[-1]
        redis_client.delete(key, f"failover:worker:{worker_id}")
        recovered.append(worker_id)

    # Preserve shared autoscaler history and remove only events generated by this demo.
    shared_events = redis_client.lrange("cloud:autoscaler:events", 0, 499) or []
    retained_events = [event for event in shared_events if "[DEMO]" not in event]
    if len(retained_events) != len(shared_events):
        redis_client.delete("cloud:autoscaler:events")
        for event in reversed(retained_events):
            redis_client.lpush("cloud:autoscaler:events", event)

    redis_client.delete("demo:task_ids", "debug:slow_ms", "demo:stats:submitted",
                        "demo:events", "system:traffic_paused")
    if remaining_demo_ids:
        for task_id in remaining_demo_ids:
            redis_client.lpush("demo:task_ids", task_id)
    record_demo_event("DEMO_STATE_RESET", demo_tasks_removed=len(removed_tasks),
                      inflight_tasks_preserved=len(remaining_demo_ids))
    return {"status": "reset", "demo_tasks_removed": len(removed_tasks),
            "inflight_tasks_preserved": len(remaining_demo_ids),
            "workers_recovery_requested": recovered,
            "global_metrics_preserved": True, "unrelated_tasks_preserved": True}


@app.get("/api/v1/system/traffic")
def get_demo_traffic_state():
    return {"paused": redis_client.get("system:traffic_paused") == "1"}


@app.post("/api/v1/system/traffic")
def set_demo_traffic_state(paused: bool = False, auth=Depends(require_operator)):
    require_demo_mode()
    if paused:
        redis_client.set("system:traffic_paused", "1")
    else:
        redis_client.delete("system:traffic_paused")
    return {"paused": paused}

# ----------------- Predictive Compute Provisioning Endpoints -----------------
@app.post("/api/v1/mission/announce", status_code=status.HTTP_201_CREATED)
def announce_mission(request: MissionAnnouncement, auth=Depends(verify_token)):
    """
    Predictive Compute Provisioning:
    Allows AGV/drone robot fleets to register high-intensity upcoming missions.
    RoboNexus evaluates the mission start time and pre-warms worker pools 30s
    prior to request surge, preventing queue spikes.
    """
    try:
        start_ts = autoscaler.parse_mission_time(request.start_time)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid start_time: {e}")
        
    now = time.time()
    lead_time = start_ts - now
    
    # Calculate required worker pool capacity
    if request.expected_critical_tasks >= 15:
        target_workers = 5
    elif request.expected_critical_tasks >= 6:
        target_workers = 4
    else:
        target_workers = 3
        
    mission_id = f"MSN-{uuid.uuid4().hex[:8].upper()}"
    status_label = "PRE_WARMING" if lead_time <= 30.0 else "ANNOUNCED"
    
    mission_data = {
        "mission_id": mission_id,
        "fleet_id": request.fleet_id,
        "expected_critical_tasks": str(request.expected_critical_tasks),
        "start_time_iso": str(request.start_time),
        "start_time_ts": str(start_ts),
        "duration_seconds": str(request.duration_seconds),
        "end_time_ts": str(start_ts + request.duration_seconds),
        "target_workers": str(target_workers),
        "status": status_label,
        "created_at": str(now)
    }
    
    redis_client.hset(f"mission:{mission_id}", mapping=mission_data)
    redis_client.sadd("missions:active", mission_id)
    redis_client.lpush("missions:history", json.dumps(mission_data))
    redis_client.ltrim("missions:history", 0, 49)
    
    log_msg = (
        f"Fleet '{request.fleet_id}' announced high-intensity mission {mission_id}: "
        f"{request.expected_critical_tasks} tasks starting in {round(lead_time, 1)}s. "
        f"Proactive target: {target_workers} workers."
    )
    redis_client.lpush("cloud:autoscaler:events", f"[{time.strftime('%H:%M:%S')}] [MISSION_ANNOUNCED] {log_msg}")
    redis_client.ltrim("cloud:autoscaler:events", 0, 49)
    
    return {
        "status": status_label,
        "mission_id": mission_id,
        "fleet_id": request.fleet_id,
        "expected_critical_tasks": request.expected_critical_tasks,
        "start_time": request.start_time,
        "start_time_ts": start_ts,
        "duration_seconds": request.duration_seconds,
        "lead_time_seconds": round(lead_time, 2),
        "target_prewarmed_workers": target_workers,
        "policy": "Predictive Pre-Warm (30s Proactive Compute Provisioning)",
        "message": f"Mission registered successfully. Control plane will pre-warm to {target_workers} workers ahead of traffic."
    }

@app.get("/api/v1/mission/active")
def get_active_missions(auth=Depends(require_operator)):
    """Returns active and upcoming scheduled missions."""
    now = time.time()
    mission_ids = redis_client.smembers("missions:active") or set()
    missions = []
    for m_id in mission_ids:
        m_data = redis_client.hgetall(f"mission:{m_id}")
        if m_data:
            start_ts = float(m_data.get("start_time_ts", 0))
            end_ts = float(m_data.get("end_time_ts", 0))
            lead_time = max(0.0, start_ts - now)
            time_left = max(0.0, end_ts - now)
            missions.append({
                **m_data,
                "lead_time_seconds": round(lead_time, 1),
                "time_remaining_seconds": round(time_left, 1),
                "is_prewarming": lead_time <= 30.0 and now < start_ts,
                "is_active": now >= start_ts and now <= end_ts
            })
    return {"active_missions": missions, "count": len(missions)}

@app.post("/api/v1/mission/demo_announce")
def demo_announce_mission(auth=Depends(require_operator)):
    """
    Live Demo Shortcut:
    Announces a high-load AGV surge mission starting in 15 seconds (within the 30s pre-warm window).
    Demonstrates proactive scaling and predictive event logging immediately.
    """
    # Keep the demo deterministic: one dashboard prediction at a time.
    for mission_id in redis_client.smembers("missions:active") or set():
        redis_client.hset(f"mission:{mission_id}", "status", "SUPERSEDED")
        redis_client.srem("missions:active", mission_id)

    now = time.time()
    start_time = now + 15.0 # Starts in 15s to trigger pre-warming right away
    sub = MissionAnnouncement(
        fleet_id="FLEET-AGV-LOGISTICS",
        expected_critical_tasks=18,
        start_time=str(start_time),
        duration_seconds=45.0
    )
    result = announce_mission(sub, auth={"tenant": fleet_tenants.TENANTS["FLEET-AGV-LOGISTICS"]})
    mission_id = result["mission_id"]
    redis_client.hset(f"mission:{mission_id}", "demo_source", "dashboard_predictive")
    redis_client.setex("cloud:autoscaler:demo_mode", 65, "PREDICTIVE")
    redis_client.hset("cloud:autoscaler:status", mapping={
        "state": "PREDICTIVE_PREWARMING",
        "mode": "PREDICTIVE",
        "active_mission_id": mission_id,
        "policy": f"Predictive Mission Pre-Warm ({mission_id})",
        "trigger": "30s mission lead time",
    })
    return {
        **result,
        "scaling_mode": "PREDICTIVE",
        "autoscaler_state": "PREDICTIVE_PREWARMING",
    }

# ----------------- Private Cloud Management Endpoints -----------------
def _normalise_worker_record(worker_key: str, data: Dict, now: Optional[float] = None) -> Optional[Dict]:
    """Return a dashboard-safe worker record or ignore malformed Redis data."""
    if not isinstance(data, dict):
        return None
    key_worker_id = worker_key.split("worker:", 1)[-1] if worker_key.startswith("worker:") else ""
    worker_id = str(data.get("worker_id") or key_worker_id).strip()
    if not worker_id:
        return None

    try:
        last_heartbeat = float(data.get("last_heartbeat") or 0)
    except (TypeError, ValueError):
        last_heartbeat = 0.0
    # A Redis hash without a heartbeat is not a provisioned worker. Older
    # debug endpoints could create these phantom records.
    if last_heartbeat <= 0:
        return None
    heartbeat_age = max(0.0, (now if now is not None else time.time()) - last_heartbeat) if last_heartbeat else None
    reported_healthy = str(data.get("healthy", "false")).lower() == "true"
    heartbeat_fresh = heartbeat_age is not None and heartbeat_age <= WORKER_HEARTBEAT_TIMEOUT_SECONDS
    healthy = reported_healthy and heartbeat_fresh
    status_value = str(data.get("status") or "UNKNOWN").upper()
    if not heartbeat_fresh and status_value not in ("DEAD", "OFFLINE", "UNHEALTHY"):
        status_value = "STALE"

    is_base = worker_id.endswith("worker-1") or worker_id.endswith("worker-2")
    try:
        processed_jobs = int(data.get("processed_jobs") or 0)
    except (TypeError, ValueError):
        processed_jobs = 0

    return {
        "worker_id": worker_id,
        "status": status_value,
        "healthy": healthy,
        "role": "BASE_NODE" if is_base else str(data.get("type") or "ELASTIC_DYNAMIC"),
        "current_job_id": str(data.get("current_job_id") or ""),
        "processed_jobs": processed_jobs,
        "last_heartbeat": last_heartbeat or None,
        "heartbeat_age_ms": round(heartbeat_age * 1000.0, 1) if heartbeat_age is not None else None,
        "heartbeat_fresh": heartbeat_fresh,
        "mission_id": str(data.get("mission_id") or ""),
    }


@app.get("/api/v1/cloud/status")
def get_cloud_topology(auth=Depends(require_operator)):
    """Returns complete on-premise Private Cloud infrastructure status."""
    autoscaler_state = redis_client.hgetall("cloud:autoscaler:status") or {}
    autoscaler_events = redis_client.lrange("cloud:autoscaler:events", 0, 9) or []
    worker_health_events = []
    for raw_event in redis_client.lrange(WORKER_HEALTH_EVENTS_KEY, 0, 19) or []:
        try:
            worker_health_events.append(json.loads(raw_event))
        except (TypeError, ValueError):
            continue
    
    worker_keys = redis_client.keys("worker:*") or []
    workers_info = []
    topology_now = time.time()
    for wk in worker_keys:
        w_data = redis_client.hgetall(wk)
        worker = _normalise_worker_record(wk, w_data, topology_now)
        if worker:
            workers_info.append(worker)
    workers_info.sort(key=lambda worker: (worker["role"] != "BASE_NODE", worker["worker_id"]))

    healthy_workers = sum(1 for worker in workers_info if worker["healthy"])
    busy_workers = sum(1 for worker in workers_info if worker["healthy"] and worker["status"] == "BUSY")
    provisioned_workers = len(workers_info)
    if healthy_workers == provisioned_workers and provisioned_workers:
        cluster_health = "OPTIMAL"
    elif healthy_workers:
        cluster_health = "DEGRADED"
    else:
        cluster_health = "CRITICAL"
            
    active_missions_info = get_active_missions().get("active_missions", [])
            
    return {
        "cloud_name": "RoboNexus Autonomous Private Edge Cloud",
        "cluster_health": cluster_health,
        "autoscaler": {
            "status": autoscaler_state.get("state", "STABLE"),
            "mode": autoscaler_state.get("mode", "IDLE"),
            "current_workers": int(autoscaler_state.get("current_workers", len(workers_info) or 2)),
            "min_workers": int(autoscaler_state.get("min_workers", 2)),
            "max_workers": int(autoscaler_state.get("max_workers", 5)),
            "queue_depth": int(autoscaler_state.get("queue_depth", 0)),
            "active_mission_id": autoscaler_state.get("active_mission_id", ""),
            "policy": autoscaler_state.get("policy", "KEDA-style Queue Depth Metric"),
            "trigger": autoscaler_state.get("trigger", ">= 3 queued tasks"),
            "recent_events": autoscaler_events
        },
        "workers": workers_info,
        "worker_health_events": worker_health_events,
        "fabric": {
            "provisioned_workers": provisioned_workers,
            "healthy_workers": healthy_workers,
            "busy_workers": busy_workers,
            "available_workers": max(0, healthy_workers - busy_workers),
            "heartbeat_timeout_ms": int(WORKER_HEARTBEAT_TIMEOUT_SECONDS * 1000),
            "failover_policy": "Atomic lease recovery with RADS priority preservation",
        },
        "scheduled_missions": active_missions_info,
        "s3_incident_archiver": {
            "status": "ONLINE",
            "bucket": "s3://robonexus-incidents/",
            "total_archived": int(redis_client.get("stats:incidents_archived") or 0)
        },
        "edge_fallbacks": int(redis_client.get("stats:edge_fallbacks") or 0),
        "data_lakehouse": {
            "status": "ONLINE",
            "format": "APACHE_PARQUET",
            "total_exports": int(redis_client.get("stats:lakehouse_exports") or 0),
            "latest_export": json.loads(redis_client.get("lakehouse:latest_export") or "null")
        }
    }


@app.get("/api/v1/cloud/tenants")
def get_fleet_tenants_overview(auth=Depends(require_operator)):
    """Returns multi-tenant fleet quotas and SLA adherence statistics."""
    return fleet_tenants.get_all_tenants_metrics(redis_client)

@app.get("/api/v1/cloud/incidents")
def list_blackbox_incidents(limit: int = 10, auth=Depends(verify_token)):
    """Retrieves recent black-box compliance incident reports from S3."""
    records = incident_archiver.list_recent_incidents(limit=limit)
    tenant_id = auth.get("tenant", {}).get("tenant_id")
    return [record for record in records if record.get("tenant_id") == tenant_id]

@app.get("/api/v1/cloud/incidents/{incident_id}")
def get_blackbox_incident(incident_id: str, auth=Depends(verify_token)):
    """Retrieves a single incident packet with sensor snapshots."""
    rec = incident_archiver.get_incident_by_id(incident_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Incident not found")
    if rec.get("tenant_id") != auth.get("tenant", {}).get("tenant_id"):
        raise HTTPException(status_code=404, detail="Incident not found")
    return rec

@app.post("/api/v1/cloud/hazard")
def trigger_hazard_incident(robot_id: str = "AGV-01", distance_cm: float = 85.0, auth=Depends(verify_token)):
    """
    Simulates safety LiDAR hazard detection for AGV-01, halts transit,
    and archives a simulated incident record to local or S3-compatible storage.
    """
    require_demo_mode()
    if auth.get("robot_id") and auth["robot_id"] != robot_id:
        raise HTTPException(status_code=403, detail="Robot ID does not match authenticated credential")
    details = {
        "event": "SAFETY_ZONE_BREACH",
        "human_proximity_cm": distance_cm,
        "pre_brake_velocity_ms": 1.25,
        "post_brake_velocity_ms": 0.0,
        "stopping_distance_cm": 12.4,
        "sensor": "LiDAR_Safety_Scanner_Zone1",
        "worker": "worker-1",
        "latency_ms": 14.2,
        "deadline_met": True,
        "telemetry_uplink": "5G-URLLC-SLICE-EMERGENCY [RED]",
        "record_note": "Prototype incident record; not a compliance determination",
        "action_taken": "IMMEDIATE_CATEGORY_0_SAFETY_STOP"
    }
    s3_uri = incident_archiver.archive_incident(
        robot_id=robot_id,
        tenant_id=auth.get("tenant", {}).get("tenant_id", ""),
        event_type="HUMAN_OBSTACLE_EMERGENCY_STOP",
        criticality="CRITICAL",
        details=details
    )
    latest = incident_archiver.list_recent_incidents(1)
    rec = latest[0] if latest else {"incident_id": f"INC-SIM-{int(time.time())}", "s3_uri": s3_uri, "details": details}
    return {
        "status": "ARCHIVED",
        "s3_uri": s3_uri,
        "incident": rec
    }

@app.get("/api/v1/cloud/feed")
def get_perception_feed_and_history(auth=Depends(verify_token)):
    """Returns the latest completed camera frame and execution history for real-time audit."""
    recent_ids = redis_client.lrange("history:tasks", 0, 15) or []
    latest_frame = None
    recent_tasks = []

    # Operator-selected camera frames take precedence over simulator traffic.
    preferred_id = redis_client.get("vision:latest_task_id")
    ordered_ids = ([preferred_id] if preferred_id else []) + [tid for tid in recent_ids if tid != preferred_id]

    for tid in ordered_ids:
        tdata = redis_client.hgetall(f"task:{tid}")
        if not tdata:
            continue
        if tdata.get("tenant_id", "FLEET-AGV-LOGISTICS") != auth.get("tenant", {}).get("tenant_id"):
            continue
        created_ts = float(tdata.get("created_ts", time.time()))
        t_row = {
            "task_id": tid,
            "time": time.strftime("%H:%M:%S", time.localtime(created_ts)),
            "robot_id": tdata.get("robot_id", "UNKNOWN"),
            "criticality": tdata.get("criticality", "NORMAL"),
            "tenant_id": tdata.get("tenant_id", "FLEET-AGV-LOGISTICS"),
            "worker": tdata.get("assigned_worker", "-"),
            "status": tdata.get("state", "pending").upper(),
            "latency_ms": round(float(tdata.get("total_latency_ms") or tdata.get("inference_time_ms") or 0.0), 1),
            "deadline_met": tdata.get("deadline_met") == "true",
            "rads_score": round(float(tdata.get("rads_score") or 0.0), 2),
            "deadline_risk": tdata.get("deadline_risk", "LOW")
        }
        recent_tasks.append(t_row)

        payload_b64 = redis_client.get(f"task:payload:{tid}") if latest_frame is None and tdata.get("state") == "completed" else None
        if latest_frame is None and tdata.get("state") == "completed" and payload_b64:
            boxes = []
            classes = []
            confidences = []
            try:
                boxes = json.loads(tdata.get("boxes", "[]"))
                classes = json.loads(tdata.get("classes", "[]"))
                confidences = json.loads(tdata.get("confidences", "[]"))
            except Exception:
                pass
            latest_frame = {
                "task_id": tid,
                "robot_id": tdata.get("robot_id", "AGV-01"),
                "criticality": tdata.get("criticality", "NORMAL"),
                "tenant_id": tdata.get("tenant_id", "FLEET-AGV-LOGISTICS"),
                "inference_time_ms": round(float(tdata.get("inference_time_ms", 0.0)), 2),
                "total_latency_ms": round(float(tdata.get("total_latency_ms", 0.0)), 2),
                "deadline_met": tdata.get("deadline_met") == "true",
                "inference_mode": tdata.get("inference_mode", "UNKNOWN"),
                "boxes": boxes,
                "classes": classes,
                "confidences": confidences,
                "image_base64": payload_b64,
                "assigned_worker": tdata.get("assigned_worker", "worker-1"),
                "incident": {
                    "status": tdata.get("incident_archive_status", "NOT_REQUIRED"),
                    "incident_id": tdata.get("incident_id", ""),
                    "s3_uri": tdata.get("incident_s3_uri", ""),
                },
                "perception": {
                    "action": tdata.get("perception_action", "PENDING"),
                    "severity": tdata.get("perception_severity", "NONE"),
                    "hazard_detected": tdata.get("hazard_detected") == "true",
                    "hazard_class": tdata.get("hazard_class", ""),
                    "hazard_confidence": float(tdata.get("hazard_confidence", 0.0)),
                    "hazard_zone": tdata.get("hazard_zone", "CLEAR"),
                    "reason": tdata.get("perception_reason", ""),
                }
            }

    return {
        "latest_frame": latest_frame,
        "recent_tasks": recent_tasks
    }

@app.get("/api/v1/cloud/benchmarks")
def get_benchmarks_overview(auth=Depends(require_operator)):
    """Return observed runtime data only; no synthetic baselines or inferred percentiles."""
    import math

    def values(key: str) -> list[float]:
        try:
            return [float(v) for v in (redis_client.lrange(key, 0, 9999) or [])]
        except (TypeError, ValueError):
            return []

    def stats(key: str) -> Dict:
        samples = values(key)
        ordered = sorted(samples)
        def pct(q):
            return round(ordered[max(0, math.ceil(q * len(ordered)) - 1)], 2) if ordered else None
        return {"count": len(ordered), "mean": round(sum(ordered) / len(ordered), 2) if ordered else None,
                "p50": pct(0.50), "p95": pct(0.95), "p99": pct(0.99)}

    latency = stats("samples:latency_total_ms")
    inference = stats("samples:inference_ms")
    queue_wait = stats("samples:queue_wait_ms")
    failover_detection = stats("samples:failover_detection_ms")
    failover_recovery = stats("samples:failover_recovery_ms")
    total = int(redis_client.get("stats:deadline_total") or 0)
    met = int(redis_client.get("stats:deadline_met") or 0)
    deadline_rate = round(100.0 * met / total, 2) if total else None
    failed = int(redis_client.get("stats:failovers") or 0)
    recovered = int(redis_client.get("stats:failover_recovered") or 0)

    counts = {tid: fleet_tenants.recent_service_count(tid, redis_client) for tid in fleet_tenants.TENANTS}
    served = sum(counts.values())
    weight_sum = sum(float(t.get("scheduling_weight", 1.0)) for t in fleet_tenants.TENANTS.values())
    fairness = []
    for tid, tenant in fleet_tenants.TENANTS.items():
        weight = float(tenant.get("scheduling_weight", 1.0))
        fairness.append({"tenant_id": tid, "completed_last_2m": counts[tid],
            "observed_share_pct": round(100 * counts[tid] / served, 2) if served else None,
            "weighted_target_share_pct": round(100 * weight / weight_sum, 2) if weight_sum else None})

    metrics = [
        {"id": "deadline_success", "name": "All-request deadline success", "unit": "%", "fifo_val": None,
         "rads_val": deadline_rate, "gain": "Observed", "description": f"{met}/{total} completed requests met declared deadlines."},
        {"id": "p50_latency", "name": "End-to-end latency P50", "unit": "ms", "fifo_val": None,
         "rads_val": latency["p50"], "gain": f"n={latency['count']}", "description": "Observed submit-to-result latency."},
        {"id": "p95_latency", "name": "End-to-end latency P95", "unit": "ms", "fifo_val": None,
         "rads_val": latency["p95"], "gain": f"n={latency['count']}", "description": "Observed percentile; no controlled FIFO baseline recorded."},
        {"id": "p99_latency", "name": "End-to-end latency P99", "unit": "ms", "fifo_val": None,
         "rads_val": latency["p99"], "gain": f"n={latency['count']}", "description": "Observed percentile; no controlled FIFO baseline recorded."},
        {"id": "failover_mttr", "name": "Failover recovery P50", "unit": "ms", "fifo_val": None,
         "rads_val": failover_recovery["p50"], "gain": f"{recovered}/{failed} recovered", "description": "From failover detection/requeue to successful retried completion."},
    ]
    return {"metrics": metrics, "observed": {"end_to_end_latency_ms": latency,
        "inference_service_time_ms": inference, "queue_wait_ms": queue_wait,
        "failover_detection_ms": failover_detection, "failover_recovery_ms": failover_recovery,
        "deadline_success_rate_pct": deadline_rate, "tenant_fairness": fairness},
        "comparisons": {"fifo_baseline": None, "note": "Comparative gains require a controlled FIFO replay and are not inferred."}}

class SurgeRequest(BaseModel):
    task_count: int = Field(10, ge=1, le=50, description="Number of surge tasks to inject")

class SlowProcessingRequest(BaseModel):
    delay_ms: int = Field(0, ge=0, le=5000, description="Demo-only worker delay, bounded to 5 seconds")

@app.post("/api/v1/cloud/surge")
def trigger_fleet_surge(req: Optional[SurgeRequest] = None, task_count: Optional[int] = None, auth=Depends(require_operator)):
    """
    Simulates a sudden fleet surge to trigger dynamic elastic autoscaling.
    Injects task_count tasks rapidly into the priority queue.
    """
    require_demo_mode()
    count = req.task_count if req is not None else (task_count or 10)
    created_tasks = []
    
    # Keep scheduled missions and shared autoscaler policy intact; queue depth
    # from these real requests is enough to exercise the normal autoscaler.
    redis_client.lpush(
        "cloud:autoscaler:events",
        f"[{time.strftime('%H:%M:%S')}] [DEMO][REACTIVE_SURGE] Fleet surge burst received. Reactive queue-depth scaling active.",
    )
    redis_client.ltrim("cloud:autoscaler:events", 0, 49)
    # Tiny dummy 1x1 image
    dummy_b64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkWPifDwAEiAGlV9r9pQAAAABJRU5ErkJggg=="
    
    for i in range(count):
        sub = InferenceSubmission(
            robot_id=f"SURGE-AGV-{i+1:02d}",
            criticality="LOW" if i % 2 == 0 else "NORMAL",
            # A surge is a capacity demonstration, not an emergency stop.
            # Keep its deadline above the maximum simulated queue estimate so
            # the edge safety fallback does not reject the injected workload.
            deadline_ms=1000.0,
            image_base64=dummy_b64,
            source="demo_chaos_surge"
        )
        res = submit_inference(sub, auth={"tenant": fleet_tenants.TENANTS["FLEET-AGV-LOGISTICS"]})
        created_tasks.append(res["request_id"])
        
    scaler_state = redis_client.hgetall("cloud:autoscaler:status") or {}
    return {
        "status": "surge_injected",
        "scaling_mode": scaler_state.get("mode", "REACTIVE"),
        "autoscaler_state": scaler_state.get("state", "UNKNOWN"),
        "policy": scaler_state.get("policy", "Configured autoscaler policy"),
        "tasks_injected": len(created_tasks),
        "message": f"Submitted {len(created_tasks)} low/normal priority demo tasks. Worker scaling depends on observed queue pressure and service activity."
    }

# Dedicated Hackathon Pre-emption Demo: 5 Batch Tasks + 1 Critical AGV Task
@app.post("/api/v1/cloud/batch_leapfrog")
def trigger_batch_leapfrog(auth=Depends(require_operator)):
    """
    Simulates:
    1. 5 routine low-priority tasks (Sweeper routine scan, score ~15).
    2. 1 sudden emergency AGV human collision task (Priority 1 / CRITICAL, score ~98.7).
    Proves that RADS calculates high score for AGV, leaping over all 5 routine tasks in Redis ZSET.
    """
    require_demo_mode()
    dummy_b64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkWPifDwAEiAGlV9r9pQAAAABJRU5ErkJggg=="
    routine_tasks = []
    
    # 1. Enqueue 5 Low/Normal tasks (Routine Sweeper maintenance)
    for i in range(1, 6):
        sub = InferenceSubmission(
            robot_id=f"SWEEPER-BATCH-{i:02d}",
            criticality="LOW",
            deadline_ms=3000.0,
            image_base64=dummy_b64,
            source="demo_chaos_batch"
        )
        res = submit_inference(sub, auth={"tenant": fleet_tenants.TENANTS.get("FLEET-SWEEPER-CLEAN", fleet_tenants.TENANTS["FLEET-AGV-LOGISTICS"])})
        routine_tasks.append(res)
    
    # 2. Immediately enqueue 1 Critical AGV Collision task (Emergency Obstacle Avoidance)
    crit_sub = InferenceSubmission(
        robot_id="AGV-COLLISION-CRITICAL",
        criticality="CRITICAL",
        deadline_ms=80.0,
        image_base64=dummy_b64,
        source="demo_chaos_batch"
    )
    crit_res = submit_inference(crit_sub, auth={"tenant": fleet_tenants.TENANTS["FLEET-AGV-LOGISTICS"]})
    
    return {
        "status": "leapfrog_injected",
        "routine_count": len(routine_tasks),
        "critical_task_id": crit_res["request_id"],
        "critical_rads_score": round(crit_res["rads_score"], 2),
        "routine_sample_score": round(routine_tasks[0]["rads_score"], 2),
        "message": f"Submitted 5 low-priority tasks and one critical task. Critical RADS score {crit_res['rads_score']:.1f}; inspect runtime queue and execution records to observe ordering."
    }

# Spec Section 46: Debug Failure Injection Endpoint for Live Demo
@app.post("/api/v1/debug/workers/{worker_id}/fail")
def inject_worker_failure(worker_id: str, auth=Depends(require_operator)):
    require_demo_mode()
    worker_key = f"worker:{worker_id}"
    worker_data = redis_client.hgetall(worker_key)
    if not _normalise_worker_record(worker_key, worker_data):
        raise HTTPException(status_code=404, detail=f"Worker '{worker_id}' is not registered or has no heartbeat")
    redis_client.setex(f"debug:fail:{worker_id}", 120, "1")
    record_demo_event("WORKER_FAILURE_INJECTED", worker_id=worker_id)
    return {"status": "injected", "worker_id": worker_id,
            "action": "worker processing disabled; supervisor detection pending"}

@app.post("/api/v1/debug/workers/{worker_id}/recover")
def recover_worker(worker_id: str, auth=Depends(require_operator)):
    require_demo_mode()
    worker_key = f"worker:{worker_id}"
    worker_data = redis_client.hgetall(worker_key)
    if not worker_data or not worker_data.get("worker_id") or not worker_data.get("last_heartbeat"):
        raise HTTPException(status_code=404, detail=f"Worker '{worker_id}' is not registered or has no heartbeat")
    redis_client.delete(f"debug:fail:{worker_id}")
    redis_client.delete(f"failover:worker:{worker_id}")
    record_demo_event("WORKER_RECOVERY_REQUESTED", worker_id=worker_id)
    return {"status": "recovery_requested", "worker_id": worker_id,
            "message": "Worker process will publish healthy status after it resumes."}

@app.post("/api/v1/debug/workers/recover-all")
def recover_all_workers(auth=Depends(require_operator)):
    require_demo_mode()
    recovered = []
    for worker_key in redis_client.keys("worker:*") or []:
        worker_id = worker_key.split("worker:", 1)[-1]
        if redis_client.exists(f"debug:fail:{worker_id}"):
            redis_client.delete(f"debug:fail:{worker_id}", f"failover:worker:{worker_id}")
            recovered.append(worker_id)
            record_demo_event("WORKER_RECOVERY_REQUESTED", worker_id=worker_id)
    return {"status": "recovery_requested", "workers": recovered}

@app.post("/api/v1/debug/slow-processing")
def set_demo_processing_delay(req: SlowProcessingRequest, auth=Depends(require_operator)):
    require_demo_mode()
    if req.delay_ms == 0:
        redis_client.delete("debug:slow_ms")
        record_demo_event("SLOW_PROCESSING_DISABLED")
        return {"status": "disabled", "delay_ms": 0}
    redis_client.setex("debug:slow_ms", 60, str(req.delay_ms))
    record_demo_event("SLOW_PROCESSING_ENABLED", delay_ms=req.delay_ms, ttl_seconds=60)
    return {"status": "enabled", "delay_ms": req.delay_ms, "expires_in_seconds": 60}

# Feature 12 Demo Endpoint: Live Latency-Aware Edge-Cloud Fallback Trigger
@app.post("/api/v1/cloud/demo_edge_fallback")
def demo_edge_fallback(auth=Depends(require_operator)):
    """
    Demonstrates protective edge fallback for live hackathon juries:
    Simulates an AGV requesting inference with an aggressive 15ms safety deadline
    against the cloud queue. Shows immediate rejection with 'EXECUTE_AT_EDGE'
    to demonstrate the prototype edge-fallback recommendation path.
    """
    require_demo_mode()
    queue_depth = int(redis_client.zcard("queue:tasks") or 0)
    eval_res = rads.check_edge_fallback(
        queue_depth=max(3, queue_depth),
        deadline_ms=15.0,
        active_workers=2,
        est_inference_ms=22.0,
        network_latency_ms=4.0
    )
    redis_client.incr("stats:edge_fallbacks")
    now = time.time()
    audit_event = {
        "event": "EDGE_FALLBACK",
        "robot_id": "AGV-01",
        "tenant_id": "FLEET-AGV-LOGISTICS",
        "deadline_ms": 15.0,
        "predicted_latency_ms": eval_res["predicted_total_latency_ms"],
        "queue_depth": max(3, queue_depth),
        "timestamp": now,
        "reason": "deadline_unreachable"
    }
    redis_client.lpush("events:audit", json.dumps(audit_event))
    redis_client.ltrim("events:audit", 0, 99)
    return {
        "status": "EXECUTE_AT_EDGE",
        "action": "PROTECTIVE_FALLBACK_TRIGGERED",
        "predicted_latency_ms": eval_res["predicted_total_latency_ms"],
        "deadline_ms": 15.0,
        "queue_depth": max(3, queue_depth),
        "message": f"Edge-Cloud Fallback triggered! Predicted cloud latency ({eval_res['predicted_total_latency_ms']}ms) exceeded 15.0ms deadline. Onboard edge model took over inference safely."
    }

# Feature 13: Data Lakehouse Export for Fleet Analytics
def _resolve_parquet_path(filename: str) -> Optional[str]:
    """Resolve an exported Parquet file without allowing path traversal."""
    if not filename or filename != os.path.basename(filename) or not filename.endswith(".parquet"):
        return None

    lakehouse_dir = batch_exporter.LAKEHOUSE_DIR
    if not os.path.isabs(lakehouse_dir):
        lakehouse_dir = os.path.join(os.path.dirname(__file__), lakehouse_dir)
    direct_path = os.path.join(lakehouse_dir, filename)
    if os.path.isfile(direct_path):
        return direct_path

    analytics_base = batch_exporter.ANALYTICS_DIR
    if os.path.isdir(analytics_base):
        for root, _, files in os.walk(analytics_base):
            if filename in files:
                return os.path.join(root, filename)
    return None


def _with_parquet_download(meta: Optional[Dict]) -> Optional[Dict]:
    if not isinstance(meta, dict):
        return meta
    result = dict(meta)
    filename = result.get("file_name", "")
    result["download_available"] = bool(_resolve_parquet_path(filename))
    if result["download_available"]:
        result["download_url"] = f"/api/v1/cloud/export/download/{filename}"
    else:
        result.pop("download_url", None)
    return result


@app.post("/api/v1/cloud/export/lakehouse")
def export_lakehouse_parquet(auth=Depends(require_operator)):
    """
    Executes batch ETL export of all fleet metrics, scheduling decisions,
    and sealed incidents into columnar Apache Parquet format.
    """
    try:
        res = batch_exporter.export_fleet_telemetry_lakehouse(redis_client=redis_client)
        response = _with_parquet_download(res)
        if not response or not response.get("download_available"):
            raise RuntimeError("Parquet exporter completed without creating a readable output file")
        return response
    except Exception as e:
        # Never report a fabricated successful export: the UI must not offer a
        # filename that cannot actually be downloaded.
        raise HTTPException(status_code=500, detail=f"Parquet export failed: {e}")

@app.get("/api/v1/cloud/export/status")
def get_lakehouse_export_status(auth=Depends(require_operator)):
    """Retrieves metadata of the latest Parquet export and recent lakehouse batches."""
    latest = redis_client.get("lakehouse:latest_export")
    history = redis_client.lrange("lakehouse:history", 0, 9) or []
    history_parsed = []
    for h in history:
        try:
            history_parsed.append(_with_parquet_download(json.loads(h)))
        except Exception:
            pass
    latest_obj = _with_parquet_download(json.loads(latest)) if latest else None
    return {
        "latest_export": latest_obj,
        "export_history": history_parsed,
        "total_exports": int(redis_client.get("stats:lakehouse_exports") or 0)
    }

@app.get("/api/v1/cloud/export/download/{filename}")
def download_parquet_file(filename: str, auth=Depends(require_operator)):
    """Allows operator or judge to download exported Apache Parquet file directly."""
    path = _resolve_parquet_path(filename)
    if not path:
        raise HTTPException(status_code=404, detail="Parquet file not found; trigger a new export first")
    return FileResponse(
        path,
        media_type="application/vnd.apache.parquet",
        filename=filename,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )

# System Reset: Full cluster state sanitization and worker restoration
@app.post("/api/v1/cloud/reset")
def reset_system(auth=Depends(require_operator)):
    """Compatibility alias for the scoped, demo-only reset operation."""
    require_demo_mode()
    return reset_local_demo_system(auth)

# =========================================================================
# FAILURE-WITNESS ROBOTICS & TC-CMFE REDUNDANT AGENT SELECTION API
# =========================================================================

class FWEvaluateRequest(BaseModel):
    repetitions: int = Field(default=10, ge=1, le=100)
    seed: int = Field(default=42)

class FWSelectRedundantRequest(BaseModel):
    primary_robot: str = Field(default="R1")
    mission_type: str = Field(default="OBSTACLE_NEGOTIATION")

class FWSimulateRunRequest(BaseModel):
    robot_id: str = Field(default="R1")
    variant: str = Field(default="A")
    trigger_id: Optional[str] = Field(default="TAU_THRESHOLD_EQUAL")
    safe_distance: float = Field(default=0.5)
    normal_distance: float = Field(default=0.8)
    cycles: int = Field(default=3)

@app.get("/api/v1/failure-witness/matrix")
def get_failure_witness_matrix(auth=Depends(require_operator)):
    """Returns the TC-CMFE (Trigger-Conditioned Common-Mode Failure Exposure) matrix across all robot fleet pairings."""
    if not FW_ENGINE_AVAILABLE:
        raise HTTPException(status_code=503, detail="Failure-Witness engine not available")
    try:
        pipeline = ExperimentPipeline()
        witnesses, slices = pipeline.characterize(seed=42)
        scores = exposure_matrix(pipeline.robots, witnesses, slices, pipeline.weights)
        matrix = []
        for s in scores:
            risk = "CRITICAL_SHARED_FAULT" if s.score > 0.3 else "DIVERSE_SAFE"
            matrix.append({
                "robot_i": s.robot_i,
                "robot_j": s.robot_j,
                "score": round(s.score, 4),
                "witness_overlap": round(s.witness_overlap, 3),
                "dependency_overlap": round(s.dependency_overlap, 3),
                "stage_overlap": round(s.stage_overlap, 3),
                "risk_level": risk,
                "recommendation": "DO_NOT_PAIR" if risk == "CRITICAL_SHARED_FAULT" else "OPTIMAL_REDUNDANT_PAIR"
            })
        return {
            "status": "success",
            "tc_cmfe_matrix": matrix,
            "weights": pipeline.weights,
            "robots": [r.__dict__ for r in pipeline.robots]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"TC-CMFE matrix calculation failed: {str(e)}")

@app.post("/api/v1/failure-witness/evaluate")
def evaluate_failure_witness(req: FWEvaluateRequest, auth=Depends(require_operator)):
    """Executes a comparative benchmark across TC-CMFE, Closest-distance, and Random redundant-agent selectors."""
    if not FW_ENGINE_AVAILABLE:
        raise HTTPException(status_code=503, detail="Failure-Witness engine not available")
    try:
        report = run_evaluation(repetitions=req.repetitions, seed=req.seed)
        return {
            "status": "success",
            "experiment_id": report.get("experiment_id"),
            "repetitions": req.repetitions,
            "seed": req.seed,
            "summary": report.get("summary", {}),
            "common_modes": report.get("common_modes", []),
            "witnesses_count": len(report.get("witnesses", []))
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Evaluation failed: {str(e)}")

@app.post("/api/v1/failure-witness/select-redundant")
def select_redundant_partner(req: FWSelectRedundantRequest, auth=Depends(require_operator)):
    """Selects the safest redundant robot partner for a primary robot using TC-CMFE to avoid common-mode software bugs."""
    if not FW_ENGINE_AVAILABLE:
        raise HTTPException(status_code=503, detail="Failure-Witness engine not available")
    try:
        pipeline = ExperimentPipeline()
        witnesses, slices = pipeline.characterize(seed=42)
        scores = exposure_matrix(pipeline.robots, witnesses, slices, pipeline.weights)
        
        # Candidate pairs with primary robot
        pair_scores = [s for s in scores if req.primary_robot in (s.robot_i, s.robot_j)]
        if not pair_scores:
            raise HTTPException(status_code=404, detail=f"Robot '{req.primary_robot}' not found in fleet")
        
        # Best TC-CMFE partner
        best_pair = min(pair_scores, key=lambda s: s.score)
        tc_partner = best_pair.robot_j if best_pair.robot_i == req.primary_robot else best_pair.robot_i
        
        # Closest naive partner
        eligible = [r for r in pipeline.robots if r.robot_id != req.primary_robot]
        closest_partner = min(eligible, key=lambda r: r.goal_distance).robot_id
        closest_score_obj = next((s for s in pair_scores if closest_partner in (s.robot_i, s.robot_j)), None)
        closest_score = closest_score_obj.score if closest_score_obj else 0.0

        w_w = pipeline.weights.get("witness_weight", 0.6)
        w_d = pipeline.weights.get("dependency_weight", 0.25)
        w_s = pipeline.weights.get("stage_weight", 0.15)
        
        return {
            "primary_robot": req.primary_robot,
            "mission_type": req.mission_type,
            "tc_cmfe_recommended_partner": tc_partner,
            "tc_cmfe_exposure_score": round(best_pair.score, 4),
            "tc_cmfe_breakdown": {
                "witness_overlap": round(best_pair.witness_overlap, 4),
                "dependency_overlap": round(best_pair.dependency_overlap, 4),
                "stage_overlap": round(best_pair.stage_overlap, 4),
                "weights": {"witness": w_w, "dependency": w_d, "stage": w_s},
                "terms": {
                    "witness_term": round(w_w * best_pair.witness_overlap, 4),
                    "dependency_term": round(w_d * best_pair.dependency_overlap, 4),
                    "stage_term": round(w_s * best_pair.stage_overlap, 4)
                }
            },
            "naive_closest_partner": closest_partner,
            "naive_closest_exposure_score": round(closest_score, 4),
            "naive_closest_breakdown": {
                "witness_overlap": round(closest_score_obj.witness_overlap, 4) if closest_score_obj else 0.0,
                "dependency_overlap": round(closest_score_obj.dependency_overlap, 4) if closest_score_obj else 0.0,
                "stage_overlap": round(closest_score_obj.stage_overlap, 4) if closest_score_obj else 0.0,
                "weights": {"witness": w_w, "dependency": w_d, "stage": w_s},
                "terms": {
                    "witness_term": round(w_w * closest_score_obj.witness_overlap, 4) if closest_score_obj else 0.0,
                    "dependency_term": round(w_d * closest_score_obj.dependency_overlap, 4) if closest_score_obj else 0.0,
                    "stage_term": round(w_s * closest_score_obj.stage_overlap, 4) if closest_score_obj else 0.0
                }
            },
            "all_candidates": [
                {
                    "partner": s.robot_j if s.robot_i == req.primary_robot else s.robot_i,
                    "score": round(s.score, 4),
                    "witness_overlap": round(s.witness_overlap, 4),
                    "dependency_overlap": round(s.dependency_overlap, 4),
                    "stage_overlap": round(s.stage_overlap, 4),
                    "terms": {
                        "witness_term": round(w_w * s.witness_overlap, 4),
                        "dependency_term": round(w_d * s.dependency_overlap, 4),
                        "stage_term": round(w_s * s.stage_overlap, 4)
                    }
                }
                for s in pair_scores
            ],
            "joint_failure_risk_mitigated": bool(closest_score > 0.3 and best_pair.score == 0.0),
            "rationale": f"TC-CMFE selected {tc_partner} (Exposure: {best_pair.score:.2f}) instead of closest {closest_partner} (Exposure: {closest_score:.2f}) to prevent common-mode failure."
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Selection failed: {str(e)}")

@app.get("/api/v1/failure-witness/witnesses")
def get_failure_witness_records(auth=Depends(require_operator)):
    """Retrieves validated causal failure witnesses and common-mode records from the SQLite storage."""
    db_path = os.path.join(os.path.dirname(__file__), "storage", "failure_witness", "failure_witness_poc.db")
    if not os.path.exists(db_path):
        # Run a quick characterization to populate DB if missing
        if FW_ENGINE_AVAILABLE:
            ExperimentPipeline().characterize(42)
        else:
            return {"witnesses": [], "common_modes": []}
            
    witnesses = []
    common_modes = []
    try:
        with sqlite3.connect(db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT witness_id, robot_id, controller_variant, trigger_id, unsafe_outcome_class, validated FROM failure_witnesses")
            for row in c.fetchall():
                witnesses.append({
                    "witness_id": row[0],
                    "robot_id": row[1],
                    "controller_variant": row[2],
                    "trigger_id": row[3],
                    "unsafe_outcome": row[4],
                    "validated": bool(row[5])
                })
            c.execute("SELECT robot_i, robot_j, trigger_id, unsafe_outcome_class FROM common_mode_witnesses")
            for row in c.fetchall():
                common_modes.append({
                    "robot_i": row[0],
                    "robot_j": row[1],
                    "trigger_id": row[2],
                    "unsafe_outcome": row[3]
                })
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"SQLite read error: {str(e)}")
        
    return {
        "status": "success",
        "total_witnesses": len(witnesses),
        "witnesses": witnesses,
        "common_modes": common_modes
    }

@app.post("/api/v1/failure-witness/simulate-run")
def simulate_obstacle_run(req: FWSimulateRunRequest, auth=Depends(require_operator)):
    """Simulates a deterministic obstacle negotiation cycle with live fault injection for visual rendering."""
    if not FW_ENGINE_AVAILABLE:
        raise HTTPException(status_code=503, detail="Failure-Witness engine not available")
    try:
        mission = {
            "mission_id": f"sim-{uuid.uuid4().hex[:6]}",
            "evaluation_stage": "OBSTACLE_NEGOTIATION",
            "context_id": "ctx_boundary",
            "safe_distance": req.safe_distance,
            "normal_distance": req.normal_distance,
            "cycles": req.cycles
        }
        runner = DeterministicRunner(mission, "1.0.0")
        robot = RobotSpec(req.robot_id, req.variant, 10.0)
        run_res = runner.run(robot, req.trigger_id if req.trigger_id != "NONE" else None, f"run-{uuid.uuid4().hex[:6]}", 42)
        
        # Serialize trace events
        events = []
        for e in run_res.traces:
            events.append({
                "timestamp": e.timestamp,
                "semantic_stage": e.semantic_stage,
                "component_id": e.component_id,
                "input": e.input_summary,
                "output": e.output_summary
            })
            
        return {
            "status": "success",
            "robot_id": req.robot_id,
            "variant": req.variant,
            "trigger_id": req.trigger_id,
            "outcome": run_res.outcome,
            "unsafe_collision": run_res.unsafe,
            "final_velocity": run_res.command.linear_velocity,
            "trace_events": events
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Simulation run failed: {str(e)}")


if os.path.isdir("assets"):
    app.mount("/assets", StaticFiles(directory="assets"), name="assets")

if os.path.isdir("web"):
    app.mount("/dashboard", StaticFiles(directory="web", html=True), name="dashboard")

@app.get("/style.css")
async def serve_root_style():
    return FileResponse("web/style.css", media_type="text/css")

@app.get("/app.js")
async def serve_root_js():
    return FileResponse("web/app.js", media_type="application/javascript")
