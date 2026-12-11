"""Normalized Lenovo warranty records."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class WarrantyElement:
    element: str | None = None
    name: str | None = None
    warranty_type: str | None = None
    description: str | None = None
    serial_number: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    status: str | None = None
    service_level: str | None = None
    provider: str | None = None
    last_update_time: str | None = None
    source: str = "Lenovo_WarrantyElement"
    raw: dict[str, Any] = field(default_factory=dict)
