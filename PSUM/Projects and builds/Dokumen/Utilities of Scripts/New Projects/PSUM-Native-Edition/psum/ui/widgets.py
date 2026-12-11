"""Classic Tk palette, copyable values, and keyboard accessibility helpers."""

from __future__ import annotations

import re


CLASSIC_GRAY = "#c0c0c0"
CLASSIC_DARK = "#808080"
CLASSIC_LIGHT = "#ffffff"
CLASSIC_BLACK = "#000000"
CLASSIC_BLUE = "#000080"


_WEB_LINK = re.compile(
    r"\[([^\]]+)\]\((https?://[^\s)]+)\)|(https?://[^\s<>\[\])]+)"
)


def link_segments(value: str) -> list[tuple[str, str | None]]:
    """Split Markdown and bare web links into display text and target pairs."""
    text = str(value)
    parts: list[tuple[str, str | None]] = []
    position = 0
    for match in _WEB_LINK.finditer(text):
        if match.start() > position:
            parts.append((text[position:match.start()], None))
        label, markdown_url, bare_url = match.groups()
        url = markdown_url or bare_url
        parts.append((label or url, url))
        position = match.end()
    if position < len(text):
        parts.append((text[position:], None))
    return parts or [(text, None)]


def theme_colors(root) -> tuple[str, str]:
    return root.cget("background"), root.option_get("foreground", "Foreground") or "black"


def configure_classic_theme(root) -> None:
    """Apply the Factory 95-inspired theme while respecting High Contrast."""
    import tkinter as tk
    import tkinter.font as tkfont
    from tkinter import ttk

    windows = root.tk.call("tk", "windowingsystem") == "win32"
    if windows:
        family = "MS Sans Serif"
    else:
        available = {family.casefold(): family for family in tkfont.families(root)}
        family = next(
            (available[name.casefold()] for name in ("Arial",)
             if name.casefold() in available),
            "TkDefaultFont",
        )
    named_fonts = {
        "TkDefaultFont": (8, "normal"),
        "TkTextFont": (8, "normal"),
        "TkMenuFont": (8, "normal"),
        "TkCaptionFont": (8, "bold"),
        "TkSmallCaptionFont": (8, "normal"),
        "PSUMDialogTitleFont": (11, "bold"),
        "PSUMHeadingFont": (12, "bold"),
        "PSUMSectionFont": (10, "bold"),
    }
    for name, (size, weight) in named_fonts.items():
        try:
            font = tkfont.nametofont(name, root=root)
        except tk.TclError:
            font = tkfont.Font(root=root, name=name, exists=False)
        font.configure(family=family, size=size, weight=weight)

    high_contrast = windows and windows_high_contrast()
    if high_contrast:
        bg, fg = "SystemButtonFace", "SystemButtonText"
        field, selected = "SystemWindow", "SystemHighlight"
        selected_fg, disabled = "SystemHighlightText", "SystemGrayText"
        active_bg, active_fg = bg, fg
    else:
        bg, fg = CLASSIC_GRAY, CLASSIC_BLACK
        field, selected = CLASSIC_LIGHT, CLASSIC_BLUE
        selected_fg, disabled = CLASSIC_LIGHT, CLASSIC_DARK
        active_bg, active_fg = CLASSIC_BLUE, CLASSIC_LIGHT
    root.tk_setPalette(
        background=bg, foreground=fg,
        activeBackground=active_bg, activeForeground=active_fg,
        disabledForeground=disabled,
        selectBackground=selected, selectForeground=selected_fg,
        selectColor=field, insertBackground=fg, troughColor=bg,
    )
    root.option_add("*Font", "TkDefaultFont")
    root.option_add("*tearOff", False)
    root.option_add("*highlightBackground", bg)
    root.option_add("*highlightColor", fg)
    root.option_add("*Button.borderWidth", 2)
    root.option_add("*Button.relief", "raised")
    root.option_add("*Button.padX", 6)
    root.option_add("*Button.padY", 2)
    root.option_add("*Button.highlightThickness", 1)
    root.option_add("*Button.disabledForeground", disabled)
    root.option_add("*Entry.background", field)
    root.option_add("*Entry.readonlyBackground", bg)
    root.option_add("*Entry.relief", "sunken")
    root.option_add("*Entry.borderWidth", 2)
    root.option_add("*Spinbox.background", field)
    root.option_add("*Listbox.background", field)
    root.option_add("*Text.background", field)
    root.option_add("*Menu.background", bg)
    root.option_add("*Menu.foreground", fg)
    root.option_add("*Menu.activeBackground", selected)
    root.option_add("*Menu.activeForeground", selected_fg)
    root.option_add("*Menu.borderWidth", 2)
    root.option_add("*Menu.relief", "raised")
    root.option_add("*Menubutton.relief", "raised")
    root.option_add("*Scrollbar.troughColor", bg)
    root.option_add("*Scrollbar.background", bg)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("TFrame", background=bg)
    style.configure("TLabel", background=bg, foreground=fg)
    style.configure("TNotebook", background=bg, borderwidth=2)
    style.configure("TNotebook.Tab", background=bg, foreground=fg)
    style.map("TNotebook.Tab", background=[("selected", bg), ("active", bg)],
              foreground=[("disabled", disabled)])
    style.configure("TScrollbar", background=bg, troughcolor=bg, arrowcolor=fg)
    style.configure("Vertical.TScrollbar", background=bg, troughcolor=bg, arrowcolor=fg)
    style.configure("Horizontal.TScrollbar", background=bg, troughcolor=bg, arrowcolor=fg)
    style.configure("TButton", background=bg, foreground=fg, relief="raised", borderwidth=2)
    style.map("TButton", background=[("active", active_bg)], foreground=[("active", active_fg)])
    style.configure("TCombobox", fieldbackground=field, background=bg, foreground=fg)
    style.configure("Treeview", background=field, fieldbackground=field, foreground=fg)
    style.map("Treeview", background=[("selected", selected)], foreground=[("selected", selected_fg)])
    style.configure("Treeview.Heading", background=bg, foreground=fg)
    style.configure("Horizontal.TProgressbar", background=selected, troughcolor=bg)
    style.configure("TSeparator", background=bg)


