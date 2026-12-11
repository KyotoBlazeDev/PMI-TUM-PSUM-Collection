"""Safe OpenCV QR scanning for battery repair information."""

from __future__ import annotations

import base64
import ipaddress
import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote_to_bytes, urlsplit, urlunsplit


MAX_IMAGE_BYTES = 25 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".bmp", ".webp"}
LENOVO_SUPPORT_HOSTS = {"support.lenovo.com", "pcsupport.lenovo.com"}
LENOVO_SOLUTION_PATH = re.compile(
    r"^/(?:[a-z]{2}(?:[-/][a-z]{2})?/)?solutions/ht[0-9]+/?$",
    re.IGNORECASE,
)

# OpenCV reads this safety limit when cv2 is first imported. This module is
# imported by the GUI before OpenCV, so oversized images are rejected inside
# the decoder before their full pixel buffers are allocated.
os.environ["OPENCV_IO_MAX_IMAGE_PIXELS"] = str(MAX_IMAGE_PIXELS)


@dataclass(frozen=True)
class QRInformation:
    value: str
    kind: str
    status: str
    description: str
    openable: bool
    allowlisted_host: bool
    canonical_url: str | None = None


def classify_qr_value(value: str) -> QRInformation:
    """Classify decoded text without treating it as executable content."""
    text = value
    if (
        not text
        or len(text) > 4096
        or text != text.strip()
        or any(ord(char) < 32 for char in text)
    ):
        return QRInformation(value, "Text", "Invalid or unsafe content", "QR content was rejected.", False, False)
    try:
        parsed = urlsplit(text)
        host = (parsed.hostname or "").rstrip(".").casefold().encode("idna").decode("ascii")
    except (ValueError, UnicodeError):
        return QRInformation(text, "Text", "Not a valid URL", "Decoded as plain text only.", False, False)
    if (
        parsed.scheme.casefold() != "https"
        or not host
        or parsed.username is not None
        or parsed.password is not None
        or parsed.netloc.startswith("@")
    ):
        return QRInformation(text, "Text", "Not an HTTPS link", "Decoded as plain text only.", False, False)
    try:
        if parsed.port not in (None, 443):
            return QRInformation(text, "URL (HTTPS)", "Non-standard HTTPS port", "Opening is disabled.", False, False)
    except ValueError:
        return QRInformation(text, "Text", "Invalid URL port", "Opening is disabled.", False, False)
    if host == "localhost" or host.endswith(".localhost"):
        return QRInformation(text, "URL (HTTPS)", "Local destination blocked", "Opening local services from QR codes is disabled.", False, False)
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None:
        return QRInformation(text, "URL (HTTPS)", "Literal IP address blocked", "Opening literal IPv4 and IPv6 destinations from QR codes is disabled.", False, False)

    if re.search(r"%(?![0-9a-fA-F]{2})", parsed.path + parsed.query):
        return QRInformation(text, "URL (HTTPS)", "Invalid URL encoding", "Opening is disabled.", False, False)
    try:
        decoded_components = unquote_to_bytes(parsed.path) + unquote_to_bytes(parsed.query)
    except ValueError:
        return QRInformation(text, "URL (HTTPS)", "Invalid URL encoding", "Opening is disabled.", False, False)
    if any(byte < 32 or byte == 127 for byte in decoded_components):
        return QRInformation(text, "URL (HTTPS)", "Encoded control character blocked", "The URL path or query contains unsafe decoded control characters.", False, False)

    lenovo_host = host in LENOVO_SUPPORT_HOSTS
    allowed_path = bool(LENOVO_SOLUTION_PATH.fullmatch(parsed.path))
    allowed_query = not parsed.query
    openable = lenovo_host and allowed_path and allowed_query
    canonical_url = urlunsplit(("https", host, parsed.path, "", "")) if openable else None
    internationalized = any(label.startswith("xn--") for label in host.split("."))
    if internationalized:
        status = "Internationalized hostname (copy only)"
    elif lenovo_host and not allowed_path:
        status = "Lenovo support host; unsupported path"
    elif lenovo_host and not allowed_query:
        status = "Lenovo support URL with unsupported query"
    elif openable:
        status = "Lenovo support solution URL"
    else:
        status = "Not a Lenovo support URL (copy only)"
    return QRInformation(
        text,
        "URL (HTTPS)",
        status,
        (
            "The host and repair-solution path are allowlisted; this does not authenticate the battery, label, page, or redirects."
            if openable
            else "Opening is disabled. You may copy the decoded value for separate inspection."
        ),
        openable,
        lenovo_host,
        canonical_url,
    )


