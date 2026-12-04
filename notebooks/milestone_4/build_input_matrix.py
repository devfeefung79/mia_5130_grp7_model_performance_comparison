"""Build Milestone 4 inputs from the checked-in Milestone 2 CSVs."""

from pathlib import Path

import numpy as np
import pandas as pd

from routing_config import CAPACITY, PRICING_REGION, WORKLOADS

ROOT = Path(__file__).resolve().parents[2]
PRICE_COLUMNS = ["input_price_usd_per_1m_tokens", "output_price_usd_per_1m_tokens"]


def build_input_matrix(repo=ROOT):
    """Return the request-type/model matrix and a table of demand and thresholds."""
    root = Path(repo)
    prices = pd.read_csv(root / "data/pricing/bedrock_pricing.csv")
    prices = prices.loc[prices["region"].eq(PRICING_REGION)].set_index(
        "model_name"
    )[PRICE_COLUMNS]
    if not prices.index.is_unique:
        raise ValueError("Regional pricing contains duplicate model IDs.")
    if set(prices.index) != CAPACITY.keys():
        raise ValueError("Regional pricing and configured model IDs must match.")
    if not np.isfinite(prices).all().all() or prices.lt(0).any().any():
        raise ValueError("Regional rates must be finite and nonnegative.")

    output_dir = root / "data/outputs"
    metrics = []
    demand = []
    keys = ["model_name", "input_data"]
    for workload, (monthly_volume, floor, cap) in WORKLOADS.items():
        generated = pd.read_csv(output_dir / f"{workload}_results.csv")
        evaluated = pd.read_csv(output_dir / f"{workload}_evaluation.csv")
        generated = generated.loc[generated["status"].eq("success")]
        evaluated = evaluated.loc[evaluated["status"].eq("success"), keys + ["overall_score"]]
        joined = generated.merge(evaluated, on=keys, how="outer", validate="one_to_one", indicator=True)
        fields = keys + ["product_id", "overall_score", "latency_seconds", "input_tokens", "output_tokens"]
        if joined.empty or not joined["_merge"].eq("both").all() or joined[fields].isna().any().any():
            raise ValueError(f"{workload}: incomplete successful benchmark records.")

        # Check both directions so repeated product IDs cannot silently collapse distinct inputs.
        if (
            set(joined["model_name"]) != CAPACITY.keys()
            or not joined.groupby("product_id")["model_name"].nunique().eq(len(CAPACITY)).all()
            or not joined.groupby("product_id")["input_data"].nunique().eq(1).all()
            or not joined.groupby("input_data")["product_id"].nunique().eq(1).all()
        ):
            raise ValueError(f"{workload}: benchmark items must match across all configured models.")
        numeric = joined[["overall_score", "latency_seconds", "input_tokens", "output_tokens"]]
        if (
            not np.isfinite(numeric).all().all()
            or not joined["overall_score"].between(1, 5).all()
            or numeric.drop(columns="overall_score").lt(0).any().any()
        ):
            raise ValueError(f"{workload}: invalid benchmark metrics.")

        item_quality = joined.groupby("product_id")["overall_score"].mean()
        hard = item_quality.lt(item_quality.median())
        if hard.nunique() != 2:
            raise ValueError(f"{workload}: the median rule did not produce both difficulty groups.")
        joined["difficulty"] = joined["product_id"].map(hard).map({True: "hard", False: "easy"})
        joined["request_type"] = workload + "|" + joined["difficulty"]
        joined = joined.join(prices, on="model_name", validate="many_to_one")
        joined["cost_per_request"] = (
            joined["input_tokens"] * joined[PRICE_COLUMNS[0]]
            + joined["output_tokens"] * joined[PRICE_COLUMNS[1]]
        ) / 1_000_000
        metrics.append(joined)

        hard_count = int(hard.sum())
        hard_volume = round(monthly_volume * hard_count / len(hard))
        for difficulty, count, volume in (
            ("easy", len(hard) - hard_count, monthly_volume - hard_volume),
            ("hard", hard_count, hard_volume),
        ):
            demand.append({
                "request_type": f"{workload}|{difficulty}",
                "sample_items": count,
                "monthly_requests": volume,
                "min_quality": floor,
                "max_p95_seconds": cap,
            })

    matrix = pd.concat(metrics).groupby(["request_type", "model_name"], as_index=False).agg(
        cost_per_request=("cost_per_request", "mean"),
        quality=("overall_score", "mean"),
        p95_latency_seconds=("latency_seconds", lambda values: values.quantile(0.95, interpolation="linear")),
        sample_count=("overall_score", "size"),
        mean_latency_seconds=("latency_seconds", "mean"),
        median_latency_seconds=("latency_seconds", "median"),
        max_latency_seconds=("latency_seconds", "max"),
    )
    request_types = pd.DataFrame(demand).set_index("request_type")
    expected_counts = matrix["request_type"].map(request_types["sample_items"])
    if len(matrix) != len(request_types) * len(CAPACITY) or not matrix["sample_count"].eq(expected_counts).all():
        raise ValueError("The input matrix has incomplete request-type/model coverage.")
    return matrix, request_types