def apply_theme_surface(widget, root) -> None:
    """Match text and canvas surfaces to the shared classic palette."""
    bg, fg = theme_colors(root)
    options = widget.keys()
    if "background" in options:
        widget.configure(background=bg)
    if "foreground" in options:
        widget.configure(foreground=fg)
    if "insertbackground" in options:
        widget.configure(insertbackground=fg)
    if "highlightbackground" in options:
        widget.configure(highlightbackground=bg)
    if "highlightcolor" in options:
        widget.configure(highlightcolor=fg)


def windows_high_contrast() -> bool:
    try:
        import ctypes

        class HIGHCONTRASTW(ctypes.Structure):
            _fields_ = [
                ("cbSize", ctypes.c_uint),
                ("dwFlags", ctypes.c_uint),
                ("lpszDefaultScheme", ctypes.c_wchar_p),
            ]

        info = HIGHCONTRASTW()
        info.cbSize = ctypes.sizeof(info)
        ok = ctypes.windll.user32.SystemParametersInfoW(0x0042, info.cbSize, ctypes.byref(info), 0)
        return bool(ok and (info.dwFlags & 0x0001))
    except Exception:
        return False


def copy_to_clipboard(widget, text: str) -> None:
    widget.clipboard_clear()
    widget.clipboard_append(text)
    widget.update_idletasks()


def lines_to_text(rows: list[tuple[str, str]], title: str = "") -> str:
    out = []
    if title:
        out.append(title)
        out.append("")
    width = max((len(label) for label, _value in rows), default=8)
    for label, value in rows:
        out.append(f"{label.ljust(width)}  {value}")
    return "\n".join(out) + "\n"


def bind_copy_menu(widget) -> None:
    """Copy the selection, or the displayed value when nothing is selected."""
    import tkinter as tk

    def copy_value():
        if isinstance(widget, tk.Text):
            selected = widget.tag_ranges("sel")
            value = widget.get(*selected) if selected else widget.get("1.0", "end-1c")
        else:
            value = (
                widget.get()[int(widget.index("sel.first")):int(widget.index("sel.last"))]
                if widget.selection_present() else widget.get()
            )
        copy_to_clipboard(widget, value)

    menu = tk.Menu(widget, tearoff=False)
    menu.add_command(label="Copy", command=copy_value)

    def popup(event, keyboard=False):
        widget.focus_set()
        x = widget.winfo_rootx() + 12 if keyboard else event.x_root
        y = widget.winfo_rooty() + widget.winfo_height() if keyboard else event.y_root
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()
        return "break"

    widget.bind("<Button-3>", popup)
    widget.bind("<Shift-F10>", lambda event: popup(event, True))
    widget.bind("<KeyPress-Menu>", lambda event: popup(event, True))