def _opencv():
    try:
        import cv2
        import numpy as np
    except ImportError as error:
        raise RuntimeError("OpenCV is required. Run: python -m pip install -r requirements.txt") from error
    return cv2, np


def load_image(path: Path):
    cv2, np = _opencv()
    path = Path(path)
    if path.suffix.casefold() not in IMAGE_TYPES:
        raise ValueError("Choose a PNG, JPEG, BMP, or WebP image.")
    if path.stat().st_size > MAX_IMAGE_BYTES:
        raise ValueError("Image is larger than the 25 MB safety limit.")
    try:
        image = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
    except cv2.error as error:
        raise ValueError(f"OpenCV rejected this image: {error}") from error
    if image is None:
        raise ValueError("OpenCV could not decode this image.")
    if image.shape[0] * image.shape[1] > MAX_IMAGE_PIXELS:
        raise ValueError("Image exceeds the 40-megapixel safety limit.")
    return image


def decode_qr_codes(image):
    cv2, _np = _opencv()
    detector = cv2.QRCodeDetector()
    decoded: list[str] = []
    points = None
    try:
        found, values, multi_points, _straight = detector.detectAndDecodeMulti(image)
        if found:
            decoded = [value for value in values if value]
            points = multi_points
    except (AttributeError, cv2.error):
        pass
    if not decoded:
        value, single_points, _straight = detector.detectAndDecode(image)
        if value:
            decoded = [value]
            points = None if single_points is None else [single_points]
    annotated = image.copy()
    if points is not None:
        for polygon in points:
            polygon = polygon.astype("int32").reshape((-1, 1, 2))
            cv2.polylines(annotated, [polygon], True, (0, 220, 0), 4)
    return [classify_qr_value(value) for value in decoded], annotated


def _encode_preview(image, max_width: int = 600, max_height: int = 430) -> bytes:
    cv2, _np = _opencv()
    height, width = image.shape[:2]
    scale = min(max_width / width, max_height / height, 1.0)
    if scale < 1:
        image = cv2.resize(image, (int(width * scale), int(height * scale)), interpolation=cv2.INTER_AREA)
    ok, encoded = cv2.imencode(".png", image)
    if not ok:
        raise RuntimeError("OpenCV could not prepare the image preview.")
    return base64.b64encode(encoded.tobytes())


def _tk_image(image, max_width: int = 600, max_height: int = 430):
    import tkinter as tk

    return tk.PhotoImage(data=_encode_preview(image, max_width, max_height))


