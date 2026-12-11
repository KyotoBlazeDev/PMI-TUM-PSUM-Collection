# PSUM C# Edition

.NET 10 Windows Forms port of Power Simple Utility Management. The battery models
and read-only collection services are ported from PSUM C Edition. The form loads
battery details on opening, with a pack selector, charge indicator, capacity health,
electrical readings, identity fields and provider diagnostics. Use Refresh or F5
to update readings. Identifiers are hidden until Show identifiers is selected.

Automatic refresh defaults to 30 seconds. The toolbar offers manual, 15-second,
30-second, 1-minute and 5-minute intervals. Settings are remembered on restart;
identifier visibility remains session-only. Refreshes never overlap and the next
interval starts after collection completes. The footer flags aging readings.

Save history is on by default and can be disabled in the toolbar. History folder
opens `%LOCALAPPDATA%\KyotoBlazeDev\PSUM CSharp Edition`, containing `settings.json`
and `history.jsonl`. History contains telemetry only, excluding identifiers and
raw provider text. At approximately 5 MB it rotates to `history.previous.jsonl`,
replacing the older backup. This retains roughly 10 MB at most. An interrupted
final line may be invalid; readers should skip malformed lines. Recording occurs
only while the application is open, including when minimized. No background
service or startup task is installed. Charts are not included yet.

```powershell
dotnet build
dotnet run --project tests/PSUM.Regression.csproj
dotnet run --project tests/ui/PSUM.UiSmoke.csproj
# Optional read-only query of this computer (does not print battery identifiers):
dotnet run --project tests/PSUM.Regression.csproj -- --live
```

Requires Windows and the .NET 10 SDK. No additional NuGet dependencies are needed.
See [porting notes](docs/PORTING.md) for source mapping, behavior and limitations.
See [charging-state rules](docs/CHARGING-STATE.md) for idle versus reported pauses,
temperature advisories, and the limits of cached Lenovo evidence.
