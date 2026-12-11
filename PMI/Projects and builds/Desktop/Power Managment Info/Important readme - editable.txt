PSUM-PMI - Power Management Info
Preview 1.0
Editable project overview

Introduction

Power Management Info (PMI) began as a battery utility concept drawn on
paper by its creator when they were younger. Inspired by BatteryInfoView,
that original idea has been reconstructed as a working Windows application
and merged into the PSUM series under the name PSUM-PMI.

Original author: Felisitas Faya Paramesthi
Current implementation: Python with Tkinter
Current interface language: English
Cost: Free
Release date: To be announced

Main idea

PSUM-PMI helps users understand their Windows battery's current condition
and changes over time, with clearly sourced readings and practical explanations.

See what is happening now: charge level, AC or battery power, charging state,
and estimated remaining time.

Understand the battery: chemistry, capacities, cycle count, voltage, and
firmware, distinguishing Windows readings from Lenovo's scheduled snapshots.

Follow its history: record observations and explain battery behavior using
manufacturer guidance, including charging thresholds and capacity changes.

This product direction builds on the original paper concept and planned tabs.
PMI (2022), now reconstructed as PSUM-PMI, uses three official documentation
sources in its current implementation:

1. Windows WMI (Microsoft): battery inventory and hardware readings.
https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-battery

2. Lenovo WMI: separately labelled Commercial Vantage battery snapshots.
https://docs.lenovocdrt.com/guides/lcv/configuration/#battery-information

3. Lenovo Cake UI: interface foundations adapted to native Tkinter.
https://cake.lenovo.com/foundations

The 2022 date identifies the original PMI concept. These references describe
the current reconstruction. Supplementary live power and battery guidance:
https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getsystempowerstatus
https://support.lenovo.com/us/en/solutions/ht509084-battery-qa

Development history

Early concept
The project began with hand-drawn ideas for a battery information screen.

12 September 2022, 18:45
The original PMI outline was written. Its restored development notes list
C, C#, Microsoft Visual Basic, and Notepad. Notepad was an editing tool.

2024
The original project material was restored, according to the project owner.

6 October 2026
The project outline was updated to record the move to Python. PMI was
merged into the PSUM series as PSUM-PMI, reconstructing the original concept
while retaining its planned tabs and development history.

Current features

Power
A battery dashboard shows system charge, AC or battery power, charging
state, low or critical status, estimated remaining time, and battery saver.
A pack selector displays available details for an individual battery.
System-wide charge is shown separately from selected-pack information.

Stats
Shows minimum, maximum, and average charge from retained observations.

Exp
Shows session duration and a summary of the recorded power journey.

Info
Shows Windows chemistry, cycle count, current voltage, capacity health,
and charge or discharge power when available. A separate Lenovo section
shows cached chemistry, firmware version, design voltage, and voltage.
Each voltage field identifies its source. Lenovo snapshots are labelled
with unknown age and unverified pack association.

List
Displays up to four batteries reported by Windows.

Timeline
Records timestamped observations, plots charge, and exports history as CSV.
Recording occurs only while the application is open. It defaults to one
sample per minute and retains up to 2,000 observations.

Calibrate
Provides guidance for following the manufacturer's calibration procedure.
The application does not perform a battery reset or force a discharge.

Settings
Provides dark, light, and installed Tkinter themes, a system-power refresh
interval, a local recording option, and screen resolution information.

Refresh / PMISync
Refresh or F5 updates system power and battery details. Detailed inventory
also refreshes every 30 seconds after collection completes. Requests do
not overlap. Old or failed readings are identified, and previous details
are retained with a stale warning after a failed refresh.

Running locally

Requires Windows and Python 3.10 or later with Tkinter.
From the project folder, run:

    python main.py

No third-party Python packages are required.

Data and limitations

Readings come from Windows power APIs and WMI. Optional Lenovo WMI data
comes from Commercial Vantage's scheduled snapshots. Missing information
is shown as unavailable or not reported; it is not replaced with examples.
Unsupported chemistry codes are left unreported or shown as provider text.

Capacity and wattage require confirmed absolute units. Capacity health
is the full-charge/design-capacity ratio, rather than a hardware diagnosis.
Cached Lenovo readings do not replace live Windows readings.

Settings and timeline data are stored locally under PSUM-PMI/Settings
and PSUM-PMI/data. No telemetry is sent. PMISync refreshes local inventory.
The application does not modify firmware, charging policies, or BIOS settings.

Historical credits and notes

The preserved outline credits Felisitas Faya Paramesthi and includes
Logdoe Company / Logdoe Group and the phrase "Forge by GRiD".
It carries a 2021-2023 Logdoe Company copyright notice.

The original outline mentions more than 30 languages; the current Python
interface implements English. Its historical security and licensing claims
are preserved in the source document, but have not been verified by this
reconstruction. The license folder contains a BSD 3-Clause template with
unresolved copyright placeholders; this rewrite does not settle licensing.

Document preservation

Important readme.txt is the preserved source outline, originally dated
2022 and restored and modified later. It is not an untouched 2022 copy.
This editable document explains the current project and its history.
Development history is also recorded in readme.txt, and README.md contains
current technical instructions. Rewriting this copy does not change the
preserved source outline.

Editable overview rewritten: 6 October 2026
