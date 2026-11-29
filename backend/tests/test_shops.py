"""Tests for shops.py: sample prices and best-value ordering."""
import shops


def test_typical_price_matches_specific_names_before_general_ones():
    assert shops.typical_price("Cabin air filter")["median"] == 45
    assert shops.typical_price("Engine air filter")["median"] == 42
    assert shops.typical_price("Brake fluid")["median"] == 110
    assert shops.typical_price("Front brake pads")["median"] == 240
    assert shops.typical_price("Something unusual")["median"] == shops.DEFAULT_MEDIAN


def test_typical_price_fair_range_brackets_the_median():
    p = shops.typical_price("Oil & filter")
    assert p["low"] < p["median"] < p["high"]


def test_estimates_price_each_shop_from_the_medians():
    out = shops.estimates(10, ["Oil & filter", "Tire rotation"])
    assert out["source"] == "sample"
    assert set(out["prices"]) == {"Oil & filter", "Tire rotation"}
    total = 72 + 25
    for shop in out["shops"]:
        assert shop["distance_mi"] <= 10
        assert shop["estimate"] == round(total * shop["price_index"])
    assert [s["best_value"] for s in out["shops"]].count(True) == 1
    assert out["shops"][0]["best_value"]


def test_estimates_without_services_have_no_price():
    out = shops.estimates(10, [])
    assert out["prices"] == {}
    assert all(s["estimate"] is None for s in out["shops"])


def test_nearby_respects_the_radius_and_sorts_nearest_first():
    near = shops.nearby(5)
    assert all(s["distance_mi"] <= 5 for s in near)
    assert [s["distance_mi"] for s in near] == sorted(s["distance_mi"] for s in near)
