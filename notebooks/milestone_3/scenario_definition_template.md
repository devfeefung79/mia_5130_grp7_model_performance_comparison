# Workload scenario definition template

## Business problem and context

- Describe the workload and who waits for or uses the output.
- State the decision to select one primary model for the workload over a defined planning period.
- Specify what the budget covers and whether humans review outputs.

## Input data

Record the workload identifier, benchmark filenames, model IDs, pricing region, and units. Use successful evaluation rows for mean judge quality and successful generation rows for token and generation latency statistics. Record sample counts and the scoring rubric. Join stored input and output prices by model and region, and divide by one million when applying USD-per-million-token rates. Calculate projected monthly inference cost as monthly request volume times estimated cost per request. Use unrounded values for optimization.

## Decision variables, objectives, and constraints

Let M be the set of candidate models. For each model m in M, x_m indicates selection, c_m is projected monthly inference cost, q_m is unrounded mean judge quality, and l_m is the chosen generation latency statistic. Let B be the monthly budget in USD, Q the minimum mean quality, and L the latency cap in seconds.

```text
x_m ∈ {0, 1} for every candidate
Σ(m ∈ M) x_m = 1
Σ(m ∈ M) c_m x_m ≤ B
Σ(m ∈ M) q_m x_m ≥ Q
Σ(m ∈ M) l_m x_m ≤ L

Minimize Σ(m ∈ M) c_m x_m in cost mode.
Maximize Σ(m ∈ M) q_m x_m in quality mode.
```

This formulation solves one workload at a time with its own configurable budget. A shared portfolio budget would require a combined model with one selection constraint per workload and a single spend constraint summing costs across workloads.

## Hypothetical business assumptions and reasoning

| Planning input | Value and units | Business justification |
|---|---|---|
| Request volume | [requests/month] | [workload size and period] |
| Inference budget | [USD/month] | [affordability and scope] |
| Minimum mean quality | [rubric units] | [acceptable output standard] |
| Latency metric and cap | [statistic and seconds] | [workflow wait requirement] |

Record any assumptions about a stable request mix, token usage, pricing, and one generation per request. Keep assumptions separate from benchmark observations.

## Sensitivity analysis

Run both objectives at baseline. Change one planning input at a time to isolate its effect, and pair each change with the objective under which it can alter the selection (for example, maximize quality for budget cases). Include scenarios relevant to the workload, a deliberately infeasible case, and alternate latency statistics where useful. Keep recorded observations intact.

## Expected outputs

Show the per-model input table, projected spend, per-constraint eligibility, and solver status and selected model for each scenario. Include the chosen model's quality, latency and cost when available.

## Results and discussion

Explain the trade-offs, which bounds bind in each case, ties and infeasibility. Describe measurement and extrapolation limits.

## Solver

`solve_model_selection(model_inputs, *, objective, budget_usd, min_quality, max_latency_seconds)` in [google_or_function.py](google_or_function.py) builds the binary integer program above in Google OR-Tools (SCIP backend, CBC fallback).

- `model_inputs` is a pandas DataFrame with one row per model and columns `model_name`, `monthly_cost_usd`, `mean_quality`, and `latency_seconds`. Costs already include monthly volume. Latency is the scenario's chosen generation statistic.
- `objective` is `min_cost` or `max_quality`. All three bounds are inclusive.
- The function returns a dict with `status` (`optimal`, `feasible`, `infeasible` or `unknown`) and `selected_model`, the model whose decision variable x_m equals 1 in the solver's solution, or `None` when no solution exists.
- Ties are broken lexicographically by re-solving: the primary objective is held at its optimum while the other objective is optimized, then by model name.
