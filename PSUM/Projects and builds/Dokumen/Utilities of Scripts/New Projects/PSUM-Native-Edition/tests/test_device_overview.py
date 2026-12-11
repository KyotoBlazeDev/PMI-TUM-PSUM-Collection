from unittest.mock import patch

from psum.collector.system_wmi import collect_system_info
from psum.ui.device_overview import device_asset


def test_platform_role_survives_wmi_failure():
    with patch("psum.collector.system_wmi.collect_platform_role", return_value="Mobile"), \
         patch("psum.collector.system_wmi.connect_cim", side_effect=OSError):
        system = collect_system_info()
    assert system.platform_role == "Mobile"
    assert system.model is None


def test_server_and_unknown_roles_do_not_claim_consumer_form_factor():
    for role in ("Unknown", "Unspecified", "Enterprise server", "SOHO server",
                 "Performance server", "Appliance PC"):
        assert device_asset(role) is None
    assert device_asset("Mobile") == "device-mobile.png"
    assert device_asset("Slate") == "device-slate.png"
