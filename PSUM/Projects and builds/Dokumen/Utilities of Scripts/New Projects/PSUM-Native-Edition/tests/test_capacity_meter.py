import math

import pytest

from psum.ui.capacity_meter import capacity_layers


@pytest.mark.parametrize("full,status", [(80,"Good"),(79.99,"Fair"),(40,"Fair"),
                                         (39.99,"Poor"),(20,"Poor"),(19.99,"Critical")])
def test_vantage_capacity_boundaries(full, status):
    assert capacity_layers(0, full, 100)[1] == status


def test_over_design_capacity_keeps_distinct_layers():
    ratios, _ = capacity_layers(60, 120, 100)
    assert ratios == pytest.approx((.5, 1, 100/120))


@pytest.mark.parametrize("values", [(None,40,50),(10,0,50),(10,40,0),
                                    (-1,40,50),(41,40,50),(math.nan,40,50),
                                    (10,math.inf,50)])
def test_invalid_telemetry_never_draws_a_normal_meter(values):
    with pytest.raises(ValueError):
        capacity_layers(*values)
