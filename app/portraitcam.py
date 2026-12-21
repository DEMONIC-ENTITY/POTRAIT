"""
DemonCam Portrait - a portrait-only virtual camera for Windows.

Feeds the "DemonCam Portrait" virtual camera (a renamed softcam DirectShow
filter) from a webcam, OBS Virtual Camera, or an area of the screen, and
reshapes every frame to a tall 9:16 image. Because the camera offers only
portrait sizes, WhatsApp / Telegram / Signal desktop cannot pick landscape.
"""

import ctypes
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox

import cv2
import numpy as np
import mss
from PIL import Image, ImageTk

APP_NAME = "DemonCam Portrait"
OWN_CAMERA_NAME = "DemonCam Portrait"
SIZES = {"720 x 1280 (fast)": (720, 1280), "1080 x 1920 (sharp)": (1080, 1920)}
FPS = 30


# --------------------------------------------------------------------------
# softcam.dll (loaded from the folder the .exe sits in - it must be the same
# file Install.bat registered)
# --------------------------------------------------------------------------
def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


class VirtualCamera:
    def __init__(self):
        path = os.path.join(app_dir(), "softcam.dll")
        if not os.path.exists(path):
            raise RuntimeError(f"softcam.dll not found next to the app:\n{path}")
        self.dll = ctypes.CDLL(path)
        self.dll.scCreateCamera.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_float]
        self.dll.scCreateCamera.restype = ctypes.c_void_p
        self.dll.scDeleteCamera.argtypes = [ctypes.c_void_p]
        self.dll.scSendFrame.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self.dll.scIsConnected.argtypes = [ctypes.c_void_p]
        self.dll.scIsConnected.restype = ctypes.c_bool
        self.handle = None
        self.size = None

    def start(self, w, h):
        self.stop()
        # framerate 0 = send immediately; we pace the loop ourselves
        self.handle = self.dll.scCreateCamera(w, h, 0.0)
        if not self.handle:
            raise RuntimeError(
                "Could not start the virtual camera.\n"
                "Is another copy of DemonCam Portrait already running?")
        self.size = (w, h)

    def send(self, frame_bgr):
        if self.handle:
            frame = np.ascontiguousarray(frame_bgr, dtype=np.uint8)
            self.dll.scSendFrame(self.handle, frame.ctypes.data)

    def connected(self):
        return bool(self.handle) and self.dll.scIsConnected(self.handle)

    def stop(self):
        if self.handle:
            self.dll.scDeleteCamera(self.handle)
            self.handle = None


# --------------------------------------------------------------------------
# Sources
# --------------------------------------------------------------------------
def list_cameras():
    """Returns [(index, name)] in DirectShow order (matches cv2.CAP_DSHOW)."""
    try:
        from pygrabber.dshow_graph import FilterGraph
        names = FilterGraph().get_input_devices()
        return [(i, n) for i, n in enumerate(names)]
    except Exception:
        return [(i, f"Camera {i}") for i in range(5)]


class CameraSource:
    def __init__(self, index):
        self.cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
        self.cap.set(cv2.CAP_PROP_FPS, FPS)
        if not self.cap.isOpened():
            raise RuntimeError("Could not open that camera. Is another app using it?")

    def read(self):
        ok, frame = self.cap.read()
        return frame if ok else None

    def close(self):
        self.cap.release()


class ScreenSource:
    def __init__(self, region):
        self.region = region  # dict(left, top, width, height)
        self.sct = None

    def read(self):
        if self.sct is None:          # mss must be created on the capture thread
            self.sct = mss.mss()
        shot = np.asarray(self.sct.grab(self.region))
        return cv2.cvtColor(shot, cv2.COLOR_BGRA2BGR)

    def close(self):
        try:
            if self.sct:
                self.sct.close()
        except Exception:
            pass


# --------------------------------------------------------------------------
# Reshaping a frame into portrait
# --------------------------------------------------------------------------
ROTATIONS = {"None": None, "90° right": cv2.ROTATE_90_CLOCKWISE,
             "90° left": cv2.ROTATE_90_COUNTERCLOCKWISE, "180°": cv2.ROTATE_180}


def cover(frame, w, h, zoom=1.0, pan_x=0.0, pan_y=0.0):
    fh, fw = frame.shape[:2]
    scale = max(w / fw, h / fh) * zoom
    nw, nh = max(w, int(round(fw * scale))), max(h, int(round(fh * scale)))
    resized = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    x = int((nw - w) * (pan_x + 1) / 2)
    y = int((nh - h) * (pan_y + 1) / 2)
    return resized[y:y + h, x:x + w]


