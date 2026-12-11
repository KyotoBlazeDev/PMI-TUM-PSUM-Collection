"""Safe, local parser for Lenovo Diagnostics Evolution HTML exports."""

from __future__ import annotations

from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
import re


_RESULTS = {"Passed", "Failed", "Canceled", "Warning", "Not Applicable"}
_DETAIL_LABELS = (
    "Model", "BIOS Version", "Application Version", "Machine Type-Model",
    "Test Start Time & Date", "Test End Time & Date", "Chemistry",
    "Manufacturer", "Design voltage", "Full charge capacity", "Design capacity",
    "Firmware version", "Driver version",
)


@dataclass(frozen=True)
class LenovoTest:
    name: str
    result: str
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class LenovoQrCode:
    width: int
    height: int
    rectangles: tuple[tuple[int, int, int, int], ...]


@dataclass(frozen=True)
class LenovoDiagnosticSummary:
    overall_result: str
    final_result_code: str | None
    counts: dict[str, int]
    modules: tuple[tuple[str, str], ...]
    tests: tuple[LenovoTest, ...]
    details: dict[str, str]
    qr_code: LenovoQrCode | None = None


class _VisibleTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.items: list[str] = []
        self._ignored = 0

    def handle_starttag(self, tag, attrs) -> None:
        if tag.lower() in {"script", "style"}:
            self._ignored += 1

    def handle_endtag(self, tag) -> None:
        if tag.lower() in {"script", "style"} and self._ignored:
            self._ignored -= 1

    def handle_data(self, data) -> None:
        if not self._ignored:
            value = " ".join(data.split())
            if value:
                self.items.append(value)


def _after_label(items: list[str], label: str) -> str | None:
    wanted = label.casefold().rstrip(":")
    for index, item in enumerate(items[:-1]):
        if item.casefold().rstrip(":") == wanted:
            value = items[index + 1].lstrip(": ")
            return value or None
    return None


def parse_lenovo_diagnostics_html(html: str) -> LenovoDiagnosticSummary:
    """Parse visible report text; embedded scripts, links, and SVG are never run."""
    parser = _VisibleTextParser()
    parser.feed(html)
    items = parser.items
    if not any("Lenovo Diagnostics" in item for item in items[:10]):
        raise ValueError("This does not appear to be a Lenovo Diagnostics HTML export.")

    overall = "Unknown"
    for item in items[:10]:
        match = re.search(r" - (Passed|Failed|Canceled|Warning)$", item)
        if match:
            overall = match.group(1)
            break

    counts: dict[str, int] = {}
    for item in items:
        match = re.fullmatch(
            r"(Total modules tested|Passed|Failed|Canceled|Warning|Not Applicable):\s*(\d+)",
            item,
        )
        if match:
            counts[match.group(1)] = int(match.group(2))

    modules: list[tuple[str, str]] = []
    try:
        start = items.index("Test Results") + 1
        end = next(i for i in range(start, len(items)) if items[i].startswith("Total modules tested:"))
        section = items[start:end]
        for index in range(0, len(section) - 1, 2):
            if section[index + 1] in _RESULTS:
                modules.append((section[index], section[index + 1]))
    except (ValueError, StopIteration):
        pass

    tests: list[LenovoTest] = []
    test_pattern = re.compile(r"^.+? - (.+ Test)$")
    for index, item in enumerate(items[:-1]):
        match = test_pattern.match(item)
        result_match = re.match(r"(Passed|Failed|Canceled|Warning|Not Applicable)\b", items[index + 1])
        if not match or not result_match:
            continue
        notes: list[str] = []
        cursor = index + 2
        while cursor + 2 < len(items) and items[cursor].endswith(" -"):
            if items[cursor + 1].rstrip(":") in {"Error", "Message", "Warning"}:
                notes.append(f"{items[cursor + 1].rstrip(':')}: {items[cursor + 2]}")
                cursor += 3
            else:
                break
        tests.append(LenovoTest(match.group(1), result_match.group(1), tuple(notes)))

    details = {label: value for label in _DETAIL_LABELS if (value := _after_label(items, label))}
    qr_code = _extract_qr_code(html)
    return LenovoDiagnosticSummary(
        overall_result=overall,
        final_result_code=_after_label(items, "Final Result Code"),
        counts=counts,
        modules=tuple(modules),
        tests=tuple(tests),
        details=details,
        qr_code=qr_code,
    )


