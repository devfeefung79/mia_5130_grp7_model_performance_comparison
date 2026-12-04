"""Hypothetical monthly planning assumptions shared by both scenarios."""

BUDGET_USD = 80
REMAINING_CAPACITY_PERCENT = 40
WORKLOADS = {
    # Workload: monthly requests, quality floor, generation P95 cap (seconds).
    "customer_issue_classification": (200_000, 4.60, 2.20),
    "customer_response_drafting": (100_000, 4.95, 2.50),
    "product_catalogue_extraction": (50_000, 4.20, 2.50),
    "product_review_summarization": (75_000, 4.80, 1.75),
}
CAPACITY = {
    "nova_lite": 200_000,
    "qwen3_32b": 150_000,
    "nvidia_nemotron_nano_12b": 120_000,
    "llama_scout_17b": 120_000,
}
PRICING_REGION = "US East (N. Virginia) / us-east-1"