def copyable_row(
    parent,
    label: str,
    value: str,
    warning: bool = False,
    wrap: bool = False,
    linkify: bool = False,
):
    import tkinter as tk

    frame = tk.Frame(parent)
    frame.pack(fill="x", pady=1)
    tk.Label(frame, text=label, width=20).pack(side="left", anchor="n")
    shown = value
    if warning and not str(value).lower().startswith("warning"):
        shown = f"Warning: {value}"
    if wrap or warning or label.casefold() == "warning" or "\n" in str(shown):
        import tkinter as tk

        text = tk.Text(
            frame, wrap="word", height=1, width=1, font="TkDefaultFont",
            relief="flat", borderwidth=0, padx=3, pady=3, takefocus=True,
            exportselection=False,
        )
        apply_theme_surface(text, parent.winfo_toplevel())
        if linkify:
            import webbrowser

            _background, normal_foreground = theme_colors(parent.winfo_toplevel())
            link_foreground = normal_foreground if windows_high_contrast() else "#0563C1"
            for index, (display, url) in enumerate(link_segments(shown)):
                if url is None:
                    text.insert("end", display)
                    continue
                tag = f"web_link_{index}"
                text.insert("end", display, tag)
                text.tag_configure(tag, foreground=link_foreground, underline=True)
                text.tag_bind(tag, "<Enter>", lambda _event: text.configure(cursor="hand2"))
                text.tag_bind(tag, "<Leave>", lambda _event: text.configure(cursor="xterm"))
                text.tag_bind(
                    tag,
                    "<Button-1>",
                    lambda _event, target=url: webbrowser.open(target),
                )
        else:
            text.insert("1.0", shown)
        text.configure(state="disabled")
        text.pack(side="left", fill="x", expand=True)

        def fit_height(_event=None):
            if text.winfo_width() <= 1:
                return
            lines = int(text.tk.call(
                text._w, "count", "-update", "-displaylines", "1.0", "end"
            ))
            if int(text.cget("height")) != max(1, lines):
                text.configure(height=max(1, lines))

        def select_all(_event=None):
            text.tag_add("sel", "1.0", "end-1c")
            return "break"

        text.bind("<Configure>", fit_height)
        text.bind("<Control-a>", select_all)
        text.bind("<Control-A>", select_all)
        bind_copy_menu(text)
        return text
    entry = tk.Entry(frame)
    entry.insert(0, shown)
    entry.configure(state="readonly")
    bind_copy_menu(entry)
    entry.pack(side="left", fill="x", expand=True)
    return entry


def bind_canvas_wheel(canvas) -> None:
    """Route wheel events from canvas children without replacing global bindings."""

    window = canvas.winfo_toplevel()

    def _wheel(event) -> None:
        target = event.widget
        while target is not None and target is not canvas:
            target = getattr(target, "master", None)
        if target is not canvas:
            return
        delta = getattr(event, "delta", 0)
        if delta:
            canvas.yview_scroll(int(-delta / 120), "units")
        elif getattr(event, "num", None) == 4:
            canvas.yview_scroll(-1, "units")
        elif getattr(event, "num", None) == 5:
            canvas.yview_scroll(1, "units")

    bindings = {sequence: window.bind(sequence, _wheel, add="+")
                for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>")}

    def cleanup(event):
        if event.widget is canvas:
            for sequence, binding in bindings.items():
                window.unbind(sequence, binding)

    canvas.bind("<Destroy>", cleanup, add="+")


def bind_canvas_keyboard_scroll(canvas) -> None:
    """Make a scrollable canvas usable without a mouse."""
    canvas.configure(takefocus=True)

    def scroll_units(units: int):
        def handler(_event):
            canvas.yview_scroll(units, "units")
            return "break"

        return handler

    def scroll_pages(pages: int):
        def handler(_event):
            canvas.yview_scroll(pages, "pages")
            return "break"

        return handler

    canvas.bind("<Up>", scroll_units(-1))
    canvas.bind("<Down>", scroll_units(1))
    canvas.bind("<Prior>", scroll_pages(-1))
    canvas.bind("<Next>", scroll_pages(1))
    canvas.bind("<Home>", lambda _event: (canvas.yview_moveto(0), "break")[1])
    canvas.bind("<End>", lambda _event: (canvas.yview_moveto(1), "break")[1])


def bind_dialog_keys(win, on_refresh=None, on_copy=None) -> None:
    win.bind("<Escape>", lambda _e: win.destroy())
    if on_refresh is not None:
        win.bind("<F5>", lambda _e: on_refresh())
    if on_copy is not None:
        win.bind("<Control-Shift-C>", lambda _e: on_copy())
        win.bind("<Control-Shift-c>", lambda _e: on_copy())
