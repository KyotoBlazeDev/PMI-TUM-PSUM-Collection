"""Compare observed charging against entered values, not firmware settings."""

from dataclasses import dataclass

from psum.models.battery import BatteryData


@dataclass(frozen=True)
class ChargeThresholds:
    start_percent: int = 40
    stop_percent: int = 80

    def __post_init__(self):
        if (type(self.start_percent) is not int or type(self.stop_percent) is not int
                or not 0 <= self.start_percent < self.stop_percent <= 100):
            raise ValueError("Enter whole percentages with 0 <= start < stop <= 100.")


def diagnose_thresholds(battery: BatteryData | None, thresholds: ChargeThresholds) -> str:
    suffix = " Actual settings are unverified; this comparison cannot diagnose a fault."
    if battery is None:
        return "Battery telemetry is unavailable." + suffix
    charge = battery.remaining_percentage
    if charge is None or not 0 <= charge <= 100 or battery.power_online is None:
        return "Battery percentage or live AC status is unavailable." + suffix
    if battery.power_online is False:
        return "Running on battery; charging thresholds cannot be compared." + suffix
    if battery.charging is None:
        return "Live charging state is unavailable." + suffix
    if battery.charging and battery.discharging:
        return "Charging flags conflict; comparison is unavailable." + suffix
    if battery.charging and charge >= thresholds.stop_percent:
        return "Charging at or above the entered stop value." + suffix
    if battery.charging is False and charge <= thresholds.start_percent:
        return "Not charging at or below the entered start value. Firmware or other conditions may explain this." + suffix
    return "No conflict with the entered values in this snapshot." + suffix
