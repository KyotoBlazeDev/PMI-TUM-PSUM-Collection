"""Machine-level counters from Lenovo_Odometer (CDRT / SIF).

Field meanings follow the Lenovo ThinkDeploy Odometer documentation:
- CPU_Uptime: hours the CPU has been in S0
- Shock_events: accelerometer events at the documented 1.75G threshold
- Thermal_events: recorded CPU thermal-throttle events
- Battery_cycles: charge cycles reported by the EC / odometer table
- SSD_Read_Write_count: vendor-formatted storage activity string

SSD_Read_Write_count is stored raw. If it matches ``Drive N: A/B``,
A/B is exposed as parsed integers and labeled as the CDRT
"block reads / block writes" pair — not inferred from Windows.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class OdometerData:
    system_id: str | None = None
    battery_cycles: int | None = None
    cpu_uptime: str | None = None
    shock_events: str | None = None
    thermal_events: str | None = None
    ssd_read_write_count: str | None = None
    source: str = "Lenovo WMI"
    raw: dict[str, Any] = field(default_factory=dict)
    parsed_ssd_reads: int | None = None
    parsed_ssd_writes: int | None = None
    provenance: dict[str, str] = field(default_factory=dict)
