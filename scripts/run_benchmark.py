import os
import time
import json
import base64
import io
import random
import requests
from PIL import Image

SERVER_URL = "http://127.0.0.1:8000"

def make_dummy_b64():
    img = Image.new("RGB", (64, 64), color="gray")
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return base64.b64encode(buf.getvalue()).decode()

def run_suite(num_normal=30, num_critical=10):
    mode = "RADS"
    print(f"\n=======================================================")
    print(f"[*] Running Benchmark Suite: [{mode}] Mode")
    print(f"[*] Workload: {num_normal} Background Tasks + {num_critical} Urgent Critical Tasks")
    print(f"=======================================================")
    
    b64 = make_dummy_b64()
    submitted = []
    
    # 1. Flood with low-criticality background tasks (deadline 2000ms)
    for i in range(num_normal):
        resp = requests.post(f"{SERVER_URL}/api/v1/inference", json={
            "robot_id": f"INVENTORY-{i:02d}",
            "criticality": "LOW",
            "deadline_ms": 2000.0,
            "image_base64": b64
        }, headers={"X-Robot-Token": "robot-token-secret"})
        if resp.status_code == 201:
            submitted.append((resp.json()["request_id"], "NORMAL", 2000.0))

    # 2. Inject urgent critical tasks into the congested queue (P1 / CRITICAL, deadline 80ms)
    time.sleep(0.05)
    for i in range(num_critical):
        resp = requests.post(f"{SERVER_URL}/api/v1/inference", json={
            "robot_id": f"AGV-COLLISION-{i:02d}",
            "criticality": "CRITICAL",
            "deadline_ms": 100.0,  # Strict tight deadline!
            "image_base64": b64
        }, headers={"X-Robot-Token": "robot-token-secret"})
        if resp.status_code == 201:
            submitted.append((resp.json()["request_id"], "CRITICAL", 100.0))

    # 3. Poll all tasks for completion
    results = []
    print("[*] Awaiting completion across worker pool...")
    for req_id, crit, deadline in submitted:
        start_poll = time.time()
        while time.time() - start_poll < 20.0:
            res = requests.get(f"{SERVER_URL}/api/v1/inference/{req_id}/result", headers={"X-Robot-Token": "robot-token-secret"}).json()
            if res.get("status") == "COMPLETED":
                lat = res.get("total_latency_ms", 0.0)
                met = res.get("deadline_met", False)
                results.append({"id": req_id, "criticality": crit, "deadline_ms": deadline, "latency_ms": lat, "deadline_met": met})
                break
            time.sleep(0.05)

    # 4. Compute Metrics
    crit_tasks = [r for r in results if r["criticality"] == "CRITICAL"]
    norm_tasks = [r for r in results if r["criticality"] != "CRITICAL"]
    
    crit_met_count = sum(1 for r in crit_tasks if r["deadline_met"])
    cdsr = round((crit_met_count / len(crit_tasks)) * 100.0, 1) if crit_tasks else None
    
    crit_latencies = sorted([r["latency_ms"] for r in crit_tasks])
    p50 = crit_latencies[len(crit_latencies)//2] if crit_latencies else None
    p95 = crit_latencies[min(len(crit_latencies) - 1, int(len(crit_latencies)*0.95))] if crit_latencies else None
    
    norm_avg_lat = round(sum(r["latency_ms"] for r in norm_tasks) / len(norm_tasks), 1) if norm_tasks else None
    
    summary = {
        "scheduler": mode,
        "total_requests": len(results),
        "timed_out_requests": len(submitted) - len(results),
        "critical_requests": len(crit_tasks),
        "critical_deadline_success_pct": cdsr,
        "critical_p50_ms": round(p50, 1) if p50 is not None else None,
        "critical_p95_ms": round(p95, 1) if p95 is not None else None,
        "normal_avg_latency_ms": norm_avg_lat
    }
    
    print(f"[+] {mode} Results: CDSR = {cdsr if cdsr is not None else 'no samples'}% | Critical P50 = {p50 if p50 is not None else 'n/a'}ms | Critical P95 = {p95 if p95 is not None else 'n/a'}ms")
    return summary

def main():
    print("ROBONEXUS — RADS OBSERVATION RUN (no FIFO comparator)")
    rads_res = run_suite(num_normal=25, num_critical=10)
    
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    benchmarks_dir = os.path.join(repo_root, "benchmarks")
    os.makedirs(benchmarks_dir, exist_ok=True)
    out_path = os.path.join(benchmarks_dir, "benchmark_results.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"RADS": rads_res, "FIFO": None,
                   "comparison_note": "FIFO was not run; comparative gains are not measured."}, f, indent=2)
    print(f"\n[+] Benchmark completed and saved to {out_path}!")

if __name__ == "__main__":
    main()
