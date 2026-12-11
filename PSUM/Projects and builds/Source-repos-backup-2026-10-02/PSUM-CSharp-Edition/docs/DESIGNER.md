# Windows Forms designer rendering

The reported screenshot showed controls without their captions and most of the
layout missing in Visual Studio's design surface. The previous code constructed
controls through object initializers, kept layout panels in local variables, and
originally used lambdas and collection expressions in `InitializeComponent`.
Runtime smoke tests had passed, but they did not validate Visual Studio's source
deserialization. Source structure is the suspected cause of the missing designer
content; the actual Visual Studio designer session has not been inspected directly.

The form now follows the conventional designer serialization structure:

- Controls, layout panels and grid columns are named fields.
- Construction and property assignments are separate statements.
- Grid initialization and container layout use Begin/EndInit and Suspend/ResumeLayout.
- Event handlers live in `Form1.cs`; the designer file only wires named handlers.
- The default constructor calls `InitializeComponent` directly.
- WMI refresh is guarded against design-time execution.

Microsoft describes how the designer reads and writes `InitializeComponent` via
CodeDOM/Roslyn and shows the conventional generated statement layout in its
[WinForms code generation documentation](https://github.com/dotnet/winforms/blob/main/docs/designer/modernization-of-code-behind-in-OOP-designer/modernization-of-code-behind-in-oop-designer.md).

The screenshot also showed the designer's 125% scaling notification. The project
sets `ForceDesignerDPIUnaware=true`, following Microsoft's
[designer DPI guidance](https://learn.microsoft.com/en-us/visualstudio/designers/disable-dpi-awareness?view=visualstudio).
This affects the designer host, not Windows display settings or runtime DPI behavior.

## Reload in Visual Studio

Close the Form1 designer tab, accept reloading externally changed files from disk,
rebuild, and reopen Form1 with View Designer. Preserve unrelated unsaved edits
separately before reloading; saving the old unsaved designer buffer over the new
file would undo the repair. If the project-property change has not taken effect,
reload the project and reopen the designer.

The design surface should show the toolbar, Battery details heading, explanatory
message, two-column grid and footer. Battery rows populate only when the app runs.

## Checks

`dotnet run --project tests/ui/PSUM.UiSmoke.csproj -- --preview` checks pre-Shown
control initialization, runtime telemetry rendering, identifier masking, empty
state, minimum-size layout and closing during refresh. It also writes a rendered
fixture preview to `artifacts/ui-smoke.png`. The fixture's values are test data.
These checks do not constitute a Visual Studio designer save/reopen round trip.
