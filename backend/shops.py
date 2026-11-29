"""Nearby repair shops and typical prices: the ONE place the app gets shop data from.

Today everything here is SAMPLE data: data/shops.json (invented shops) and SAMPLE_MEDIANS
(rough area prices). To use real data later (for example a places API and real invoice
prices), change only this module; the AI step (ai.py) and the screens read it through
nearby() and estimates(), and every answer says where its data came from in "source".
"""
import json
import re
from pathlib import Path

SHOPS_FILE = Path(__file__).parent / "data" / "shops.json"
SOURCE = "sample"  # "sample" until real shop data is wired in; the screens label sample data

# Rough area-median prices in USD (SAMPLE). Matched by keyword, first match wins, so the
# more specific patterns (cabin, brake fluid) come before the general ones (air filter, brake).
SAMPLE_MEDIANS: list[tuple[str, int]] = [
    (r"cabin", 45),
    (r"brake fluid", 110),
    (r"oil", 72),
    (r"rotat", 25),
    (r"air filter", 42),
    (r"brake", 240),
    (r"coolant|antifreeze", 130),
    (r"spark", 210),
    (r"transmission", 180),
    (r"fuel|injection", 120),
    (r"battery", 190),
    (r"wiper", 35),
    (r"align", 110),
    (r"tire|tyre|puncture|patch", 40),
    (r"windshield|glass|chip", 90),
]
DEFAULT_MEDIAN = 80
LOW, HIGH = 0.8, 1.2  # the "fair range" around a median


def nearby(radius_miles: float) -> list[dict]:
    """Shops within radius_miles, as stored (the AI step reads this list).

    Args:
        radius_miles: Maximum distance from the driver, in miles.

    Returns:
        Shop dicts with id, name, type, distance_mi, rating, owner_reports, price_index
        (1.0 = area median) and upsell_rate_pct, nearest first.
    """
    shops = json.loads(SHOPS_FILE.read_text(encoding="utf-8"))["shops"]
    return sorted((s for s in shops if s["distance_mi"] <= radius_miles), key=lambda s: s["distance_mi"])


def typical_price(service: str) -> dict:
    """The area median and fair range for one service name, e.g. "Oil & filter".

    Returns:
        {"median", "low", "high"} in whole dollars.
    """
    name = service.lower()
    median = next((m for pattern, m in SAMPLE_MEDIANS if re.search(pattern, name)), DEFAULT_MEDIAN)
    return {"median": median, "low": round(median * LOW), "high": round(median * HIGH)}


def estimates(radius_miles: float, services: list[str]) -> dict:
    """Nearby shops with each one's expected price for the given services, best value first.

    Args:
        radius_miles: Maximum distance, in miles.
        services: Service names to price (may be empty: shops then have no estimate).

    Returns:
        {"source": SOURCE, "prices": {service: typical_price(service)},
         "shops": [shop + {"estimate": int | None, "best_value": bool}]}.
        "Best value" weighs price, rating and how often the shop pushes extra work.
    """
    prices = {s: typical_price(s) for s in services}
    total = sum(p["median"] for p in prices.values())
    out = []
    for shop in nearby(radius_miles):
        est = round(total * shop["price_index"]) if services else None
        # Lower is better: price, plus a penalty for upselling, minus credit for a good rating.
        score = (est or 100) * (1 + shop["upsell_rate_pct"] / 100) / shop["rating"]
        out.append({**shop, "estimate": est, "_score": score})
    out.sort(key=lambda s: s["_score"])
    for i, shop in enumerate(out):
        shop.pop("_score")
        shop["best_value"] = i == 0 and len(out) > 1
    return {"source": SOURCE, "prices": prices, "shops": out}
