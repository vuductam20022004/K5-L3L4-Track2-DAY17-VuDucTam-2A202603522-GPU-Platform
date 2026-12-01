"""Extra arithmetic/cross-manifest checks; not Kubernetes API or runtime validation."""
import hashlib
import json
import math
from pathlib import Path
import time

import yaml

from grader.evaluate import _frozen_ok
from lab.common import ROOT
from lab.s3.check import evaluate


def main():
    base = ROOT / "submission/s3"
    design = yaml.safe_load((base / "design.yaml").read_text(encoding="utf-8"))
    s1 = json.loads((ROOT / "results/s1.json").read_text())
    s2 = json.loads((ROOT / "results/s2.json").read_text())
    tiers = {t["name"]: t for t in design["tiers"]}
    planning, cost = design["planning"], design["cost"]
    peak = design["load"]["peak_rps"]
    average = (4*peak + 20*80)/24
    assert peak == planning["target_cameras"]*planning["crops_per_camera_peak_rps"]
    assert planning["target_cameras"] == 100*planning["initial_cameras"]
    assert peak/average == design["load"]["peak_to_avg"]
    ev = design["evidence"]
    assert ev["from_s1"]["X_gpu_img_s"] == s1["X_gpu_img_s"]
    assert ev["from_s1"]["T_cold_s"] == s1["T_cold_s"]
    for mode in ("queue", "cpu"):
        assert ev["from_s2"][f"{mode}_policy_p95_wait_s"] == s2[f"autoscale_{mode}_sim"]["p95_wait_s"]
    gpu = tiers["parcel-gpu"]
    assert math.isclose(gpu["per_replica_rps"], planning["throughput_derating_from_s1"]*s1["X_gpu_img_s"])
    for t in tiers.values():
        lam = peak*t["load_share"]
        effective = t["per_replica_rps"]*t["target_util"]
        assert t["replicas_peak"] == math.ceil(lam/effective)
        assert math.isclose(t["in_flight"], lam*t["latency_s"])
        assert math.isclose(t["cold_headroom_requests"], lam*t["cold_start_s"])
        assert (t["operational_replicas_peak"]-1)*effective >= lam
        assert planning["warm_peak_replicas"][t["name"]] == t["operational_replicas_peak"]
    assert math.isclose(planning["local_model_cold_headroom_requests"], peak*s1["T_cold_s"])

    files = sorted((base / "manifests").glob("*.yaml"))
    assert len(files) == 4
    docs = [d for p in files for d in yaml.safe_load_all(p.read_text(encoding="utf-8"))]
    assert all(isinstance(d, dict) and d.get("apiVersion") and d.get("kind") for d in docs)
    deployments = {d["metadata"]["name"]: d for d in docs if d["kind"] == "Deployment"}
    hpas = {d["metadata"]["name"]: d for d in docs if d["kind"] == "HorizontalPodAutoscaler"}
    assert set(deployments) == set(hpas) == set(tiers)
    assert len({(d["kind"], d["metadata"]["name"]) for d in docs}) == len(docs)
    for d in docs:
        if d["kind"] != "Namespace":
            assert d["metadata"]["namespace"] == "logix-prod"
    for name, d in deployments.items():
        spec, t = d["spec"], tiers[name]
        labels = spec["template"]["metadata"]["labels"]
        assert all(labels.get(k) == v for k,v in spec["selector"]["matchLabels"].items())
        assert spec["replicas"] == t["replicas_min"]
        container = spec["template"]["spec"]["containers"][0]
        assert container["readinessProbe"]["httpGet"]["path"] == "/readyz"
        startup = container["startupProbe"]
        assert startup["periodSeconds"]*startup["failureThreshold"] >= t["cold_start_s"]
        h = hpas[name]["spec"]
        assert h["scaleTargetRef"]["name"] == name
        assert h["minReplicas"] == t["replicas_min"]
        assert h["maxReplicas"] >= t["operational_replicas_peak"]
    container = deployments["parcel-gpu"]["spec"]["template"]["spec"]["containers"][0]
    assert type(container["resources"]["limits"]["nvidia.com/gpu"]) is int
    assert container["resources"]["limits"]["nvidia.com/gpu"] == gpu["gpu"]["per_replica"] == 1
    quota = next(d for d in docs if d["kind"] == "ResourceQuota")
    surge = deployments["parcel-gpu"]["spec"]["strategy"]["rollingUpdate"]["maxSurge"]
    assert int(quota["spec"]["hard"]["requests.nvidia.com/gpu"]) >= hpas["parcel-gpu"]["spec"]["maxReplicas"]+surge

    minimum_hours = gpu["replicas_min"]*24
    maximum_hours = gpu["operational_replicas_peak"]*24
    scheduled_hours = gpu["replicas_min"]*20 + gpu["operational_replicas_peak"]*4
    io_hours = sum(t["replicas_min"]*20+t["operational_replicas_peak"]*4
                   for name,t in tiers.items() if name != "parcel-gpu")
    daily = scheduled_hours*cost["gpu_hour_usd"] + io_hours*cost["io_pod_hour_usd"] + 24*cost["managed_services_usd_per_hour"]
    assert cost["gpu_hours_per_day_min"] == minimum_hours
    assert cost["gpu_hours_per_day_peak"] == maximum_hours
    assert cost["gpu_hours_per_day_scheduled"] == scheduled_hours
    assert cost["daily_requests"] == average*86400
    assert math.isclose(cost["scheduled_total_usd_per_day"], daily)
    assert math.isclose(cost["usd_per_1k_requests"], daily/cost["daily_requests"]*1000)
    assert math.isclose(cost["gpu_only_usd_per_1k_requests"], scheduled_hours*cost["gpu_hour_usd"]/cost["daily_requests"]*1000)
    checks = evaluate()
    assert all(ok for _,ok,_ in checks)
    assert not _frozen_ok()
    score = json.loads((ROOT / "results/score_public.json").read_text())
    assert score["total"] == [67, 67]
    sources = [base / "design.yaml", base / "DESIGN.md", base / "check_design.py", *files]
    out = {"kind": "static_design_arithmetic_cross_manifest_checks_not_deployment",
           "time": time.time(), "valid": True, "s3_checks": [len(checks), len(checks)],
           "script_estimate": score["total"], "frozen_ok": True,
           "source_hash_normalization": "CRLF to LF, matching .gitattributes",
           "source_sha256": {str(p.relative_to(ROOT)).replace('\\','/'): hashlib.sha256(p.read_bytes().replace(b'\r\n',b'\n')).hexdigest() for p in sources},
           "unverified_runtime": ["image/model artifacts", "real GPU cluster", "readiness endpoint implementation",
                                  "Kubernetes API schema/server-side dry-run", "metrics adapter", "production capacity/SLO/prices"]}
    (ROOT / "results/s3_validation.json").write_text(json.dumps(out, indent=2)+"\n", encoding="utf-8", newline="\n")
    print(f"PASS: {len(checks)}/{len(checks)} lab checks; sizing, N+1, evidence, costs, selectors/probes/quota; static checks only.")


if __name__ == "__main__":
    main()
