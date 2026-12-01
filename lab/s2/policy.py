"""Section 2 · autoscaling policies.  YOU EDIT THIS FILE (policy_queue).

A policy is called every DECIDE_EVERY seconds with an observation and a dict it may use
as memory. It returns the number of workers it wants (the controller clamps to [MIN, MAX]).

    Obs fields:
      t            seconds since start
      waiting      tasks in the queue, not started
      running      tasks being served right now
      ready        workers that finished cold start and take work
      starting     workers still in cold start (they cost money, serve nothing)
      cpu          mean CPU utilisation of ready workers, 0..1
      cold_s       cold start of one worker, seconds (from your Section 1 result)
      capacity     tasks/s one ready worker can serve
"""
from __future__ import annotations

import math
from dataclasses import dataclass

MIN_WORKERS, MAX_WORKERS = 1, 16
DECIDE_EVERY = 5


@dataclass
class Obs:
    t: float
    waiting: int
    running: int
    ready: int
    starting: int
    cpu: float
    cold_s: float
    capacity: float


def policy_cpu(obs: Obs, mem: dict) -> int:
    """Baseline, shaped like the Kubernetes HPA: desired = ceil(current * metric / target),
    tolerance 10 %, scale-down only after the recommendation has stayed lower for 30 s."""
    target, tol, window = 0.60, 0.10, 30
    current = obs.ready + obs.starting
    ratio = obs.cpu / target
    desired = current if abs(ratio - 1) <= tol else math.ceil(current * ratio)
    hist = mem.setdefault("recs", [])
    hist.append((obs.t, desired))
    mem["recs"] = hist = [(t, d) for t, d in hist if obs.t - t <= window]
    if desired < current:
        desired = max(d for _, d in hist)
    return desired


def policy_queue(obs: Obs, mem: dict) -> int:
    """Project growing backlog through cold start; count pending workers once.

    Keep spare capacity through short idle periods, then halve it gradually.
    No trace/seed access, and no assumption that low IO-worker CPU means idle.
    """
    current = obs.ready + obs.starting
    previous_t = mem.get("previous_t", obs.t)
    previous_q = mem.get("previous_q", obs.waiting)
    elapsed = max(1.0, obs.t - previous_t)
    growth = max(0.0, (obs.waiting - previous_q) / elapsed)
    mem["previous_t"], mem["previous_q"] = obs.t, obs.waiting
    mem.setdefault("last_pressure", obs.t)
    mem.setdefault("last_reduction", obs.t)

    if obs.waiting > 0:
        mem["last_pressure"] = obs.t
        horizon = max(float(DECIDE_EVERY), obs.cold_s)
        projected = obs.waiting + growth * max(0.0, obs.cold_s)
        extra = math.ceil(projected / (max(obs.capacity, 1e-6) * horizon))
        # Compare an absolute target to ready + starting, not current + extra:
        # pending workers can clear future work, but are not ready right now.
        desired = max(current, obs.ready + extra)
    else:
        desired = current
        cooldown = max(2.0 * DECIDE_EVERY, obs.cold_s)
        quiet_since = max(mem["last_pressure"], mem["last_reduction"])
        if obs.starting == 0 and obs.t - quiet_since >= cooldown:
            desired = math.ceil(current / 2)
            if desired < current:
                mem["last_reduction"] = obs.t

    return max(MIN_WORKERS, min(MAX_WORKERS, desired))


POLICIES = {"cpu": policy_cpu, "queue": policy_queue}
