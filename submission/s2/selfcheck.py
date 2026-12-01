"""Run only the public S1/S2 scripted checks, safely under Windows spawn."""
import json

from lab.common import RESULTS, now
from grader.evaluate import _frozen_ok, _s1, _s2


def main():
    bad = _frozen_ok()
    if bad:
        raise SystemExit(f"FROZEN files changed: {bad}")
    out = {"kind": "public_script_estimate_only_S1_S2_not_TA_or_hidden_seeds",
           "time": now(), "frozen_ok": True}
    for name, check in (("s1", _s1), ("s2", _s2)):
        points = {}
        check(points)
        maximum = sum(v[0] for v in points.values())
        got = sum(v[1] for v in points.values())
        out[name] = {"got": got, "max": maximum,
                     "items": {k: {"got": v[1], "max": v[0]} for k,v in points.items()}}
        for key, (mx, g) in points.items():
            if mx:
                print(f"{g}/{mx} {key}")
        print(f"{name}: {got}/{maximum} public script estimate")
    (RESULTS / "s2/public_selfcheck.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False)+"\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
