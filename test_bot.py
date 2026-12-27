"""Unit tests for the sizing rule (no network)."""
from bot import GROSS_CAP, PER_ASSET_CAP, target_weights


def test_caps():
    w = target_weights({"BTC": 0.30, "ETH": -0.25, "SOL": 0.10}, {})
    assert all(abs(x) <= PER_ASSET_CAP + 1e-12 for x in w.values())
    assert sum(abs(x) for x in w.values()) <= GROSS_CAP + 1e-12


def test_relative_strength_signs():
    w = target_weights({"BTC": 0.10, "ETH": 0.0, "SOL": -0.10}, {})
    assert w["BTC"] > 0 > w["SOL"]


def test_funding_carry_direction():
    # Positive funding: shorts collect, so the carry tilt is short.
    w = target_weights({"BTC": 0.0, "ETH": 0.0, "SOL": 0.0},
                       {"BTC": 0.0003, "ETH": -0.0003, "SOL": 0.0})
    assert w["BTC"] < 0 < w["ETH"]
    assert w["SOL"] == 0.0


def test_flat_market_minimum_book():
    w = target_weights({"BTC": 0.001, "ETH": 0.001, "SOL": 0.001}, {})
    assert abs(sum(abs(x) for x in w.values()) - 0.009) < 1e-9
