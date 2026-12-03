# Customer issue classification optimization scenario

## Business problem and context

Select one primary model to classify incoming e-commerce support inquiries and assess urgency before routing them. Fast turnaround keeps the queue moving, while high-quality classifications reduce reassignment and missed urgent cases.

## Input data

Read `data/outputs/customer_issue_classification_evaluation.csv` for the raw judge scores and `data/outputs/customer_issue_classification_results.csv` for the raw generation latency and token counts. The 1–5 quality rubric covers classification accuracy, urgency assessment, reasoning quality, information handling, format compliance.

Join `data/pricing/bedrock_pricing.csv` by model using the stored us-east-1 rates. Estimate cost per request by multiplying mean input and output tokens by their respective rates and dividing the sum by one million. Multiply by monthly volume to project inference spend. Use unrounded quality, latency and cost for constraint checks.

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

| Planning input | Baseline | Reasoning |
|---|---:|---|
| Request volume | 200,000 requests/month | Represents a high-volume support queue where each inquiry is classified once. |
| Inference budget | USD 36/month | Covers the range of projected baseline spend for the four benchmark models so the quality objective can test the value of higher spend. |
| Minimum mean judge quality | 4.60 / 5 | Requires strong average routing quality on the Milestone 2 rubric. |
| Generation latency cap | P95 ≤ 2.2 s | Sets a short generation-time allowance for live intake while letting the wider-tail model compete at baseline. |

Assume benchmark-like token use, one billed generation per request and a workload-specific budget for direct inference at the stored regional rates.

## Sensitivity analysis

All overrides are hypothetical. Each sensitivity changes one baseline parameter. Budget and volume cases maximize quality, because a tighter budget cannot change a minimum-cost selection unless it excludes the cheapest eligible model.

| Case | Objective | Override | Purpose |
|---|---|---|---|
| 1. Baseline cost | Minimize cost | None | Compare feasible models on inference spend. |
| 2. Baseline quality | Maximize quality | None | Compare feasible models on mean judge quality. |
| 3. Reduced budget | Maximize quality | USD 27 | Tests whether tighter intake funding can still afford the highest-quality model. |
| 4. Stricter P95 | Maximize quality | P95 cap of 2.0 s | Tests whether a faster intake queue can keep the highest-quality model. |
| 5. Stricter quality | Minimize cost | Quality floor of 4.75 | Tests a higher routing standard. |
| 6. Higher volume | Maximize quality | 300,000 requests/month | Tests a surge at the same budget, which prices the highest-quality model out. |
| 7. Infeasible budget | Minimize cost | USD 10 | Tests a budget below every projected model cost. |

## Expected outputs

Report per-model quality, latency, sample counts and projected monthly inference spend, along with eligibility by constraint. Report solver status and the selected model and metrics when a solution is available.

## Results and discussion

Nova Lite has the lowest projected cost and P95, while Nemotron has the highest mean judge score and the longest P95. Qwen has the lowest median generation latency, but its P95 is higher than Nova Lite's. The benchmark's mean score combines classification accuracy, urgency and other rubric criteria. It gives no direct estimate of the rate of urgent misroutes, and several models recorded individual scores well below their means.

At baseline, minimizing cost selects Nova Lite (USD 10.63/month, quality 4.640) and maximizing quality selects Nemotron (USD 35.35/month, quality 4.816), so about USD 25/month buys 0.18 of mean judge score. Budget binds the quality objective: at USD 27 (case 3), or at 300,000 requests (case 6, where Nemotron would cost USD 53.03), Nemotron drops out and Nova Lite is the best feasible model. The P95 cap also binds it: at 2.0 s (case 4), Nemotron's 2.10 s tail excludes it and Nova Lite is selected again. Raising the quality floor to 4.75 (case 5) leaves Nemotron as the only eligible model, so the cost objective has to pay for it. At USD 10 (case 7), no model is feasible because Nova Lite needs USD 10.63. Llama Scout fails the 4.60 floor in every case.

The benchmark has 25 successful generations and 25 successful evaluations per model. The linear-interpolated P95 uses observations near the top of this small sample and offers limited evidence about production tail latency. The analysis retains all successful observations and displays mean, median and maximum alongside P95.

## Solver

`solve_model_selection(model_inputs, *, objective, budget_usd, min_quality, max_latency_seconds)` in [google_or_function.py](google_or_function.py) builds the binary integer program above in Google OR-Tools (SCIP backend, CBC fallback).

- `model_inputs` is a pandas DataFrame with one row per model and columns `model_name`, `monthly_cost_usd`, `mean_quality`, and `latency_seconds`. Costs already include monthly volume. Latency is the scenario's chosen generation statistic.
- `objective` is `min_cost` or `max_quality`. All three bounds are inclusive.
- The function returns a dict with `status` (`optimal`, `feasible`, `infeasible` or `unknown`) and `selected_model`, the model whose decision variable x_m equals 1 in the solver's solution, or `None` when no solution exists.
- Ties are broken lexicographically by re-solving: the primary objective is held at its optimum while the other objective is optimized, then by model name.
