from pathlib import Path

import pytest

from psum.lenovo_diagnostics import format_lenovo_summary, load_lenovo_diagnostics, parse_lenovo_diagnostics_html


REPORT = """<!doctype html><html><head><title>Lenovo Diagnostics - Log</title>
<script>dangerous instructions must not become report data</script></head><body>
<h1>Lenovo Diagnostics - Log</h1><div>4/9/2026, 20.52.39 - Failed</div>
<b>Final Result Code:</b><span> W3Z6-TEST</span>
<b>Model:</b><span> ThinkPad L15</span><b>Application Version:</b><span> Lenovo Diagnostics Evolution 5.26</span>
<div>Scan the QR Code to get extra help in Lenovo webpage</div>
<svg viewBox="0 0 3 3"><path d="M0 0h3v3H0z" fill="#FFFFFF"></path>
<path d="M0 0h2v1H0zM2 2h1v1H2z" fill="#000000">QR pixels</path></svg>
<div>Modules</div><div>Test Results</div><div>Battery</div><div>Failed</div>
<div>Total modules tested: 1</div><div>Passed: 0</div><div>Failed: 1</div><div>Canceled: 0</div>
<div>Warning: 0</div><div>Not Applicable: 0</div>
<div>4/9/2026, 20.52.39 - Battery Health Test</div><span>Failed (0s)</span>
<div>4/9/2026, 20.52.39 -</div><b>Error:</b><span>Your battery has low relative capacity.</span>
<div>4/9/2026, 20.52.39 -</div><b>Message:</b><span>Relative capacity: 43%</span>
</body></html>"""


def test_parses_lenovo_summary_without_executing_embedded_content():
    summary = parse_lenovo_diagnostics_html(REPORT)
    assert summary.overall_result == "Failed"
    assert summary.final_result_code == "W3Z6-TEST"
    assert summary.counts["Failed"] == 1
    assert summary.modules == (("Battery", "Failed"),)
    assert summary.qr_code is not None
    assert summary.qr_code.rectangles == ((0, 0, 2, 1), (2, 2, 1, 1))
    assert summary.tests[0].name == "Battery Health Test"
    assert summary.tests[0].notes == (
        "Error: Your battery has low relative capacity.",
        "Message: Relative capacity: 43%",
    )
    formatted = format_lenovo_summary(summary)
    assert "dangerous instructions" not in formatted
    assert "Scan the QR Code" not in formatted
    assert "QR pixels" not in formatted


def test_loader_rejects_non_html_extension():
    report = Path("report.txt")
    with pytest.raises(ValueError, match="html"):
        load_lenovo_diagnostics(report)


def test_rejects_unrelated_html():
    with pytest.raises(ValueError, match="Lenovo Diagnostics"):
        parse_lenovo_diagnostics_html("<html><body>unrelated</body></html>")
