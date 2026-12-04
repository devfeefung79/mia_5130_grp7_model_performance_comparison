"""Continuous request allocation with the OR-Tools GLOP LP solver."""

from math import isfinite

import numpy as np
import pandas as pd
from ortools.linear_solver import pywraplp

REQUEST_TOL = 1e-6
METRIC_TOL = 1e-9


def solve_request_routing(
    matrix, volumes, *, budget_usd, min_quality, max_latency_seconds,
    capacity, disabled_models=(),
):
    """Minimize monthly inference cost using full-precision continuous allocations.

    matrix contains one row per available request_type/model_name pair with
    cost_per_request (USD), quality (1-5), and p95_latency_seconds.
    volumes, min_quality and max_latency_seconds are mappings by request type.
    capacity maps each model to monthly requests. disabled_models overrides
    those models' capacity to zero. Missing or slow pairs cannot carry volume.
    Unsolved problems return a status and allocation=None.
    """
    metric_columns = ["cost_per_request", "quality", "p95_latency_seconds"]
    pairs = matrix.set_index(["request_type", "model_name"])[metric_columns]
    if not pairs.index.is_unique:
        raise ValueError("Input matrix contains duplicate request-type/model pairs.")
    models = set(pairs.index.get_level_values("model_name"))
    types = set(volumes)
    if not types or types != set(pairs.index.get_level_values("request_type")):
        raise ValueError("Volumes must cover exactly the matrix request types.")
    if set(min_quality) != types or set(max_latency_seconds) != types:
        raise ValueError("Provide quality and latency limits for each request type.")
    disabled = set(disabled_models)
    if set(capacity) != models or not disabled <= models:
        raise ValueError("Provide capacities and outage IDs for the matrix models.")
    limits = [budget_usd, *volumes.values(), *capacity.values(), *max_latency_seconds.values()]
    if any(not isfinite(v) or v < 0 for v in limits) or not all(v > 0 for v in volumes.values()):
        raise ValueError("Limits must be finite and nonnegative, and demand must be positive.")
    if any(not 1 <= value <= 5 for value in min_quality.values()):
        raise ValueError("Quality floors must be between 1 and 5.")
    if (
        not np.isfinite(pairs).all().all()
        or not pairs["quality"].between(1, 5).all()
        or pairs[["p95_latency_seconds", "cost_per_request"]].lt(0).any().any()
    ):
        raise ValueError("Invalid input matrix metrics.")

    effective_capacity = {m: 0 if m in disabled else cap for m, cap in capacity.items()}
    solver = pywraplp.Solver.CreateSolver("GLOP")
    if solver is None:
        raise RuntimeError("The installed OR-Tools package does not provide GLOP.")

    # Create variables only for eligible pairs. Absent variables have zero flow.
    flows = {
        (r, m): solver.NumVar(0, solver.infinity(), f"x[{r},{m}]")
        for (r, m), row in pairs.iterrows()
        if row["p95_latency_seconds"] <= max_latency_seconds[r]
    }
    for r, demand in volumes.items():
        solver.Add(solver.Sum(v for (kind, _), v in flows.items() if kind == r) == demand)
        solver.Add(
            solver.Sum(pairs.at[key, "quality"] * v for key, v in flows.items() if key[0] == r)
            >= min_quality[r] * demand
        )
    for m, cap in effective_capacity.items():
        solver.Add(solver.Sum(v for (_, model), v in flows.items() if model == m) <= cap)
    cost = solver.Sum(pairs.at[key, "cost_per_request"] * v for key, v in flows.items())
    solver.Add(cost <= budget_usd)
    solver.Minimize(cost)

    code = solver.Solve()
    names = {
        solver.OPTIMAL: "optimal", solver.FEASIBLE: "feasible",
        solver.INFEASIBLE: "infeasible", solver.UNBOUNDED: "unbounded",
        solver.ABNORMAL: "abnormal", solver.NOT_SOLVED: "not_solved",
    }
    result = {"status": names.get(code, "unknown"), "allocation": None}
    if code not in (solver.OPTIMAL, solver.FEASIBLE):
        return result
    if not solver.VerifySolution(REQUEST_TOL, False):
        raise RuntimeError("GLOP returned a solution outside the verification tolerance.")

    allocation = pairs.reset_index()
    allocation["requests"] = [
        flows[key].solution_value() if key in flows else 0.0 for key in pairs.index
    ]
    allocation["cost_usd"] = allocation["requests"] * allocation["cost_per_request"]
    allocation["quality_points"] = allocation["requests"] * allocation["quality"]
    by_type = allocation.groupby("request_type").agg(
        served=("requests", "sum"), quality_points=("quality_points", "sum")
    )
    by_type["demand"] = pd.Series(volumes)
    by_type["mean_quality"] = by_type.pop("quality_points") / by_type["demand"]
    by_type["quality_floor"] = pd.Series(min_quality)
    by_type["demand_met"] = by_type["served"].sub(by_type["demand"]).abs().le(REQUEST_TOL)
    by_type["quality_met"] = by_type["mean_quality"].ge(by_type["quality_floor"] - METRIC_TOL)

    by_model = allocation.groupby("model_name")["requests"].sum().to_frame()
    by_model["capacity"] = pd.Series(effective_capacity)
    by_model["utilization_pct"] = 100 * by_model["requests"] / by_model["capacity"].replace(0, np.nan)
    by_model["capacity_met"] = by_model["requests"].le(by_model["capacity"] + REQUEST_TOL)
    total_cost = float(allocation["cost_usd"].sum())
    slow_pairs = allocation["p95_latency_seconds"].gt(allocation["request_type"].map(max_latency_seconds))
    checks = {
        "demand": bool(by_type["demand_met"].all()),
        "quality": bool(by_type["quality_met"].all()),
        "capacity": bool(by_model["capacity_met"].all()),
        "latency": bool(allocation.loc[slow_pairs, "requests"].abs().le(REQUEST_TOL).all()),
        "budget": total_cost <= budget_usd + METRIC_TOL,
        "nonnegative_flow": bool(allocation["requests"].ge(-REQUEST_TOL).all()),
    }
    return {
        **result, "allocation": allocation, "by_type": by_type, "by_model": by_model,
        "total_cost_usd": total_cost,
        "avg_quality": float(allocation["quality_points"].sum() / sum(volumes.values())),
        "checks": checks, "iterations": solver.iterations(),
    }