def open_qr_repair(parent) -> None:
    import tkinter as tk
    import webbrowser
    from tkinter import filedialog, messagebox

    window = tk.Toplevel(parent)
    window.title("PSUM Native - Battery QR Code (Repair Information)")
    window.geometry("1040x700")
    window.minsize(800, 560)
    window.transient(parent)

    content = tk.Frame(window)
    content.pack(fill="both", expand=True, padx=12, pady=12)
    content.columnconfigure(0, weight=1)
    content.columnconfigure(1, weight=1)
    content.rowconfigure(0, weight=1)

    left = tk.LabelFrame(content, text="Image Preview")
    right = tk.LabelFrame(content, text="Decoded Information")
    left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
    right.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
    preview = tk.Label(left, text="Upload an image or use the camera to scan a battery QR code.", anchor="center")
    preview.pack(fill="both", expand=True, padx=8, pady=8)
    status = tk.Label(left, text="No QR code scanned", anchor="w")
    status.pack(fill="x", padx=8)

    decoded_frame = tk.Frame(right)
    decoded_frame.pack(fill="x", padx=8, pady=8)
    decoded_frame.columnconfigure(0, weight=1)
    decoded = tk.Listbox(decoded_frame, height=6, exportselection=False)
    decoded.grid(row=0, column=0, sticky="ew")
    decoded_scroll = tk.Scrollbar(decoded_frame, orient="horizontal", command=decoded.xview)
    decoded_scroll.grid(row=1, column=0, sticky="ew")
    decoded.configure(xscrollcommand=decoded_scroll.set)
    details = tk.StringVar(value="Type: —\n\nValidation status: —\n\nDescription: —")
    tk.Label(right, textvariable=details, justify="left", anchor="nw", wraplength=440).pack(fill="x", padx=8, pady=8)
    notice = tk.Label(
        right,
        text="Scan ≠ Trust · Decode ≠ Execute. PSUM never opens decoded content automatically.",
        justify="left", anchor="w", wraplength=440,
    )
    notice.pack(fill="x", padx=8, pady=8)

    state = {"info": None, "results": [], "photo": None, "camera": None}

    def close() -> None:
        if state["camera"] is not None:
            state["camera"]["stop"]()
        window.destroy()

    def select_result(index: int) -> None:
        results = state["results"]
        if not 0 <= index < len(results):
            state["info"] = None
            open_button.configure(state="disabled")
            return
        info = results[index]
        state["info"] = info
        decoded.selection_clear(0, "end")
        decoded.selection_set(index)
        decoded.activate(index)
        details.set(
            f"Type: {info.kind}\n\nValidation status: {info.status}\n\n"
            f"Description: {info.description}"
        )
        open_button.configure(state="normal" if info.openable else "disabled")

    def on_result_selected(_event=None) -> None:
        selected = decoded.curselection()
        if selected:
            select_result(int(selected[0]))

    decoded.bind("<<ListboxSelect>>", on_result_selected)

    def show_image(image) -> None:
        try:
            results, annotated = decode_qr_codes(image)
            photo = _tk_image(annotated)
        except Exception as error:
            messagebox.showerror("QR scan failed", str(error), parent=window)
            return
        state["photo"] = photo
        preview.configure(image=photo, text="")
        state["results"] = results
        state["info"] = None
        open_button.configure(state="disabled")
        decoded.delete(0, "end")
        for index, item in enumerate(results, start=1):
            decoded.insert("end", f"{index}. {item.value}")
        if results:
            select_result(0)
            status.configure(text=f"QR code detected ({len(results)} found)")
        else:
            status.configure(text="No supported QR code detected")
            details.set(
                "Type: —\n\nValidation status: No supported QR code detected\n\n"
                "Description: Try a sharper, well-lit image. The label may use an unsupported 2D barcode format."
            )

    def upload() -> None:
        path = filedialog.askopenfilename(
            parent=window,
            title="Open battery QR image",
            filetypes=[("Supported images", "*.png *.jpg *.jpeg *.bmp *.webp")],
        )
        if not path:
            return
        try:
            show_image(load_image(Path(path)))
        except (OSError, ValueError, RuntimeError) as error:
            messagebox.showerror("Image could not be loaded", str(error), parent=window)

    def camera() -> None:
        import queue
        import threading

        if state["camera"] is not None:
            messagebox.showwarning("Camera already open", "Close the current camera window before opening another.", parent=window)
            return
        try:
            cv2, _np = _opencv()
        except RuntimeError as error:
            messagebox.showerror("OpenCV unavailable", str(error), parent=window)
            return
        capture = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        if not capture.isOpened():
            capture.release()
            capture = cv2.VideoCapture(0)
        if not capture.isOpened():
            capture.release()
            messagebox.showerror("Camera unavailable", "PSUM could not open the default camera.", parent=window)
            return
        camera_window = tk.Toplevel(window)
        camera_window.title("PSUM QR Camera")
        camera_preview = tk.Label(camera_window, text="Starting camera…")
        camera_preview.pack(padx=8, pady=8)
        latest = {"frame": None, "photo": None}
        frames = queue.Queue(maxsize=1)
        stop_event = threading.Event()

        def replace_queued(item) -> None:
            """Make a terminal event observable even when a preview is queued."""
            try:
                frames.put_nowait(item)
                return
            except queue.Full:
                pass
            try:
                frames.get_nowait()
            except queue.Empty:
                pass
            try:
                frames.put_nowait(item)
            except queue.Full:
                pass

        def camera_worker() -> None:
            try:
                while not stop_event.is_set():
                    ok, frame = capture.read()
                    if not ok:
                        if not stop_event.is_set():
                            replace_queued((None, None, "Camera stopped returning frames."))
                        break
                    try:
                        encoded = _encode_preview(frame, 720, 480)
                    except Exception as error:
                        replace_queued((None, None, str(error)))
                        break
                    replace_queued((frame, encoded, None))
            finally:
                capture.release()

        def stop() -> None:
            if stop_event.is_set():
                return
            stop_event.set()
            if state["camera"] is camera_handle:
                state["camera"] = None
                camera_button.configure(state="normal")
            if camera_window.winfo_exists():
                camera_window.destroy()

        camera_handle = {"stop": stop}
        state["camera"] = camera_handle
        camera_button.configure(state="disabled")

        def tick() -> None:
            if not camera_window.winfo_exists():
                return
            try:
                frame, encoded, error = frames.get_nowait()
            except queue.Empty:
                camera_window.after(60, tick)
                return
            if error:
                stop()
                messagebox.showerror("Camera unavailable", error, parent=window)
                return
            if frame is not None:
                latest["frame"] = frame
                latest["photo"] = tk.PhotoImage(data=encoded)
                camera_preview.configure(image=latest["photo"], text="")
            camera_window.after(60, tick)

        def use_frame() -> None:
            frame = latest["frame"]
            stop()
            if frame is not None:
                show_image(frame)

        controls = tk.Frame(camera_window)
        controls.pack(fill="x", padx=8, pady=(0, 8))
        tk.Button(controls, text="Capture and Scan", command=use_frame).pack(side="left")
        tk.Button(controls, text="Cancel", command=stop).pack(side="right")
        camera_window.protocol("WM_DELETE_WINDOW", stop)
        threading.Thread(target=camera_worker, daemon=True).start()
        tick()

    def copy() -> None:
        info = state["info"]
        if info:
            window.clipboard_clear()
            window.clipboard_append(info.value)

    def open_link() -> None:
        info = state["info"]
        if not info or not info.openable or not info.canonical_url:
            messagebox.showwarning("Link not available", "Only validated HTTPS links can be opened.", parent=window)
            return
        warning = (
            "This is an allowlisted Lenovo support solution URL, but the label, page, and redirects "
            "are not authenticated. Open it?"
        )
        if messagebox.askyesno("Confirm link", f"{warning}\n\n{info.canonical_url}", parent=window):
            webbrowser.open(info.canonical_url)

    buttons = tk.Frame(left)
    buttons.pack(fill="x", padx=8, pady=8)
    tk.Button(buttons, text="Upload Image…", command=upload).pack(side="left")
    camera_button = tk.Button(buttons, text="Use Camera…", command=camera)
    camera_button.pack(side="left", padx=8)
    tk.Button(buttons, text="Clear", command=lambda: show_image(_blank_image())).pack(side="right")
    actions = tk.Frame(right)
    actions.pack(side="bottom", fill="x", padx=8, pady=8)
    tk.Button(actions, text="Copy", command=copy).pack(side="left")
    open_button = tk.Button(actions, text="Open Link", command=open_link, state="disabled")
    open_button.pack(side="left", padx=8)
    tk.Button(actions, text="Close", command=close).pack(side="right")

    repair = tk.LabelFrame(window, text="Repair Information")
    repair.pack(fill="x", padx=12, pady=(0, 12))
    tk.Label(
        repair,
        text=("Scan or upload a QR code printed on your ThinkPad battery to access repair and replacement "
              "information. Scanning is optional. A decoded code does not prove authenticity, compatibility, "
              "or safety and does not affect PSUM warnings."),
        justify="left", anchor="w", wraplength=980,
    ).pack(fill="x", padx=10, pady=10)

    window.protocol("WM_DELETE_WINDOW", close)
    window.bind("<Escape>", lambda _event: close())


def _blank_image():
    _cv2, np = _opencv()
    return np.full((360, 560, 3), 235, dtype=np.uint8)
