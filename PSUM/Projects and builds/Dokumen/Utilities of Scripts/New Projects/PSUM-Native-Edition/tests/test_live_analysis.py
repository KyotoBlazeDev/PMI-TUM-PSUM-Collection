from psum.analysis.live import AlertTracker, RuntimeSmoother, VoltageSagTracker


def test_runtime_smoothing_resets_on_state_change():
    item = RuntimeSmoother()
    assert item.update("Discharging", 20, -10) == "2h 00m"
    assert item.update("Charging", 20, 10) is None
    assert not item.samples


def test_voltage_sag_requires_baseline_and_load_change():
    item = VoltageSagTracker()
    assert item.update(12.0, -2.0, now=0) is None
    value = item.update(11.6, -11.6, now=1)
    assert value is not None and value > 0


def test_voltage_sag_does_not_accumulate_from_old_voltage():
    item = VoltageSagTracker()
    item.update(12.0, -2.0, now=0)
    assert item.update(11.6, -11.6, now=1) is not None
    assert item.update(11.5, -11.5, now=2) is None
    assert item.update(11.4, -11.4, now=3) is None
    assert item.update(11.0, -11.0, now=40) is None


def test_voltage_sag_resets_on_state_and_pack_change():
    item = VoltageSagTracker()
    item.update(12.0, -2.0, pack_key=1, now=0)
    assert item.update(11.6, -11.6, state="Charging", pack_key=1, now=1) is None
    assert item.update(11.5, -11.5, pack_key=1, now=2) is None
    assert item.update(12.0, -2.0, pack_key=2, now=3) is None
    assert item.update(11.6, -11.6, pack_key=2, now=4) is not None
    assert item.update(11.2, -11.2, pack_key=1, now=5) is None


def test_voltage_sag_ignores_nonpositive_voltage():
    item = VoltageSagTracker()
    assert item.update(0.0, -10.0) is None
    assert item.update(-1.0, -10.0) is None


def test_runtime_smoothing_ignores_negative_remaining_energy():
    item = RuntimeSmoother()
    assert item.update("Discharging", -5.0, -10.0) is None


def test_alerts_are_deduplicated_and_have_hysteresis():
    item = AlertTracker()
    assert item.update(20, 20, 10) == "low"
    assert item.update(19, 20, 10) is None
    assert item.update(23, 20, 10) is None
    assert item.active is None
