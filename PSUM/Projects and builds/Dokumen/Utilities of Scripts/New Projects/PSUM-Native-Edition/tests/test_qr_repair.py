import os
from types import SimpleNamespace

import pytest

import psum.ui.qr_repair as qr_repair
from psum.ui.qr_repair import MAX_IMAGE_PIXELS, classify_qr_value, decode_qr_codes


def test_lenovo_https_link_is_recognized():
    info = classify_qr_value("https://support.lenovo.com/us/en/solutions/ht50988")
    assert info.openable is True
    assert info.allowlisted_host is True
    assert info.kind == "URL (HTTPS)"
    assert info.status == "Lenovo support solution URL"
    assert info.canonical_url == "https://support.lenovo.com/us/en/solutions/ht50988"
    assert "does not authenticate" in info.description


def test_lookalike_lenovo_domain_is_not_trusted():
    info = classify_qr_value("https://support.lenovo.com.example.test/repair")
    assert info.openable is False
    assert info.allowlisted_host is False


def test_http_credentials_and_nonstandard_ports_are_not_openable():
    assert classify_qr_value("http://support.lenovo.com/").openable is False
    assert classify_qr_value("https://user:pass@lenovo.com/").openable is False
    assert classify_qr_value("https://lenovo.com:444/").openable is False


@pytest.mark.parametrize(
    "url",
    [
        "https://localhost/",
        "https://service.localhost/",
        "https://127.0.0.1/",
        "https://[::1]/",
        "https://10.0.0.1/",
        "https://169.254.169.254/",
    ],
)
def test_local_and_non_public_destinations_are_blocked(url):
    assert classify_qr_value(url).openable is False


@pytest.mark.parametrize("url", ["https://8.8.8.8/", "https://[2606:4700:4700::1111]/"])
def test_all_literal_ip_destinations_are_blocked(url):
    assert classify_qr_value(url).openable is False


@pytest.mark.parametrize(
    "url",
    [
        "https://support.lenovo.com/",
        "https://www.lenovo.com/account",
        "https://pcsupport.lenovo.com/anything",
        "https://example.com/solutions/HT12345",
    ],
)
def test_only_allowlisted_support_solution_urls_are_openable(url):
    assert classify_qr_value(url).openable is False


def test_empty_userinfo_encoded_controls_and_idn_are_blocked():
    assert classify_qr_value("https://@pcsupport.lenovo.com/solutions/HT12345").openable is False
    assert classify_qr_value("https://support.lenovo.com/solutions/HT12345%0aevil").openable is False
    info = classify_qr_value("https://xn--lcnovo-90a.com/solutions/HT12345")
    assert info.openable is False
    assert info.status == "Internationalized hostname (copy only)"


def test_open_target_is_canonical_and_fragment_is_not_forwarded():
    info = classify_qr_value("https://SUPPORT.LENOVO.COM./solutions/HT12345#fragment")
    assert info.openable is True
    assert info.canonical_url == "https://support.lenovo.com/solutions/HT12345"


@pytest.mark.parametrize(
    "url",
    [
        "https://support.lenovo.com/solutions/HT515872/anything/at/all",
        "https://support.lenovo.com/solutions/HT1%2e%2e",
        "https://support.lenovo.com/solutions/HT1@2",
        "https://support.lenovo.com/solutions/HT1=2",
        "https://pcsupport.lenovo.com/solutions/HT515872?source=qr",
    ],
)
def test_solution_path_suffixes_and_queries_are_copy_only(url):
    info = classify_qr_value(url)
    assert info.openable is False
    assert info.canonical_url is None


def test_opencv_decode_limit_is_configured_before_use():
    assert os.environ["OPENCV_IO_MAX_IMAGE_PIXELS"] == str(MAX_IMAGE_PIXELS)


def test_commands_and_control_characters_are_plain_or_rejected():
    assert classify_qr_value("powershell.exe -Command whoami").openable is False
    assert classify_qr_value("https://lenovo.com/\ncommand").openable is False


@pytest.mark.parametrize(
    "value",
    [
        "\nhttps://support.lenovo.com/solutions/HT12345\r",
        " https://support.lenovo.com/solutions/HT12345",
        "https://support.lenovo.com/solutions/HT12345\t",
    ],
)
def test_surrounding_whitespace_is_rejected_without_changing_raw_value(value):
    info = classify_qr_value(value)
    assert info.openable is False
    assert info.value == value


def test_opencv_decode_errors_are_reported_as_validation_errors(monkeypatch):
    class FakeCv2:
        class error(Exception):
            pass

        IMREAD_COLOR = 1

        @staticmethod
        def imdecode(_data, _mode):
            raise FakeCv2.error("pixel limit")

    class FakeNp:
        uint8 = object()

        @staticmethod
        def fromfile(_path, dtype):
            return dtype

    class FakePath:
        suffix = ".png"

        @staticmethod
        def stat():
            return SimpleNamespace(st_size=3)

        def __str__(self):
            return "small.png"

    monkeypatch.setattr(qr_repair, "_opencv", lambda: (FakeCv2, FakeNp))
    monkeypatch.setattr(qr_repair, "Path", lambda _path: FakePath())

    with pytest.raises(ValueError, match="OpenCV rejected this image"):
        qr_repair.load_image("small.png")


def test_opencv_decodes_a_real_qr_code():
    cv2 = pytest.importorskip("cv2")
    encoder = cv2.QRCodeEncoder_create()
    image = encoder.encode("https://support.lenovo.com/us/en/solutions/ht50988")
    image = cv2.resize(image, None, fx=5, fy=5, interpolation=cv2.INTER_NEAREST)
    results, annotated = decode_qr_codes(image)
    assert [item.value for item in results] == [
        "https://support.lenovo.com/us/en/solutions/ht50988"
    ]
    assert annotated.shape[:2] == image.shape[:2]