def _extract_qr_code(html: str) -> LenovoQrCode | None:
    """Extract drawable SVG rectangles without decoding the QR payload."""
    label = re.search(r"Scan the QR Code", html, re.IGNORECASE)
    if not label:
        return None
    start = html.find("<svg", label.end())
    end = html.find("</svg>", start)
    if start < 0 or end < 0 or end - start > 2_000_000:
        return None
    svg = html[start : end + 6]
    viewbox = re.search(
        r'viewBox=["\']\s*0\s+0\s+(\d+)\s+(\d+)\s*["\']', svg, re.IGNORECASE
    )
    if not viewbox:
        return None
    width, height = map(int, viewbox.groups())
    if width <= 0 or height <= 0 or width > 1000 or height > 1000:
        return None
    rectangles: list[tuple[int, int, int, int]] = []
    rectangle_pattern = re.compile(
        r"M\s*(\d+)\s*[, ]\s*(\d+)\s*h\s*(\d+)\s*v\s*(\d+)\s*H\s*(\d+)\s*z",
        re.IGNORECASE,
    )
    for path_tag in re.findall(r"<path\b[^>]*>", svg, re.IGNORECASE):
        fill_match = re.search(r'\bfill=["\']([^"\']+)', path_tag, re.IGNORECASE)
        fill = fill_match.group(1).replace(" ", "").casefold() if fill_match else "#000000"
        if fill in {"white", "#fff", "#ffffff", "rgb(255,255,255)"}:
            continue
        data_match = re.search(r'\bd=["\']([^"\']+)', path_tag, re.IGNORECASE)
        if not data_match:
            continue
        for match in rectangle_pattern.finditer(data_match.group(1)):
            x, y, rect_width, rect_height, close_x = map(int, match.groups())
            if close_x == x and x + rect_width <= width and y + rect_height <= height:
                rectangles.append((x, y, rect_width, rect_height))
    if not rectangles:
        return None
    return LenovoQrCode(width, height, tuple(rectangles))


def load_lenovo_diagnostics(path: Path) -> LenovoDiagnosticSummary:
    """Read one exported report with a conservative size limit."""
    path = Path(path)
    if path.suffix.casefold() not in {".html", ".htm"}:
        raise ValueError("Choose an .html or .htm Lenovo Diagnostics export.")
    if path.stat().st_size > 25 * 1024 * 1024:
        raise ValueError("The diagnostics export is larger than the 25 MB safety limit.")
    return parse_lenovo_diagnostics_html(path.read_text(encoding="utf-8", errors="replace"))


def format_lenovo_summary(summary: LenovoDiagnosticSummary) -> str:
    lines = [f"Overall result: {summary.overall_result}"]
    if summary.final_result_code:
        lines.append(f"Final result code: {summary.final_result_code}")
    if summary.counts:
        order = ("Total modules tested", "Passed", "Failed", "Canceled", "Warning", "Not Applicable")
        lines.append("Modules: " + " · ".join(f"{key} {summary.counts[key]}" for key in order if key in summary.counts))
    if summary.details:
        lines.extend(["", "Report details"])
        lines.extend(f"{key}: {value}" for key, value in summary.details.items())
    if summary.modules:
        lines.extend(["", "Module results"])
        lines.extend(f"{name}: {result}" for name, result in summary.modules)
    if summary.tests:
        lines.extend(["", "Tests"])
        for test in summary.tests:
            lines.append(f"{test.name}: {test.result}")
            lines.extend(f"  {note}" for note in test.notes)
    return "\n".join(lines)
