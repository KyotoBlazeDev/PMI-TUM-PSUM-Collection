# ThinkPad Utility Management (TUM)

**PowerShell Diagnostic Dashboard for Supported ThinkPad Systems**  
Version 1.0 | Requires Administrator

Firmware-aware battery diagnostics and charge threshold management for supported ThinkPad systems.

---

## Overview

ThinkPad Utility Management (TUM) is a standalone PowerShell tool for diagnosing battery health, retrieving firmware-exposed data, and managing charge thresholds on supported ThinkPad laptops.

The tool operates using native Windows WMI, ACPI interfaces, and Lenovo-specific firmware providers. No third-party software is required.

> This project is independent and not affiliated with or endorsed by Lenovo.

---

## Features

* **Battery Diagnostics**

  * Design vs Full Charge capacity comparison
  * Health percentage calculation
  * Cycle count (if supported)
  * Battery age estimation (cycle-based + capacity-based)

* **Charge Threshold Management**

  * Read current start/stop thresholds
  * Write new values to firmware (supported models only)
  * Multi-stage confirmation safety flow

* **Firmware \& System Data**

  * Lenovo Embedded Controller cycle data
  * Warranty information
  * BIOS version
  * Memory configuration analysis

* **Report Export**

  * Generates a full plain-text diagnostic report
  * Optional error log if WMI queries fail

---

## Safety Notice

Battery Charge Threshold (Option 10):

* Writes directly to BIOS/Embedded Controller firmware
* Changes take effect after reboot
* Start threshold must be lower than Stop threshold
* BIOS Supervisor Password may be required
* Not all models support WMI threshold control

The script uses a multi-stage confirmation process to prevent accidental writes.

---

## Security Model

* No network communication
* No telemetry
* No execution policy modification
* No background services
* All operations are local-only

Administrator privileges are required.  
The script exits immediately if not elevated.

---

## Requirements

* Windows 10 or Windows 11
* PowerShell 5.1 or later
* Administrator privileges
* Lenovo System Interface Foundation drivers (for advanced features)
* Supported ThinkPad model with ACPI battery support

---

## Customization

TUM is distributed as plain-text PowerShell source code.

You may:

* Copy the script into PowerShell ISE or Visual Studio Code
* Modify or extend functionality
* Combine it with `manufacturer.json` files to support additional battery suppliers

The script is designed to be modular and easily adaptable for supported ThinkPad models.



**NOTE ON EXECUTION POLICY**: This script automatically attempts to bypass the local PowerShell Execution Policy for its session only. This ensures the tool runs correctly without requiring manual code-signing or permanent changes to your system's security settings.

---

## Usage

Save as `TUM.ps1` and run:

```powershell
Unblock-File .\TUM.ps1
.\TUM.ps1