def fit_blur(frame, w, h):
    # background: the frame filling the screen, blurred at quarter size
    bg = cover(frame, w // 4, h // 4)
    bg = cv2.GaussianBlur(bg, (0, 0), 8)
    bg = cv2.resize(bg, (w, h), interpolation=cv2.INTER_LINEAR)
    bg = cv2.convertScaleAbs(bg, alpha=0.6)
    fh, fw = frame.shape[:2]
    scale = min(w / fw, h / fh)
    nw, nh = int(fw * scale) // 2 * 2, int(fh * scale) // 2 * 2
    fg = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    x, y = (w - nw) // 2, (h - nh) // 2
    bg[y:y + nh, x:x + nw] = fg
    return bg


def make_portrait(frame, w, h, s):
    if ROTATIONS[s["rotate"]] is not None:
        frame = cv2.rotate(frame, ROTATIONS[s["rotate"]])
    if s["mirror"]:
        frame = cv2.flip(frame, 1)
    if s["mode"] == "Fill (crop)":
        return cover(frame, w, h, s["zoom"], s["pan_x"], s["pan_y"])
    return fit_blur(frame, w, h)


# --------------------------------------------------------------------------
# Region picker (drag a box on the screen)
# --------------------------------------------------------------------------
def pick_region(root, callback):
    with mss.mss() as sct:
        mon = sct.monitors[0]  # all monitors
    top = tk.Toplevel(root)
    top.overrideredirect(True)
    top.geometry(f"{mon['width']}x{mon['height']}+{mon['left']}+{mon['top']}")
    top.attributes("-alpha", 0.3)
    top.attributes("-topmost", True)
    c = tk.Canvas(top, bg="black", cursor="cross", highlightthickness=0)
    c.pack(fill="both", expand=True)
    c.create_text(mon["width"] // 2, 40, text="Drag a box around what you want to send.  Esc = cancel",
                  fill="white", font=("Segoe UI", 18))
    st = {}

    def down(e):
        st["x"], st["y"] = e.x, e.y
        st["r"] = c.create_rectangle(e.x, e.y, e.x, e.y, outline="red", width=3)

    def move(e):
        if "r" in st:
            c.coords(st["r"], st["x"], st["y"], e.x, e.y)

    def up(e):
        x1, y1 = min(st["x"], e.x), min(st["y"], e.y)
        x2, y2 = max(st["x"], e.x), max(st["y"], e.y)
        top.destroy()
        if x2 - x1 > 20 and y2 - y1 > 20:
            callback({"left": x1 + mon["left"], "top": y1 + mon["top"],
                      "width": x2 - x1, "height": y2 - y1})

    c.bind("<ButtonPress-1>", down)
    c.bind("<B1-Motion>", move)
    c.bind("<ButtonRelease-1>", up)
    top.bind("<Escape>", lambda e: top.destroy())
    top.focus_force()


# --------------------------------------------------------------------------
# App
# --------------------------------------------------------------------------
class App:
    def __init__(self, root):
        self.root = root
        root.title(APP_NAME)
        root.resizable(False, False)
        self.cam = None
        self.source = None
        self.running = False
        self.latest = None
        self.region = None
        self.lock = threading.Lock()

        try:
            self.cam = VirtualCamera()
        except Exception as e:
            messagebox.showerror(APP_NAME, str(e))

        self.cameras = [(i, n) for i, n in list_cameras() if OWN_CAMERA_NAME not in n]

        pad = {"padx": 8, "pady": 4}
        left = ttk.Frame(root, padding=10)
        left.grid(row=0, column=0, sticky="n")

        ttk.Label(left, text="Source", font=("Segoe UI", 10, "bold")).grid(row=0, column=0, sticky="w", **pad)
        self.src_var = tk.StringVar()
        src_names = [f"Camera: {n}" for _, n in self.cameras] + ["Screen area…"]
        self.src_box = ttk.Combobox(left, textvariable=self.src_var, values=src_names, state="readonly", width=34)
        self.src_box.grid(row=1, column=0, columnspan=2, sticky="w", **pad)
        obs = [k for k, n in enumerate(self.cameras) if "OBS" in n[1]]
        self.src_box.current(obs[0] if obs else 0)
        self.src_box.bind("<<ComboboxSelected>>", self.on_source_pick)

        ttk.Label(left, text="Output size").grid(row=2, column=0, sticky="w", **pad)
        self.size_var = tk.StringVar(value=list(SIZES)[0])
        ttk.Combobox(left, textvariable=self.size_var, values=list(SIZES), state="readonly",
                     width=18).grid(row=2, column=1, sticky="w", **pad)

        ttk.Label(left, text="Shape").grid(row=3, column=0, sticky="w", **pad)
        self.mode_var = tk.StringVar(value="Fill (crop)")
        ttk.Combobox(left, textvariable=self.mode_var, values=["Fill (crop)", "Fit (blurred sides)"],
                     state="readonly", width=18).grid(row=3, column=1, sticky="w", **pad)

        ttk.Label(left, text="Rotate").grid(row=4, column=0, sticky="w", **pad)
        self.rot_var = tk.StringVar(value="None")
        ttk.Combobox(left, textvariable=self.rot_var, values=list(ROTATIONS), state="readonly",
                     width=18).grid(row=4, column=1, sticky="w", **pad)

        self.mirror_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(left, text="Mirror", variable=self.mirror_var).grid(row=5, column=0, sticky="w", **pad)

        self.zoom_var = tk.DoubleVar(value=1.0)
        self.panx_var = tk.DoubleVar(value=0.0)
        self.pany_var = tk.DoubleVar(value=0.0)
        for r, (label, var, lo, hi) in enumerate([("Zoom", self.zoom_var, 1.0, 3.0),
                                                   ("Move left/right", self.panx_var, -1.0, 1.0),
                                                   ("Move up/down", self.pany_var, -1.0, 1.0)], start=6):
            ttk.Label(left, text=label).grid(row=r, column=0, sticky="w", **pad)
            ttk.Scale(left, variable=var, from_=lo, to=hi, length=170).grid(row=r, column=1, sticky="w", **pad)
        ttk.Button(left, text="Reset framing", command=self.reset_framing).grid(row=9, column=1, sticky="w", **pad)

        self.btn = ttk.Button(left, text="▶  Start camera", command=self.toggle)
        self.btn.grid(row=10, column=0, columnspan=2, sticky="we", padx=8, pady=(14, 4))
        self.status = ttk.Label(left, text="Stopped", foreground="gray")
        self.status.grid(row=11, column=0, columnspan=2, sticky="w", **pad)
        ttk.Label(left, text=f'In WhatsApp / Telegram / Signal pick\nthe camera "{OWN_CAMERA_NAME}".',
                  foreground="gray").grid(row=12, column=0, columnspan=2, sticky="w", **pad)

        self.preview = tk.Label(root, bg="black", width=270, height=480)
        self.preview.grid(row=0, column=1, padx=10, pady=10)
        self.blank = ImageTk.PhotoImage(Image.new("RGB", (270, 480), "black"))
        self.preview.configure(image=self.blank)

        root.protocol("WM_DELETE_WINDOW", self.quit)
        self.root.after(100, self.refresh_preview)

    def reset_framing(self):
        self.zoom_var.set(1.0)
        self.panx_var.set(0.0)
        self.pany_var.set(0.0)

    def on_source_pick(self, _e=None):
        if self.src_var.get().startswith("Screen"):
            pick_region(self.root, self.set_region)

    def set_region(self, region):
        self.region = region
        self.src_box.set(f"Screen area {region['width']}x{region['height']} at {region['left']},{region['top']}")
        if self.running:
            self.stop()
            self.start()

    def settings(self):
        return {"rotate": self.rot_var.get(), "mirror": self.mirror_var.get(),
                "mode": self.mode_var.get(), "zoom": self.zoom_var.get(),
                "pan_x": self.panx_var.get(), "pan_y": self.pany_var.get()}

    def open_source(self):
        choice = self.src_var.get()
        if choice.startswith("Screen"):
            if not self.region:
                raise RuntimeError("Pick a screen area first.")
            return ScreenSource(self.region)
        k = self.src_box["values"].index(choice) if choice in self.src_box["values"] else 0
        return CameraSource(self.cameras[k][0])

    def toggle(self):
        self.stop() if self.running else self.start()

    def start(self):
        if not self.cam:
            messagebox.showerror(APP_NAME, "The virtual camera is not available. Run Install.bat first.")
            return
        try:
            w, h = SIZES[self.size_var.get()]
            self.source = self.open_source()
            self.cam.start(w, h)
        except Exception as e:
            if self.source:
                self.source.close()
                self.source = None
            messagebox.showerror(APP_NAME, str(e))
            return
        self.running = True
        self.btn.configure(text="■  Stop camera")
        threading.Thread(target=self.loop, args=(w, h), daemon=True).start()

    def stop(self):
        self.running = False
        time.sleep(0.1)
        if self.cam:
            self.cam.stop()
        if self.source:
            self.source.close()
            self.source = None
        self.btn.configure(text="▶  Start camera")
        self.status.configure(text="Stopped", foreground="gray")
        self.preview.configure(image=self.blank)

    def loop(self, w, h):
        frame_time = 1.0 / FPS
        last_good = None
        while self.running:
            t0 = time.perf_counter()
            src = self.source
            frame = src.read() if src else None
            if frame is None:
                frame = last_good
            if frame is not None:
                last_good = frame
                out = make_portrait(frame, w, h, self.settings())
                self.cam.send(out)
                with self.lock:
                    self.latest = out
            dt = time.perf_counter() - t0
            if dt < frame_time:
                time.sleep(frame_time - dt)

    def refresh_preview(self):
        if self.running:
            with self.lock:
                out = self.latest
            if out is not None:
                small = cv2.resize(out, (270, 480), interpolation=cv2.INTER_AREA)
                img = ImageTk.PhotoImage(Image.fromarray(cv2.cvtColor(small, cv2.COLOR_BGR2RGB)))
                self.preview.configure(image=img)
                self.preview.image = img
            live = self.cam.connected()
            self.status.configure(text="● Live — an app is using the camera" if live
                                  else "● Running — waiting for a call app",
                                  foreground="green" if live else "orange")
        self.root.after(66, self.refresh_preview)

    def quit(self):
        self.stop()
        self.root.destroy()


if __name__ == "__main__":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # correct screen-area coordinates on scaled displays
    except Exception:
        pass
    root = tk.Tk()
    App(root)
    root.mainloop()
