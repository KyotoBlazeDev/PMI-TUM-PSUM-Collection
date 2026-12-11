"""Dialog for importing and summarizing Lenovo Diagnostics HTML exports."""

from __future__ import annotations

from pathlib import Path

from psum.lenovo_diagnostics import format_lenovo_summary, load_lenovo_diagnostics
from psum.ui.widgets import apply_theme_surface, copy_to_clipboard


def import_lenovo_diagnostics(parent, *, on_status=None) -> None:
    import tkinter as tk
    from tkinter import filedialog, messagebox

    selected = filedialog.askopenfilename(
        parent=parent,
        title="Open Lenovo Diagnostics HTML export",
        filetypes=(("HTML reports", "*.html *.htm"), ("All files", "*.*")),
    )
    if not selected:
        return
    try:
        summary = load_lenovo_diagnostics(Path(selected))
    except (OSError, UnicodeError, ValueError) as error:
        messagebox.showerror("Lenovo diagnostics summary", str(error), parent=parent)
        if on_status:
            on_status("Diagnostics import failed")
        return

    text = format_lenovo_summary(summary)
    win = tk.Toplevel(parent)
    win.title("Lenovo Diagnostics Summary")
    win.geometry("680x520")
    win.minsize(500, 360)
    win.transient(parent)
    tk.Label(
        win,
        text="Selected Lenovo diagnostics report",
        font="PSUMDialogTitleFont",
    ).pack(anchor="w", padx=12, pady=(12, 2))
    tk.Label(
        win,
        text=(
            "Local summary only. The imported HTML is not executed or stored by PSUM. "
            "If you scan the QR code separately, Lenovo requires you to sign in with a Lenovo ID."
        ),
        wraplength=640,
    ).pack(anchor="w", padx=12, pady=(0, 8))

    # Pack fixed controls before the expanding report area. This keeps them
    # visible when Windows display scaling or a large system font is active.
    buttons = tk.Frame(win)
    buttons.pack(fill="x", padx=12, pady=(6, 10), side="bottom")
    tk.Button(
        buttons,
        text="Copy summary",
        command=lambda: copy_to_clipboard(win, text),
    ).pack(side="left")
    show_qr = tk.BooleanVar(value=False)
    tk.Button(buttons, text="Close", command=win.destroy).pack(side="right")

    frame = tk.Frame(win)
    frame.pack(fill="both", expand=True, padx=12)
    output = tk.Text(frame, wrap="word", padx=8, pady=8, takefocus=True)
    apply_theme_surface(output, parent)
    scroll = tk.Scrollbar(frame, orient="vertical", command=output.yview)
    output.configure(yscrollcommand=scroll.set)
    output.insert("1.0", text)
    output.configure(state="disabled")
    # Reserve scrollbar width before allowing the text widget to expand.
    scroll.pack(side="right", fill="y")
    output.pack(side="left", fill="both", expand=True)

    qr_panel = tk.LabelFrame(
        win,
        text="QR code embedded in the selected report",
        padx=8, pady=8,
    )
    qr_canvas = tk.Canvas(qr_panel, width=220, height=220, highlightthickness=0)
    apply_theme_surface(qr_canvas, parent)
    qr_canvas.pack()
    tk.Label(
        qr_panel,
        text=(
            "Rendered directly from the selected file; it is not reused or regenerated. "
            "Scanning it separately requires a Lenovo ID sign-in."
        ),
        wraplength=360,
    ).pack(pady=(6, 0))
    def draw_qr() -> None:
        qr_canvas.delete("all")
        code = summary.qr_code
        if code is None:
            return
        size = 220
        quiet = 4
        scale = size / (max(code.width, code.height) + quiet * 2)
        offset_x = (size - code.width * scale) / 2
        offset_y = (size - code.height * scale) / 2
        qr_canvas.create_rectangle(0, 0, size, size, fill="white", outline="white")
        for x, y, width, height in code.rectangles:
            qr_canvas.create_rectangle(
                offset_x + x * scale,
                offset_y + y * scale,
                offset_x + (x + width) * scale,
                offset_y + (y + height) * scale,
                fill="black",
                outline="black",
            )

    def toggle_qr() -> None:
        if show_qr.get():
            draw_qr()
            qr_panel.pack(fill="x", padx=12, pady=(0, 6), before=frame)
        else:
            qr_panel.pack_forget()

    qr_toggle = tk.Checkbutton(
        buttons,
        text="Show QR code (Lenovo ID required)",
        variable=show_qr,
        command=toggle_qr,
        state="normal" if summary.qr_code else "disabled",
    )
    qr_toggle.pack(side="left", padx=(10, 0))

    def scroll_report(event):
        delta = getattr(event, "delta", 0)
        if delta:
            output.yview_scroll(-1 if delta > 0 else 1, "units")
        return "break"

    output.bind("<MouseWheel>", scroll_report)
    output.bind("<Prior>", lambda _event: (output.yview_scroll(-1, "pages"), "break")[1])
    output.bind("<Next>", lambda _event: (output.yview_scroll(1, "pages"), "break")[1])
    output.bind("<Home>", lambda _event: (output.yview_moveto(0), "break")[1])
    output.bind("<End>", lambda _event: (output.yview_moveto(1), "break")[1])
    win.bind("<Escape>", lambda _event: win.destroy())

    win.update_idletasks()
    required_height = win.winfo_reqheight() + 8
    available_height = max(360, win.winfo_screenheight() - 80)
    win.geometry(f"680x{min(max(520, required_height), available_height)}")
    output.focus_set()
    if on_status:
        on_status(f"Imported diagnostics: {summary.overall_result}")
