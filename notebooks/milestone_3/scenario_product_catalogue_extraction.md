# Product catalogue extraction optimization scenario

## Business problem and context

Select one primary model to extract structured fields from e-commerce product records. Catalogue updates can run in batches, so accuracy and output format matter while individual generations can have more time than live support intake.

## Input data

Read `data/outputs/product_catalogue_extraction_evaluation.csv` for the raw judge scores and `data/outputs/product_catalogue_extraction_results.csv` for the raw generation latency and token counts. The 1–5 quality rubric covers accuracy, completeness, relevance, hallucination control, format compliance.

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
| Request volume | 50,000 requests/month | Represents a monthly batch of new or refreshed product records with one extraction per item. |
| Inference budget | USD 22/month | Accommodates the higher-priced candidates for comparing extraction quality with spend. |
| Minimum mean judge quality | 4.15 / 5 | Keeps a minimum rubric standard for accuracy, completeness and output format while allowing a lower-cost baseline candidate. |
| Generation latency cap | P95 ≤ 2.5 s | Allows more time per generation than live intake and covers the benchmark P95 range for a batch workflow. |

Assume benchmark-like token use, one billed generation per request and a workload-specific budget for direct inference at the stored regional rates.

## Sensitivity analysis

All overrides are hypothetical. Each sensitivity changes one baseline parameter. Budget and volume cases maximize quality, because a tighter budget cannot change a minimum-cost selection unless it excludes the cheapest eligible model.

| Case | Objective | Override | Purpose |
|---|---|---|---|
| 1. Baseline cost | Minimize cost | None | Compare feasible models on inference spend. |
| 2. Baseline quality | Maximize quality | None | Compare feasible models on mean judge quality. |
| 3. Reduced budget | Maximize quality | USD 20 | Tests which quality level a tighter catalogue budget can still afford. |
| 4. Stricter P95 | Maximize quality | P95 cap of 1.7 s | Tests the quality cost of faster refresh requirements. |
| 5. Stricter quality | Minimize cost | Quality floor of 4.25 | Tests a higher aggregate quality standard that excludes the lowest-cost candidate. |
| 6. Infeasible budget | Minimize cost | USD 7 | Tests a budget below every projected model cost. |

## Expected outputs

Report per-model quality, latency, sample counts and projected monthly inference spend, along with eligibility by constraint. Report solver status and the selected model and metrics when a solution is available.

## Results and discussion

Nova Lite has the lowest cost and P95, but it also has the lowest mean judge score. Llama Scout has the highest mean quality and the highest projected cost. Qwen has the lowest median generation latency and the highest P95, so a ranking based on typical latency would tell a different story. The rubric includes output format and hallucination control. Its mean score cannot establish field-level accuracy or batch throughput.

Minimizing cost selects Nova Lite (USD 7.26/month, quality 4.176) and maximizing quality selects Llama Scout (USD 21.11/month, quality 4.512), the largest quality spread of the four workloads (0.34 for about USD 14/month). Budget binds the quality objective: at USD 20 (case 3), Llama Scout and Nemotron (USD 20.04) drop out and Qwen (4.264) is the best feasible model. Latency binds it as well: a 1.7 s P95 cap (case 4) excludes every model except Nova Lite, so the faster refresh target costs 0.34 quality points. A 4.25 floor (case 5) excludes Nova Lite and the cost objective selects Qwen at USD 15.91/month. At USD 7 (case 6) no model is feasible.

The benchmark has 25 successful generations and 25 successful evaluations per model. The linear-interpolated P95 uses observations near the top of this small sample and offers limited evidence about production tail latency. The analysis retains all successful observations and displays mean, median and maximum alongside P95.

## Solver

`solve_model_selection(model_inputs, *, objective, budget_usd, min_quality, max_latency_seconds)` in [google_or_function.py](google_or_function.py) builds the binary integer program above in Google OR-Tools (SCIP backend, CBC fallback).

- `model_inputs` is a pandas DataFrame with one row per model and columns `model_name`, `monthly_cost_usd`, `mean_quality`, and `latency_seconds`. Costs already include monthly volume. Latency is the scenario's chosen generation statistic.
- `objective` is `min_cost` or `max_quality`. All three bounds are inclusive.
- The function returns a dict with `status` (`optimal`, `feasible`, `infeasible` or `unknown`) and `selected_model`, the model whose decision variable x_m equals 1 in the solver's solution, or `None` when no solution exists.
- Ties are broken lexicographically by re-solving: the primary objective is held at its optimum while the other objective is optimized, then by model name.
