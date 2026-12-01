"""CP4 correctness and deterministic replay checks; no raw CLI results are changed."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest

from lab.common import ROOT
from lab.s2.distdata import parcels
from lab.s2.policy import MAX_WORKERS, MIN_WORKERS, Obs, policy_cpu, policy_queue
from lab.s2.shard import shard_key, shard_of
from lab.s2.sim import replay
from lab.s2.trace import trace


class ShardChecks(unittest.TestCase):
    def test_full_ids_distinguish_parcels_in_one_depot(self):
        self.assertNotEqual(shard_key("HCM-0001-0000001"),
                            shard_key("HCM-0001-0000002"))

    def test_hash_seed_does_not_change_assignments(self):
        code = ("import json; from lab.s2.shard import shard_key,shard_of; "
                "print(json.dumps([shard_of(shard_key(p),7) for p in "
                "['HCM-0001-0000001','HN-0020-0000100','DN-0005-0000200']]))")
        outputs = []
        for salt in ("1", "97", "random"):
            env = dict(os.environ, PYTHONHASHSEED=salt)
            outputs.append(subprocess.check_output([sys.executable, "-c", code],
                                                   cwd=ROOT, env=env, timeout=15))
        self.assertEqual(outputs[0], outputs[1])
        self.assertEqual(outputs[1], outputs[2])

    def test_multiple_datasets_and_worker_counts(self):
        for seed in (1, 17, 101):
            ids = parcels(seed=seed)
            for n in (1, 2, 4, 8):
                counts = [0] * n
                for parcel in ids:
                    rank = shard_of(shard_key(parcel), n)
                    self.assertTrue(0 <= rank < n)
                    counts[rank] += 1
                self.assertEqual(sum(counts), len(ids))
                self.assertLessEqual(max(counts)/(len(ids)/n), 1.25)

    def test_nonpositive_worker_count(self):
        for n in (0, -1):
            with self.assertRaises(ValueError):
                shard_of("parcel", n)


def observation(t, waiting=0, ready=1, starting=0, cold_s=10):
    return Obs(t, waiting, 0, ready, starting, 0.0, cold_s, 8.0)


class PolicyChecks(unittest.TestCase):
    def test_queue_pressure_scales_up_even_with_zero_cpu(self):
        self.assertGreater(policy_queue(observation(0, waiting=80), {}), 1)

    def test_pending_workers_are_not_requested_twice(self):
        mem = {}
        for t in (0, 5):
            self.assertEqual(policy_queue(observation(t, waiting=80, starting=5,
                                                     cold_s=40), mem), 6)

    def test_pending_workers_are_not_cancelled_during_cold_start(self):
        mem = {"last_pressure": 0, "last_reduction": 0}
        self.assertEqual(policy_queue(observation(100, starting=3, cold_s=40), mem), 4)

    def test_quiet_period_and_gradual_scale_down(self):
        mem = {}
        self.assertEqual(policy_queue(observation(0, ready=8), mem), 8)
        self.assertEqual(policy_queue(observation(5, ready=8), mem), 8)
        self.assertEqual(policy_queue(observation(10, ready=8), mem), 4)
        self.assertEqual(policy_queue(observation(15, ready=4), mem), 4)
        self.assertEqual(policy_queue(observation(20, ready=4), mem), 2)

    def test_target_bounds(self):
        self.assertEqual(policy_queue(observation(0, waiting=1_000_000), {}), MAX_WORKERS)
        self.assertEqual(policy_queue(observation(0, ready=0), {}), MIN_WORKERS)


def replay_validation():
    ref = json.loads((ROOT / "grader/reference_costs.json").read_text())["costs"]
    rows = []
    for seed in (11, 12, 13, 101, 202, 303):
        for cold in (10, 40):
            a = replay(policy_cpu, seed, cold)
            b = replay(policy_queue, seed, cold)
            expected = sum(trace(seed, 90))
            assert a["served"] == b["served"] == expected
            assert b["cost"] < a["cost"]
            for r in (a, b):
                assert r["cost"] == r["worker_seconds"] + 0.2*r["late_task_seconds"]
                assert r["timeline"][-1]["waiting"] == 0
                assert all(MIN_WORKERS <= p["ready"]+p["starting"] <= MAX_WORKERS
                           for p in r["timeline"])
            key = f"{seed}/{cold}"
            ratio = b["cost"]/ref[key] if key in ref else None
            if ratio is not None:
                assert ratio <= 1.25
            rows.append({"seed": seed, "cold_s": cold,
                         "cpu": {k:v for k,v in a.items() if k != "timeline"},
                         "queue": {k:v for k,v in b.items() if k != "timeline"},
                         "public_reference_cost": ref.get(key),
                         "queue_to_public_reference_ratio": ratio})
    return rows


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    checked = unittest.TextTestRunner(verbosity=2).run(suite)
    if not checked.wasSuccessful():
        raise SystemExit(1)
    rows = replay_validation()
    out = {"kind": "correctness_checks_and_deterministic_replays_not_live",
           "time": time.time(), "unit_checks_passed": checked.testsRun,
           "valid": True,
           "source_hash_normalization": "CRLF to LF, matching .gitattributes",
           "source_sha256": {name: hashlib.sha256((ROOT/name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                             for name in ("lab/s2/shard.py", "lab/s2/policy.py")},
           "replays": rows}
    target = ROOT / "results/s2/cp4_validation.json"
    target.write_text(json.dumps(out, indent=2)+"\n", encoding="utf-8", newline="\n")
    print(f"PASS: {checked.testsRun} checks, {len(rows)} replay comparisons; {target.relative_to(ROOT)}")
