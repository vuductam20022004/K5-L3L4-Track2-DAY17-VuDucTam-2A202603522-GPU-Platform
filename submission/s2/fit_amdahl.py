"""Derive an Amdahl fit from the unmodified CLI scaling result (stdlib only)."""
import hashlib
import json
import math
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[2]
    source = root / "results/s2/scale_w1_processes.json"
    raw = source.read_bytes()
    measured = json.loads(raw)
    times = {int(n): float(t) for n, t in measured["seconds"].items()}
    if 1 not in times or len(times) < 2 or any(t <= 0 for t in times.values()):
        raise ValueError("Need positive timings including n=1 and at least one n>1")
    # T(n)/T(1) = 1/n + s*(1 - 1/n). Ordinary least squares in
    # normalised time, with T(1) fixed to this experiment's one-process run.
    xs = [1 - 1/n for n in sorted(times) if n != 1]
    ys = [times[n]/times[1] - 1/n for n in sorted(times) if n != 1]
    s_raw = sum(x*y for x, y in zip(xs, ys)) / sum(x*x for x in xs)
    s = min(1.0, max(0.0, s_raw))
    points = []
    for n, seconds in sorted(times.items()):
        fitted = times[1] * (s + (1-s)/n)
        points.append({"n": n, "seconds": seconds,
                       "speedup": times[1]/seconds,
                       "efficiency": times[1]/seconds/n,
                       "fitted_seconds": fitted,
                       "residual_seconds": seconds-fitted})
    out = {"kind": "derived_fit_not_raw_benchmark",
           "source": "results/s2/scale_w1_processes.json",
           # Git stores text as LF; the frozen CLI writes CRLF on Windows.
           # Hash canonical LF bytes so evidence survives a clean clone.
           "source_sha256": hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest(),
           "source_hash_normalization": "CRLF to LF, matching .gitattributes",
           "method": "OLS in T(n)/T(1), fixed measured T(1), constrained 0<=s<=1",
           "s_unconstrained": s_raw, "s": s,
           "asymptotic_speedup_model_only": 1/s if s > 0 else None,
           "rmse_seconds": math.sqrt(sum(p["residual_seconds"]**2 for p in points)/len(points)),
           "points": points}
    text = json.dumps(out, indent=2, allow_nan=False) + "\n"
    (root / "results/s2/amdahl_w1_fit.json").write_text(text, encoding="utf-8", newline="\n")
    print(text, end="")


if __name__ == "__main__":
    main()
