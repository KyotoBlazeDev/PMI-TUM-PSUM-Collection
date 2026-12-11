from psum.analysis.resistance import calculate_load_resistance, estimate_resistance_mohm


def test_load_resistance_matches_ohms_law_example():
    # V^2 / P = 12.4^2 / 16.9 ≈ 9.101
    load = calculate_load_resistance(12.4, 16.9)
    assert load.ohms is not None
    assert round(load.ohms, 2) == 9.10
    assert load.origin == "derived"
    assert "not battery" in load.reason.lower() or "not battery" in load.reason


def test_idle_power_has_no_load_resistance():
    load = calculate_load_resistance(11.21, 0.0)
    assert load.ohms is None
    assert load.origin == "unavailable"


def test_load_is_not_internal_resistance():
    load = calculate_load_resistance(12.4, 16.9)
    internal = estimate_resistance_mohm(12.4, 16.9)
    assert load.ohms is not None
    assert internal.milliohms is None
    assert "ΔV/ΔI" in internal.reason or "unavailable" in internal.reason
