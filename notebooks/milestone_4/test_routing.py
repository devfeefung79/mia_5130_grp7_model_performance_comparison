"""Known-answer solver tests. Run with python notebooks/milestone_4/test_routing.py."""

import unittest

import pandas as pd

from google_or_routing import solve_request_routing


class RoutingTests(unittest.TestCase):
    def solve(self, *, caps=None, floor=3, budget=20, disabled=(), latency=2):
        matrix = pd.DataFrame(
            [("tickets", "cheap", 1, 3, 2), ("tickets", "strong", 2, 5, 1)],
            columns=["request_type", "model_name", "cost_per_request", "quality", "p95_latency_seconds"],
        )
        result = solve_request_routing(
            matrix, {"tickets": 10}, budget_usd=budget, min_quality={"tickets": floor},
            max_latency_seconds={"tickets": latency}, capacity=caps or {"cheap": 10, "strong": 10},
            disabled_models=disabled,
        )
        if result["allocation"] is not None:
            self.assertTrue(all(result["checks"].values()))
        return result

    def assert_allocation(self, result, cheap, strong, cost):
        self.assertEqual(result["status"], "optimal")
        requests = result["allocation"].set_index("model_name")["requests"]
        self.assertAlmostEqual(requests["cheap"], cheap)
        self.assertAlmostEqual(requests["strong"], strong)
        self.assertAlmostEqual(result["total_cost_usd"], cost)

    def assert_infeasible(self, result):
        self.assertEqual(result["status"], "infeasible")
        self.assertIsNone(result["allocation"])

    def test_cheapest_model_and_inclusive_latency(self):
        self.assert_allocation(self.solve(), 10, 0, 10)

    def test_multiple_models_and_binding_capacity(self):
        self.assert_allocation(self.solve(caps={"cheap": 6, "strong": 10}), 6, 4, 14)

    def test_binding_quality_allows_fractional_mixture(self):
        result = self.solve(floor=3.5)
        self.assert_allocation(result, 7.5, 2.5, 12.5)
        self.assertAlmostEqual(result["avg_quality"], 3.5)

    def test_latency_forbids_cheapest_model(self):
        self.assert_allocation(self.solve(latency=1), 0, 10, 20)

    def test_no_latency_eligible_pair(self):
        self.assert_infeasible(self.solve(latency=0))

    def test_insufficient_total_capacity(self):
        self.assert_infeasible(self.solve(caps={"cheap": 4, "strong": 5}))

    def test_insufficient_budget(self):
        self.assert_infeasible(self.solve(budget=9))

    def test_all_models_disabled(self):
        self.assert_infeasible(self.solve(disabled=("cheap", "strong")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
