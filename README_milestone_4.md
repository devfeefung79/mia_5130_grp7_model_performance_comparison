# Milestone 4: AI Workload Routing Optimization

In milestone 3 we picked one model per workload. Here the solver splits requests across all 4 models under one shared $80 budget and a capacity limit per model. Then we cut  capacity on the most used model and  re-run it. Everything is in notebooks/milestone_4, and the full write up is  in scenario_request_routing.md.

## Files

- routing_config.py - the made up business numbers (volumes, quality floors, P95 caps, budget, capacities)
- build_input_matrix.py - builds the cost/quality/latency matrix from our milestone 2 csvs
- google_or_routing.py - the OR Tools LP (GLOP), also checks the answer against every constraint
- routing_baseline.ipynb & routing_disruption.ipynb - scenario 1 and 2
- test_routing.py - solver tests

## Running tests

```bash
uv pip install -r requirements.txt ipykernel
python notebooks/milestone_4/test_routing.py
```

## Running Workbooks

From the repo root, make the virtual environment and install everything (only needed once):

```bash
pip install uv
uv venv .venv
source .venv/bin/activate #Linux or Apple
# If using windows: .venv\Scripts\activate
uv pip install -r requirements.txt ipykernel notebook
```

Launch the jupyter notebook server:

```bash
jupyter notebook notebooks/milestone_4
```

No AWS account needed, it only reads the saved csvs.

## The model

The workloads are split into easy and hard requests (item score below the workload median = hard), so 8 request types and 425,000 requests a month. The solver minimizes cost while serving every request, keeping each type above its quality floor, staying under each models capacity and the $80 budget. Any model with a P95 over the cap is blocked. It is a continuous LP since these are monthly planning volumes.

## Results

| | Baseline | Disruption (Nova Lite at 40%) |
|---|---:|---:|
| Cost (USD/month) | 66.06 | 77.61 |
| Weighted quality | 4.781 | 4.776 |

- Baseline:Nova Lite is maxed out at 200k since its cheapest. Easy drafting goes to Qwen because Nova Lites 62s call blocks it on P95.
- Disruption: Qwen and Llama Scout fill up, Nemotron picks up hard classification.
- Taking Nova Lite out completely is infeasible (390k capacity for 425k requests), which makes capacity the limiter not budget.
- Routing hits the floors for about $66 vs ~$93 a month for our milestone 3 picks (floors arent identical so its rough).

## Limitations

Easy/hard is only known after the fact, the groups are small (7-18 items per model) so P95 is jumpy, the judge is Nova Lite, and all the business  numbers are made up. Next steps would be pulling dual values from GLOP, modelling outages with stochastic programming, and adding a more expensive mid tier model to see if paying more on the hard requests is worth it.
