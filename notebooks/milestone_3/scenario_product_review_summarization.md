# Product review summarization optimization scenario

## Business problem and context

Select one primary model to generate product review summaries that preserve sentiment and recurring themes. The planning case assumes scheduled refreshes for customer-facing summaries and balances quality with the recurring inference cost.

## Input data

Read `data/outputs/product_review_summarization_evaluation.csv` for the raw judge scores and `data/outputs/product_review_summarization_results.csv` for the raw generation latency and token counts. The 1–5 quality rubric covers accuracy, completeness, sentiment accuracy, theme identification, conciseness, hallucination control.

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
| Request volume | 75,000 requests/month | Represents a monthly refresh schedule with one generation per summary. |
| Inference budget | USD 12/month | Allows comparison of low-cost and higher-quality options within a recurring refresh allocation. |
| Minimum mean judge quality | 4.84 / 5 | Sets a high standard for customer-facing summaries while keeping the lower-cost benchmark option in consideration. |
| Generation latency cap | P95 ≤ 1.75 s | Keeps generation responsive and allows comparison across the measured tail latencies. |

Assume benchmark-like token use, one billed generation per request and a workload-specific budget for direct inference at the stored regional rates.

## Sensitivity analysis

All overrides are hypothetical. Each sensitivity changes one baseline parameter. Budget and volume cases maximize quality, because a tighter budget cannot change a minimum-cost selection unless it excludes the cheapest eligible model.

| Case | Objective | Override | Purpose |
|---|---|---|---|
| 1. Baseline cost | Minimize cost | None | Compare feasible models on inference spend. |
| 2. Baseline quality | Maximize quality | None | Compare feasible models on mean judge quality. |
| 3. Reduced budget | Maximize quality | USD 11.30 | Tests a budget that prices out the highest-quality model but still allows a higher-quality alternative to the cheapest model. |
| 4. Stricter P95 | Minimize cost | P95 cap of 1.5 s | Tests a quicker refresh target that rules out the two lower-cost baseline candidates. |
| 5. Stricter quality | Minimize cost | Quality floor of 4.87 | Tests a higher bar for summaries shown to customers. |
| 6. Infeasible budget | Minimize cost | USD 4 | Tests a budget below every projected model cost. |

## Expected outputs

Report per-model quality, latency, sample counts and projected monthly inference spend, along with eligibility by constraint. Report solver status and the selected model and metrics when a solution is available.

## Results and discussion

Nova Lite is the least expensive model. Qwen has the lowest median generation latency. Llama Scout has the highest mean judge score and the lowest P95, with slightly higher projected cost than Qwen. All four models' observed judge scores ranged from 4.67 to 5.00, so the small mean differences are sensitive to the benchmark sample and rubric.

Minimizing cost selects Nova Lite (USD 4.51/month, quality 4.846) and maximizing quality selects Llama Scout (USD 11.53/month, quality 4.893). At USD 11.30 (case 3), Llama Scout drops out and Qwen (4.880, USD 11.22/month) is the best feasible model. A 1.5 s P95 cap (case 4) excludes Nova Lite and Qwen, so the cost objective selects Llama Scout at 2.6 times Nova Lite's spend. A 4.87 floor (case 5) selects Qwen. At USD 4 (case 6) no model is feasible. The spread in mean quality is under 0.05 points, so Nova Lite is defensible unless the latency target matters.

The benchmark has 25 successful generations and 25 successful evaluations per model. The linear-interpolated P95 uses observations near the top of this small sample and offers limited evidence about production tail latency. The analysis retains all successful observations and displays mean, median and maximum alongside P95.

## Solver

`solve_model_selection(model_inputs, *, objective, budget_usd, min_quality, max_latency_seconds)` in [google_or_function.py](google_or_function.py) builds the binary integer program above in Google OR-Tools (SCIP backend, CBC fallback).

- `model_inputs` is a pandas DataFrame with one row per model and columns `model_name`, `monthly_cost_usd`, `mean_quality`, and `latency_seconds`. Costs already include monthly volume. Latency is the scenario's chosen generation statistic.
- `objective` is `min_cost` or `max_quality`. All three bounds are inclusive.
- The function returns a dict with `status` (`optimal`, `feasible`, `infeasible` or `unknown`) and `selected_model`, the model whose decision variable x_m equals 1 in the solver's solution, or `None` when no solution exists.
- Ties are broken lexicographically by re-solving: the primary objective is held at its optimum while the other objective is optimized, then by model name.
