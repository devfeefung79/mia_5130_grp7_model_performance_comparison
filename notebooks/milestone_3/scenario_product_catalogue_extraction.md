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

All overrides are hypothetical. Each sensitivity changes one baseline parameter.

| Case | Objective | Override | Purpose |
|---|---|---|---|
| 1. Baseline cost | Minimize cost | None | Compare feasible models on inference spend. |
| 2. Baseline quality | Maximize quality | None | Compare feasible models on mean judge quality. |
| 3. Reduced budget | Minimize cost | USD 20 | Tests cost pressure on scheduled catalogue processing. |
| 4. Stricter P95 | Minimize cost | P95 cap of 1.7 s | Tests faster refresh requirements. |
| 5. Stricter quality | Minimize cost | Quality floor of 4.25 | Tests a higher aggregate quality standard that excludes the lowest-cost candidate. |
| 6. Infeasible budget | Minimize cost | USD 7 | Tests a budget below every projected model cost. |

## Expected outputs

Report per-model quality, latency, sample counts and projected monthly inference spend, along with eligibility by constraint. After solver integration, report solver status and the selected model and metrics when a solution is available.

## Results and discussion

Nova Lite has the lowest cost and P95, but it also has the lowest mean judge score. Llama Scout has the highest mean quality and the highest projected cost. Qwen has the lowest median generation latency and the highest P95, so a ranking based on typical latency would tell a different story. The rubric includes output format and hallucination control. Its mean score cannot establish field-level accuracy or batch throughput.

The benchmark has 25 successful generations and 25 successful evaluations per model. The linear-interpolated P95 uses observations near the top of this small sample and offers limited evidence about production tail latency. The analysis retains all successful observations and displays mean, median and maximum alongside P95.

The notebook reports eligibility against the scenario bounds. Optimization results remain pending Kenneth's implementation.

## Proposed solver interface for Kenneth

`solve_model_selection(model_inputs, *, objective, budget_usd, min_quality, max_latency_seconds)`

- `model_inputs` is a pandas DataFrame with one row per model and columns `model_name`, `monthly_cost_usd`, `mean_quality`, and `latency_seconds`. Costs already include monthly volume. Latency is the scenario's chosen generation statistic.
- `objective` is `min_cost` or `max_quality`. All three bounds are inclusive. Use full input precision and agree on any solver-specific scaling or feasibility tolerance.
- Return a plain dict with `status` and `selected_model`. Proposed statuses are `optimal`, `feasible`, `infeasible`, and `unknown`. Return the input model name when a solution is available and `None` otherwise. A feasible status indicates that optimality is still unproven.
- Report ties using the other objective as a secondary criterion, followed by model name if still tied, subject to team agreement. The notebook joins the returned model name to its own benchmark table for reporting.
