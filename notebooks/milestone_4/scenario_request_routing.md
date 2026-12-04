# Milestone 4 request-routing scenario definition

## Business context

A hypothetical e-commerce business runs four Bedrock workloads and must serve 425,000 monthly requests. Milestone 3 picked one model per workload under separate budgets. Milestone 4 can split each difficulty group among models under a shared budget and shared model capacities.

## Input data and methodology

The builder joins successful Milestone 2 generation and evaluation records one-to-one on model ID and input. It verifies that each benchmark item maps consistently to its product ID and appears once for each of the four models. For each workload, the four-model mean judge score below the workload median defines a hard item. Scores at the median or above define easy items.

| Workload | Easy / hard items out of 25 | Easy / hard monthly volume |
|---|---:|---:|
| Customer issue classification | 13 / 12 | 104,000 / 96,000 |
| Customer response drafting | 18 / 7 | 72,000 / 28,000 |
| Product catalogue extraction | 13 / 12 | 26,000 / 24,000 |
| Product review summarization | 13 / 12 | 39,000 / 36,000 |

Monthly volumes use the observed group proportions. The builder joins the stored us-east-1 prices by model and calculates per-request cost as (input tokens × input rate + output tokens × output rate) / 1,000,000. The 32 model/type rows include mean cost, mean judge quality, linear-interpolated generation P95, sample count, and mean, median and maximum generation latency.

## Decision variables, objective and constraints

Let R be the request types and M the models. For each pair, x[r,m] is the continuous monthly allocation, c[r,m] is USD per request, q[r,m] is mean judge quality, and l[r,m] is measured generation P95 in seconds.

```text
Minimize  sum(r,m) c[r,m] x[r,m]

sum(m) x[r,m] = V[r]                  for every request type r
sum(m) q[r,m] x[r,m] >= Q[r] V[r]     for every request type r
x[r,m] = 0                            if l[r,m] > L[r]
sum(r) x[r,m] <= Cap[m]               for every model m
sum(r,m) c[r,m] x[r,m] <= B
x[r,m] >= 0
```

Demand V ensures every request is served. The quality floor Q protects each group separately. L screens each model/type pair by P95. Model capacity Cap represents shared quota, and B is the shared monthly budget.

## Hypothetical baseline assumptions

| Workload | Requests/month | Mean quality floor / 5 | P95 cap (seconds) |
|---|---:|---:|---:|
| Issue classification | 200,000 | 4.60 | 2.20 |
| Response drafting | 100,000 | 4.95 | 2.50 |
| Catalogue extraction | 50,000 | 4.20 | 2.50 |
| Review summarization | 75,000 | 4.80 | 1.75 |

The workload volumes carry forward the Milestone 3 planning scale. The guide's floors apply separately to easy and hard requests, so strong easy-item performance cannot compensate for hard-item performance. Drafting and review summarization keep high quality floors for customer-facing outputs, and extraction keeps more generation time than live intake. Some floors and caps differ from Milestone 3 because this scenario applies service targets by type.

The $80 shared budget covers direct monthly inference and allows some contingency. The hypothetical model quotas represent finite provider throughput and apply across all request types.

| Model | Requests/month |
|---|---:|
| Nova Lite | 200,000 |
| Qwen3 32B | 150,000 |
| NVIDIA Nemotron Nano 12B | 120,000 |
| Llama 4 Scout 17B | 120,000 |

## Disruption definition

The disruption notebook reruns the baseline, identifies its largest model allocation, and keeps 40% of that model's normal capacity. Exact ties use ascending model ID. With the checked-in inputs, Nova Lite receives 200,000 requests in the baseline, so its cap falls to 80,000. The matrix, demand, objective, budget, service targets and other model capacities are identical. A zero-capacity stress check leaves 390,000 slots for 425,000 requests and is infeasible.

## Expected outputs and benchmark limitations

Each notebook displays the input matrix, allocation, weighted mean quality, capacity utilization, monthly cost and constraint checks. The disruption notebook also displays before/after tables and the full-outage status. GLOP volumes are continuous planning quantities. Tables round only the display, and checks use full precision. Whole-request dispatch would require integer optimization or a separately checked conversion.

Difficulty is retrospective. Production routing would need an estimator available before inference. Each group has only 7–18 observations per model, so its empirical P95 is sensitive to individual calls. Nova Lite's 62.2375-second call is retained in easy drafting. Its easy-drafting P95 is 11.0920 seconds, excluding the pair under the 2.50-second cap. A portfolio P95 cannot be recovered by averaging the pair P95 values. Costs assume future token use resembles the benchmark and use the stored pricing snapshot.

## Reproduce and capture the solver demonstration

Use a Jupyter kernel with the repository dependencies installed. Start from the repository or the notebook directory and run both notebooks top to bottom. Capture these marked cells with their outputs visible where applicable.

| Capture | Notebook | Code cell heading |
|---|---|---|
| 1 | [Baseline](routing_baseline.ipynb) | Demo 1 - baseline solver call |
| 2 | [Baseline](routing_baseline.ipynb) | Demo 2 - baseline solver output |
| 3 | [Disruption](routing_disruption.ipynb) | Demo 3 - capacity change and solver call |
| 4 | [Disruption](routing_disruption.ipynb) | Demo 4 - disrupted solver output and outage |
