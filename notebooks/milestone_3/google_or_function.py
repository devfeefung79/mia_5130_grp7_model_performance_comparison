"""Google OR-Tools implementation of the workload model-selection problem."""


def solve_model_selection(
    model_inputs, *, objective, budget_usd, min_quality, max_latency_seconds
):
    """Choose one feasible model by minimum cost or maximum quality."""
    import math

    import pandas as pd
    try:
        from ortools.linear_solver import pywraplp
    except ImportError as exc:
        raise ImportError(
            "OR-Tools is required; install project dependencies with "
            "'python -m pip install -r requirements.txt'."
        ) from exc

    if objective not in {"min_cost", "max_quality"}:
        raise ValueError("objective must be 'min_cost' or 'max_quality'")

    columns = ["model_name", "monthly_cost_usd", "mean_quality", "latency_seconds"]
    missing = set(columns) - set(model_inputs.columns)
    if missing:
        raise ValueError(f"model_inputs is missing columns: {', '.join(sorted(missing))}")
    if model_inputs.empty:
        return {"status": "infeasible", "selected_model": None}

    data = model_inputs[columns].copy()
    if data[columns].isna().any().any() or data["model_name"].duplicated().any():
        raise ValueError("model_inputs must have non-null values and unique model names")
    for column in columns[1:]:
        data[column] = pd.to_numeric(data[column], errors="raise")
        if not data[column].map(math.isfinite).all():
            raise ValueError(f"{column} must contain finite values")
    for name, value in (("budget_usd", budget_usd), ("min_quality", min_quality),
                        ("max_latency_seconds", max_latency_seconds)):
        if not math.isfinite(value):
            raise ValueError(f"{name} must be finite")

    solver = pywraplp.Solver.CreateSolver("SCIP") or pywraplp.Solver.CreateSolver("CBC")
    if solver is None:
        raise RuntimeError("No OR-Tools MIP backend is available (SCIP or CBC)")

    choices = [solver.BoolVar(f"model_{i}") for i in range(len(data))]
    solver.Add(sum(choices) == 1)
    solver.Add(sum(row.monthly_cost_usd * choice for row, choice in zip(data.itertuples(), choices)) <= budget_usd)
    solver.Add(sum(row.mean_quality * choice for row, choice in zip(data.itertuples(), choices)) >= min_quality)
    solver.Add(sum(row.latency_seconds * choice for row, choice in zip(data.itertuples(), choices)) <= max_latency_seconds)

    metric = "monthly_cost_usd" if objective == "min_cost" else "mean_quality"
    coefficients = data[metric].tolist()
    primary = solver.Objective()
    for coefficient, choice in zip(coefficients, choices):
        primary.SetCoefficient(choice, float(coefficient))
    primary.SetMinimization() if objective == "min_cost" else primary.SetMaximization()

    status = solver.Solve()
    if status not in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
        return {"status": "infeasible" if status == pywraplp.Solver.INFEASIBLE else "unknown",
                "selected_model": None}

    eligible = data.loc[
        data["monthly_cost_usd"].le(budget_usd)
        & data["mean_quality"].ge(min_quality)
        & data["latency_seconds"].le(max_latency_seconds)
    ]
    secondary = "mean_quality" if objective == "min_cost" else "monthly_cost_usd"
    ranked = eligible.sort_values(
        [metric, secondary, "model_name"],
        ascending=[objective == "min_cost", objective == "max_quality", True],
        kind="stable",
    )
    return {
        "status": "optimal" if status == pywraplp.Solver.OPTIMAL else "feasible",
        "selected_model": ranked.iloc[0]["model_name"],
    }
