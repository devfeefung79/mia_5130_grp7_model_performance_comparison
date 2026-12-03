"""Google OR-Tools implementation of the workload model-selection problem."""


def solve_model_selection(
    model_inputs, *, objective, budget_usd, min_quality, max_latency_seconds
):
    """Choose one feasible model by minimum cost or maximum quality.

    The selection is read from the solver's own decision variables. Ties are
    broken lexicographically by re-solving: first on the primary objective,
    then on the other objective with the primary held at its optimum, then by
    model name.
    """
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
    data = data.sort_values("model_name", kind="stable").reset_index(drop=True)

    solver = pywraplp.Solver.CreateSolver("SCIP") or pywraplp.Solver.CreateSolver("CBC")
    if solver is None:
        raise RuntimeError("No OR-Tools MIP backend is available (SCIP or CBC)")

    choices = [solver.BoolVar(f"x_{name}") for name in data["model_name"]]

    def weighted(column):
        return solver.Sum(float(value) * choice for value, choice in zip(data[column], choices))

    solver.Add(solver.Sum(choices) == 1, "select_one")
    solver.Add(weighted("monthly_cost_usd") <= budget_usd, "budget")
    solver.Add(weighted("mean_quality") >= min_quality, "quality_floor")
    solver.Add(weighted("latency_seconds") <= max_latency_seconds, "latency_cap")

    # Lexicographic objectives: (expression, maximize?)
    name_rank = solver.Sum(float(rank) * choice for rank, choice in enumerate(choices))
    if objective == "min_cost":
        stages = [(weighted("monthly_cost_usd"), False), (weighted("mean_quality"), True)]
    else:
        stages = [(weighted("mean_quality"), True), (weighted("monthly_cost_usd"), False)]
    stages.append((name_rank, False))

    first_status = None
    for stage, (expression, maximize) in enumerate(stages):
        solver.Maximize(expression) if maximize else solver.Minimize(expression)
        status = solver.Solve()
        if stage == 0:
            first_status = status
            if status not in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
                return {"status": "infeasible" if status == pywraplp.Solver.INFEASIBLE
                        else "unknown", "selected_model": None}
        elif status not in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
            break  # keep the previous stage's solution values
        # Read the solution before changing the model.
        selected = max(range(len(choices)), key=lambda i: choices[i].solution_value())
        best = solver.Objective().Value()
        tolerance = 1e-9 * max(1.0, abs(best))
        solver.Add(expression >= best - tolerance if maximize else expression <= best + tolerance)

    return {
        "status": "optimal" if first_status == pywraplp.Solver.OPTIMAL else "feasible",
        "selected_model": data.loc[selected, "model_name"],
    }
