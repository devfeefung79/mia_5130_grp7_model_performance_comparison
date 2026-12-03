# Customer response drafting optimization scenario

## Business problem and context

Select one primary Bedrock model to draft replies to e-commerce customer enquiries. The planning scenario assumes an agent reviews each draft. The decision balances draft quality, agent wait time, and direct inference spend.

## Input data

Use the drafting files in `data/outputs/`. The raw `customer_response_drafting_evaluation.csv` supplies successful judge scores and `customer_response_drafting_results.csv` supplies successful generation latency and input/output tokens. Each model has 25 successful generation and 25 successful evaluation observations. The comparison CSV provides a rounded Milestone 2 cross-check. The workload rubric scores relevance, empathy, professionalism, helpfulness, policy compliance, and factuality on a 1–5 scale.

Join `data/pricing/bedrock_pricing.csv` by model using the stored us-east-1 rates. Estimated monthly cost equals request volume times (mean input tokens × input price + mean output tokens × output price) divided by one million. Use unrounded mean scores and statistics in the formulation.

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
| Monthly request volume | 100,000 | Planning scale for a high-volume support queue and a fixed period for spend comparisons. |
| Monthly inference budget | USD 35 | Drafting-specific allocation sized near the upper end of estimated baseline model spend, with room to test tighter limits. |
| Minimum mean judge quality | 4.98 / 5 | High bar for customer-facing drafts across the benchmark rubric. |
| Generation latency cap | P95 ≤ 2.5 s | Allows a short wait for most drafts in an agent workflow. |

Assume one billed generation per request and benchmark-like token use at the stored rates. The budget covers direct inference for drafting. Agent review, retries, taxes and other workloads are outside this estimate.

## Sensitivity analysis

All overrides are hypothetical. Unlisted settings retain their baseline values. Budget and volume cases maximize quality, because a tighter budget cannot change a minimum-cost selection unless it excludes the cheapest eligible model.

| Case | Objective | Override |
|---|---|---|
| 1. Baseline cost | Minimize cost | None |
| 2. Baseline quality | Maximize quality | None |
| 3. Reduced budget | Maximize quality | USD 20 |
| 4. Stricter P95 | Minimize cost | P95 cap of 2.0 s |
| 5. Stricter quality | Minimize cost | Quality floor of 4.99 |
| 6. Infeasible budget | Minimize cost | USD 10 |
| 7. Latency statistic comparison | Minimize cost | Apply the same 2.5 s cap to mean and median in separate runs, and use case 1 as the P95 reference. |

## Expected outputs

Show all candidate models, projected spend, quality, mean/median/P95/maximum generation latency and sample counts. For each scenario, show per-constraint eligibility, solver status, and selected model with its cost, quality and constrained latency when a solution is available.

## Results and discussion

Nova Lite's 25 successful generations have a mean of 4.0443 s, median of 1.5870 s, linear-interpolated P95 of 2.2238 s, and maximum of 62.2375 s. The second-slowest call was 2.2632 s. All 25 observations contribute to the analysis. For this sample size, the interpolated P95 falls between the third- and second-slowest observations, so the maximum can be high while P95 remains below the planning cap. A sample of 25 gives limited evidence about rare delays or production service levels. Report the maximum beside P95 and compare how the latency statistic changes eligibility. The benchmark does not establish the cause of the slow call.

At baseline only Nova Lite (4.9868) and Qwen (4.9932) meet the 4.98 quality floor. Minimizing cost selects Nova Lite at USD 15.06/month and maximizing quality selects Qwen at USD 31.93/month. The 0.0064 quality gap amounts to 0.16 rubric points summed over 25 drafts, well within judge noise, so the practical difference between the two is latency rather than quality. Cutting the budget to USD 20 (case 3) removes Qwen and the quality objective falls back to Nova Lite. Latency drives the decision: Nova Lite passes a 2.5 s cap on P95 (2.22 s) and median (1.59 s), but fails a 2.0 s P95 cap (case 4) and a 2.5 s cap on the mean (case 7a, 4.04 s, inflated by the 62 s call). Both cases switch to Qwen at roughly twice the spend. The 4.99 floor (case 5) also selects Qwen, but it rests on the 0.0064 gap. At USD 10 (case 6) no model is feasible.

## Solver

`solve_model_selection(model_inputs, *, objective, budget_usd, min_quality, max_latency_seconds)` in [google_or_function.py](google_or_function.py) builds the binary integer program above in Google OR-Tools (SCIP backend, CBC fallback).

- `model_inputs` is a pandas DataFrame with one row per model and columns `model_name`, `monthly_cost_usd`, `mean_quality`, and `latency_seconds`. Costs already include monthly volume. Latency is the scenario's chosen generation statistic.
- `objective` is `min_cost` or `max_quality`. All three bounds are inclusive.
- The function returns a dict with `status` (`optimal`, `feasible`, `infeasible` or `unknown`) and `selected_model`, the model whose decision variable x_m equals 1 in the solver's solution, or `None` when no solution exists.
- Ties are broken lexicographically by re-solving: the primary objective is held at its optimum while the other objective is optimized, then by model name.
