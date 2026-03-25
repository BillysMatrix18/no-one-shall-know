"""
Network Load Tester Dashboard
A GUI tool for load-testing your own web servers and APIs.
Only use on infrastructure you own or have explicit permission to test.
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import threading
import time
import statistics
import queue
import json
import os
from datetime import datetime
from urllib.parse import urlparse
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
import matplotlib
matplotlib.use("TkAgg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure


# ─── Constants ────────────────────────────────────────────────────────────────

HTTP_METHODS = ["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"]
PRESET_PROFILES = {
    "Light (10 users)":    {"threads": 10,  "rps": 50,   "duration": 10},
    "Medium (50 users)":   {"threads": 50,  "rps": 200,  "duration": 30},
    "Heavy (100 users)":   {"threads": 100, "rps": 500,  "duration": 60},
    "Spike (200 users)":   {"threads": 200, "rps": 1000, "duration": 15},
    "Soak (20 users, 5m)": {"threads": 20,  "rps": 100,  "duration": 300},
    "Custom":              {"threads": 10,  "rps": 50,   "duration": 10},
}

DARK_BG       = "#1e1e2e"
DARK_SURFACE  = "#2a2a3d"
DARK_CARD     = "#333350"
DARK_TEXT     = "#e0e0e0"
DARK_ACCENT   = "#7c3aed"
DARK_SUCCESS  = "#22c55e"
DARK_ERROR    = "#ef4444"
DARK_WARN     = "#f59e0b"
DARK_INFO     = "#3b82f6"


# ─── Core load-test engine ────────────────────────────────────────────────────

class LoadTestEngine:
    """Sends HTTP requests in parallel and records results."""

    def __init__(self):
        self.running = False
        self.results = []
        self.errors = []
        self.result_queue = queue.Queue()
        self.start_time = 0
        self.total_sent = 0
        self.lock = threading.Lock()

    # ── public API ──

    def start(self, config: dict):
        self.running = True
        self.results.clear()
        self.errors.clear()
        self.total_sent = 0
        self.start_time = time.time()
        threading.Thread(target=self._run, args=(config,), daemon=True).start()

    def stop(self):
        self.running = False

    # ── internals ──

    def _run(self, cfg: dict):
        url       = cfg["url"]
        method    = cfg["method"]
        headers   = cfg.get("headers", {})
        body      = cfg.get("body", "")
        threads   = cfg["threads"]
        rps       = cfg["rps"]
        duration  = cfg["duration"]
        timeout   = cfg["timeout"]

        session = requests.Session()
        if headers:
            session.headers.update(headers)

        delay = 1.0 / rps if rps > 0 else 0
        end_time = self.start_time + duration

        with ThreadPoolExecutor(max_workers=threads) as pool:
            while self.running and time.time() < end_time:
                batch = min(rps, max(1, int(rps * 0.1)))
                futures = []
                for _ in range(batch):
                    if not self.running:
                        break
                    f = pool.submit(self._send, session, method, url, body, timeout)
                    futures.append(f)
                    if delay > 0:
                        time.sleep(delay)

                for f in as_completed(futures):
                    pass  # results are pushed inside _send

        self.running = False
        self.result_queue.put(("DONE", None))

    def _send(self, session, method, url, body, timeout):
        t0 = time.time()
        try:
            kwargs = {"timeout": timeout}
            if body and method in ("POST", "PUT", "PATCH"):
                kwargs["data"] = body
            resp = getattr(session, method.lower())(url, **kwargs)
            latency = (time.time() - t0) * 1000  # ms

            entry = {
                "timestamp": time.time(),
                "latency":   latency,
                "status":    resp.status_code,
                "size":      len(resp.content),
                "success":   resp.status_code < 400,
            }
        except Exception as exc:
            latency = (time.time() - t0) * 1000
            entry = {
                "timestamp": time.time(),
                "latency":   latency,
                "status":    0,
                "size":      0,
                "success":   False,
                "error":     str(exc),
            }

        with self.lock:
            self.results.append(entry)
            self.total_sent += 1
        self.result_queue.put(("RESULT", entry))
        return entry


# ─── GUI Application ─────────────────────────────────────────────────────────

class LoadTesterApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Network Load Tester Dashboard")
        self.root.geometry("1280x860")
        self.root.configure(bg=DARK_BG)
        self.root.minsize(1000, 700)

        self.engine = LoadTestEngine()
        self.is_running = False
        self.history: list[dict] = []

        # Live chart data
        self.chart_times: list[float] = []
        self.chart_latencies: list[float] = []
        self.chart_rps: list[float] = []
        self.rps_window: list[float] = []

        self._apply_styles()
        self._build_ui()
        self._poll_results()

    # ── styles ──

    def _apply_styles(self):
        style = ttk.Style()
        style.theme_use("clam")

        style.configure("Dark.TFrame",        background=DARK_BG)
        style.configure("Card.TFrame",        background=DARK_CARD, relief="flat")
        style.configure("Surface.TFrame",     background=DARK_SURFACE)
        style.configure("Dark.TLabel",        background=DARK_BG,   foreground=DARK_TEXT, font=("Segoe UI", 10))
        style.configure("Card.TLabel",        background=DARK_CARD, foreground=DARK_TEXT, font=("Segoe UI", 10))
        style.configure("Header.TLabel",      background=DARK_BG,   foreground=DARK_TEXT, font=("Segoe UI", 18, "bold"))
        style.configure("Metric.TLabel",      background=DARK_CARD, foreground=DARK_ACCENT, font=("Segoe UI", 22, "bold"))
        style.configure("MetricLabel.TLabel", background=DARK_CARD, foreground="#888", font=("Segoe UI", 9))
        style.configure("Success.TLabel",     background=DARK_CARD, foreground=DARK_SUCCESS, font=("Segoe UI", 22, "bold"))
        style.configure("Error.TLabel",       background=DARK_CARD, foreground=DARK_ERROR, font=("Segoe UI", 22, "bold"))
        style.configure("Dark.TLabelframe",       background=DARK_BG, foreground=DARK_TEXT)
        style.configure("Dark.TLabelframe.Label",  background=DARK_BG, foreground=DARK_ACCENT, font=("Segoe UI", 10, "bold"))
        style.configure("Dark.TNotebook",     background=DARK_BG)
        style.configure("Dark.TNotebook.Tab", background=DARK_SURFACE, foreground=DARK_TEXT, padding=[12, 4])
        style.map("Dark.TNotebook.Tab",
                  background=[("selected", DARK_ACCENT)],
                  foreground=[("selected", "#fff")])

        style.configure("Accent.TButton",  background=DARK_ACCENT, foreground="#fff", font=("Segoe UI", 10, "bold"), padding=8)
        style.map("Accent.TButton", background=[("active", "#6d28d9")])
        style.configure("Danger.TButton",  background=DARK_ERROR, foreground="#fff", font=("Segoe UI", 10, "bold"), padding=8)
        style.map("Danger.TButton", background=[("active", "#dc2626")])

        style.configure("Dark.TEntry",    fieldbackground=DARK_SURFACE, foreground=DARK_TEXT, insertcolor=DARK_TEXT)
        style.configure("Dark.TCombobox", fieldbackground=DARK_SURFACE, foreground=DARK_TEXT)
        style.configure("Green.Horizontal.TProgressbar", troughcolor=DARK_SURFACE, background=DARK_SUCCESS)

    # ── build UI ──

    def _build_ui(self):
        # Header
        header = ttk.Frame(self.root, style="Dark.TFrame")
        header.pack(fill="x", padx=16, pady=(12, 4))
        ttk.Label(header, text="Network Load Tester", style="Header.TLabel").pack(side="left")
        self.status_label = ttk.Label(header, text="IDLE", style="Dark.TLabel", foreground=DARK_WARN)
        self.status_label.pack(side="right")

        # Disclaimer
        disc = ttk.Label(self.root, text="Only test infrastructure you own or have permission to test.",
                         style="Dark.TLabel", foreground=DARK_WARN, font=("Segoe UI", 9, "italic"))
        disc.pack(anchor="w", padx=18)

        # Main paned window
        pw = ttk.PanedWindow(self.root, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=12, pady=8)

        # Left – config panel
        left = ttk.Frame(pw, style="Dark.TFrame", width=360)
        pw.add(left, weight=0)
        self._build_config(left)

        # Right – dashboard
        right = ttk.Frame(pw, style="Dark.TFrame")
        pw.add(right, weight=1)
        self._build_dashboard(right)

    # ── config panel ──

    def _build_config(self, parent):
        canvas = tk.Canvas(parent, bg=DARK_BG, highlightthickness=0, width=340)
        scrollbar = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas, style="Dark.TFrame")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        pad = {"padx": 8, "pady": 4}

        # ── Target ──
        grp = ttk.LabelFrame(inner, text=" Target ", style="Dark.TLabelframe")
        grp.pack(fill="x", **pad)

        ttk.Label(grp, text="URL", style="Dark.TLabel").pack(anchor="w", padx=6, pady=(4, 0))
        self.url_var = tk.StringVar(value="http://localhost:8080")
        ttk.Entry(grp, textvariable=self.url_var, style="Dark.TEntry", width=42).pack(fill="x", padx=6, pady=2)

        row = ttk.Frame(grp, style="Dark.TFrame")
        row.pack(fill="x", padx=6, pady=2)
        ttk.Label(row, text="Method", style="Dark.TLabel").pack(side="left")
        self.method_var = tk.StringVar(value="GET")
        ttk.Combobox(row, textvariable=self.method_var, values=HTTP_METHODS,
                     state="readonly", width=8, style="Dark.TCombobox").pack(side="right")

        # ── Preset ──
        grp2 = ttk.LabelFrame(inner, text=" Load Profile ", style="Dark.TLabelframe")
        grp2.pack(fill="x", **pad)

        self.preset_var = tk.StringVar(value="Light (10 users)")
        cb = ttk.Combobox(grp2, textvariable=self.preset_var, values=list(PRESET_PROFILES.keys()),
                          state="readonly", style="Dark.TCombobox", width=24)
        cb.pack(fill="x", padx=6, pady=4)
        cb.bind("<<ComboboxSelected>>", self._on_preset)

        # ── Parameters ──
        grp3 = ttk.LabelFrame(inner, text=" Parameters ", style="Dark.TLabelframe")
        grp3.pack(fill="x", **pad)

        self.threads_var  = tk.IntVar(value=10)
        self.rps_var      = tk.IntVar(value=50)
        self.duration_var = tk.IntVar(value=10)
        self.timeout_var  = tk.DoubleVar(value=5.0)

        for label, var, from_, to_ in [
            ("Concurrent Threads", self.threads_var,  1,  500),
            ("Requests / sec",     self.rps_var,      1,  5000),
            ("Duration (sec)",     self.duration_var,  1,  600),
        ]:
            f = ttk.Frame(grp3, style="Dark.TFrame")
            f.pack(fill="x", padx=6, pady=3)
            ttk.Label(f, text=label, style="Dark.TLabel").pack(anchor="w")
            sf = ttk.Frame(f, style="Dark.TFrame")
            sf.pack(fill="x")
            scl = tk.Scale(sf, from_=from_, to=to_, orient="horizontal", variable=var,
                           bg=DARK_BG, fg=DARK_TEXT, highlightthickness=0,
                           troughcolor=DARK_SURFACE, activebackground=DARK_ACCENT, length=200)
            scl.pack(side="left", fill="x", expand=True)
            ent = ttk.Entry(sf, textvariable=var, width=6, style="Dark.TEntry")
            ent.pack(side="right", padx=4)

        f = ttk.Frame(grp3, style="Dark.TFrame")
        f.pack(fill="x", padx=6, pady=3)
        ttk.Label(f, text="Timeout (sec)", style="Dark.TLabel").pack(side="left")
        ttk.Entry(f, textvariable=self.timeout_var, width=6, style="Dark.TEntry").pack(side="right")

        # ── Headers / Body ──
        grp4 = ttk.LabelFrame(inner, text=" Headers (JSON) ", style="Dark.TLabelframe")
        grp4.pack(fill="x", **pad)
        self.headers_text = scrolledtext.ScrolledText(grp4, height=3, width=38,
                                                      bg=DARK_SURFACE, fg=DARK_TEXT,
                                                      insertbackground=DARK_TEXT, font=("Consolas", 9))
        self.headers_text.pack(fill="x", padx=6, pady=4)
        self.headers_text.insert("1.0", '{"Content-Type": "application/json"}')

        grp5 = ttk.LabelFrame(inner, text=" Request Body ", style="Dark.TLabelframe")
        grp5.pack(fill="x", **pad)
        self.body_text = scrolledtext.ScrolledText(grp5, height=3, width=38,
                                                   bg=DARK_SURFACE, fg=DARK_TEXT,
                                                   insertbackground=DARK_TEXT, font=("Consolas", 9))
        self.body_text.pack(fill="x", padx=6, pady=4)

        # ── Buttons ──
        bf = ttk.Frame(inner, style="Dark.TFrame")
        bf.pack(fill="x", padx=8, pady=10)
        self.start_btn = ttk.Button(bf, text="Start Test", style="Accent.TButton", command=self._start_test)
        self.start_btn.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.stop_btn = ttk.Button(bf, text="Stop", style="Danger.TButton", command=self._stop_test, state="disabled")
        self.stop_btn.pack(side="right", fill="x", expand=True, padx=(4, 0))

        # Progress
        self.progress = ttk.Progressbar(inner, style="Green.Horizontal.TProgressbar", mode="determinate")
        self.progress.pack(fill="x", padx=8, pady=(0, 8))

    # ── dashboard ──

    def _build_dashboard(self, parent):
        nb = ttk.Notebook(parent, style="Dark.TNotebook")
        nb.pack(fill="both", expand=True)

        # Tab 1 – Live
        live_tab = ttk.Frame(nb, style="Dark.TFrame")
        nb.add(live_tab, text="  Live Dashboard  ")

        # Metric cards
        cards_frame = ttk.Frame(live_tab, style="Dark.TFrame")
        cards_frame.pack(fill="x", padx=8, pady=8)
        self.metric_labels = {}
        for i, (key, title) in enumerate([
            ("total",   "Total Requests"),
            ("rps",     "Req/sec"),
            ("avg_lat", "Avg Latency (ms)"),
            ("p95_lat", "P95 Latency (ms)"),
            ("success", "Success Rate"),
            ("errors",  "Errors"),
        ]):
            card = ttk.Frame(cards_frame, style="Card.TFrame", padding=10)
            card.grid(row=0, column=i, padx=4, sticky="nsew")
            cards_frame.columnconfigure(i, weight=1)
            style = "Error.TLabel" if key == "errors" else ("Success.TLabel" if key == "success" else "Metric.TLabel")
            val_lbl = ttk.Label(card, text="0", style=style)
            val_lbl.pack()
            ttk.Label(card, text=title, style="MetricLabel.TLabel").pack()
            self.metric_labels[key] = val_lbl

        # Charts
        chart_frame = ttk.Frame(live_tab, style="Dark.TFrame")
        chart_frame.pack(fill="both", expand=True, padx=8, pady=4)

        self.fig = Figure(figsize=(9, 4), facecolor=DARK_BG)
        self.fig.subplots_adjust(hspace=0.4)
        self.ax_lat = self.fig.add_subplot(211)
        self.ax_rps = self.fig.add_subplot(212)
        for ax in (self.ax_lat, self.ax_rps):
            ax.set_facecolor(DARK_SURFACE)
            ax.tick_params(colors=DARK_TEXT, labelsize=8)
            ax.spines["bottom"].set_color("#444")
            ax.spines["left"].set_color("#444")
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
        self.ax_lat.set_ylabel("Latency (ms)", color=DARK_TEXT, fontsize=9)
        self.ax_rps.set_ylabel("Req/sec", color=DARK_TEXT, fontsize=9)
        self.ax_rps.set_xlabel("Elapsed (s)", color=DARK_TEXT, fontsize=9)

        self.canvas_widget = FigureCanvasTkAgg(self.fig, master=chart_frame)
        self.canvas_widget.get_tk_widget().pack(fill="both", expand=True)

        # Tab 2 – Response Log
        log_tab = ttk.Frame(nb, style="Dark.TFrame")
        nb.add(log_tab, text="  Response Log  ")
        self.log_text = scrolledtext.ScrolledText(log_tab, bg=DARK_SURFACE, fg=DARK_TEXT,
                                                  font=("Consolas", 9), insertbackground=DARK_TEXT, state="disabled")
        self.log_text.pack(fill="both", expand=True, padx=8, pady=8)

        # Tab 3 – Status Code Breakdown
        status_tab = ttk.Frame(nb, style="Dark.TFrame")
        nb.add(status_tab, text="  Status Codes  ")
        self.fig2 = Figure(figsize=(6, 4), facecolor=DARK_BG)
        self.ax_pie = self.fig2.add_subplot(111)
        self.ax_pie.set_facecolor(DARK_BG)
        self.canvas2 = FigureCanvasTkAgg(self.fig2, master=status_tab)
        self.canvas2.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=8)

        # Tab 4 – History
        hist_tab = ttk.Frame(nb, style="Dark.TFrame")
        nb.add(hist_tab, text="  History  ")
        cols = ("time", "url", "threads", "rps", "duration", "total", "avg_lat", "success")
        self.hist_tree = ttk.Treeview(hist_tab, columns=cols, show="headings", height=10)
        for c, w in zip(cols, [140, 200, 60, 60, 60, 70, 80, 70]):
            self.hist_tree.heading(c, text=c.replace("_", " ").title())
            self.hist_tree.column(c, width=w, anchor="center")
        self.hist_tree.pack(fill="both", expand=True, padx=8, pady=8)

        # Tab 5 – Export
        export_tab = ttk.Frame(nb, style="Dark.TFrame")
        nb.add(export_tab, text="  Export  ")
        ttk.Button(export_tab, text="Export Results to JSON", style="Accent.TButton",
                   command=self._export_json).pack(pady=20)
        ttk.Button(export_tab, text="Export Results to CSV", style="Accent.TButton",
                   command=self._export_csv).pack(pady=10)

    # ── actions ──

    def _on_preset(self, _event=None):
        name = self.preset_var.get()
        if name in PRESET_PROFILES:
            p = PRESET_PROFILES[name]
            self.threads_var.set(p["threads"])
            self.rps_var.set(p["rps"])
            self.duration_var.set(p["duration"])

    def _parse_headers(self) -> dict:
        raw = self.headers_text.get("1.0", "end").strip()
        if not raw:
            return {}
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            messagebox.showerror("Invalid Headers", "Headers must be valid JSON.")
            return None

    def _start_test(self):
        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning("Missing URL", "Enter a target URL.")
            return
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            messagebox.showwarning("Invalid URL", "URL must start with http:// or https://")
            return

        headers = self._parse_headers()
        if headers is None:
            return

        config = {
            "url":      url,
            "method":   self.method_var.get(),
            "headers":  headers,
            "body":     self.body_text.get("1.0", "end").strip(),
            "threads":  self.threads_var.get(),
            "rps":      self.rps_var.get(),
            "duration": self.duration_var.get(),
            "timeout":  self.timeout_var.get(),
        }

        # Reset state
        self.chart_times.clear()
        self.chart_latencies.clear()
        self.chart_rps.clear()
        self.rps_window.clear()
        self.progress["value"] = 0
        self._clear_log()

        self.is_running = True
        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.status_label.configure(text="RUNNING", foreground=DARK_SUCCESS)
        self._test_config = config
        self._test_start = time.time()

        self.engine.start(config)

    def _stop_test(self):
        self.engine.stop()

    def _finish_test(self):
        self.is_running = False
        self.start_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self.status_label.configure(text="DONE", foreground=DARK_INFO)
        self.progress["value"] = 100
        self._update_pie()
        self._save_history()

    # ── polling loop ──

    def _poll_results(self):
        batch = 0
        while batch < 200:
            try:
                kind, data = self.engine.result_queue.get_nowait()
            except queue.Empty:
                break
            if kind == "DONE":
                self._finish_test()
                break
            if kind == "RESULT":
                self._handle_result(data)
                batch += 1

        if self.is_running:
            self._update_metrics()
            self._update_charts()
            elapsed = time.time() - self._test_start if hasattr(self, "_test_start") else 0
            duration = self._test_config.get("duration", 1) if hasattr(self, "_test_config") else 1
            self.progress["value"] = min(100, (elapsed / duration) * 100)

        self.root.after(250, self._poll_results)

    def _handle_result(self, entry: dict):
        elapsed = entry["timestamp"] - self.engine.start_time
        self.chart_times.append(elapsed)
        self.chart_latencies.append(entry["latency"])
        self.rps_window.append(entry["timestamp"])

        # Log
        status = entry.get("status", 0)
        err = entry.get("error", "")
        tag = "ok" if entry["success"] else "err"
        line = f"[{elapsed:6.1f}s]  {status}  {entry['latency']:7.1f}ms  {entry['size']}B"
        if err:
            line += f"  ERR: {err[:60]}"
        self._append_log(line + "\n")

    # ── metric updates ──

    def _update_metrics(self):
        results = self.engine.results
        if not results:
            return
        total = len(results)
        lats = [r["latency"] for r in results]
        successes = sum(1 for r in results if r["success"])
        errors = total - successes
        elapsed = time.time() - self.engine.start_time
        rps = total / elapsed if elapsed > 0 else 0

        avg = statistics.mean(lats) if lats else 0
        p95 = sorted(lats)[int(len(lats) * 0.95)] if len(lats) >= 2 else (lats[0] if lats else 0)
        sr = (successes / total * 100) if total else 0

        self.metric_labels["total"].configure(text=str(total))
        self.metric_labels["rps"].configure(text=f"{rps:.1f}")
        self.metric_labels["avg_lat"].configure(text=f"{avg:.1f}")
        self.metric_labels["p95_lat"].configure(text=f"{p95:.1f}")
        self.metric_labels["success"].configure(text=f"{sr:.1f}%")
        self.metric_labels["errors"].configure(text=str(errors))

    def _update_charts(self):
        if len(self.chart_times) < 2:
            return

        # Downsample for performance
        step = max(1, len(self.chart_times) // 300)
        t = self.chart_times[::step]
        l = self.chart_latencies[::step]

        self.ax_lat.clear()
        self.ax_lat.plot(t, l, color=DARK_ACCENT, linewidth=0.8, alpha=0.8)
        self.ax_lat.set_ylabel("Latency (ms)", color=DARK_TEXT, fontsize=9)
        self.ax_lat.set_facecolor(DARK_SURFACE)
        self.ax_lat.tick_params(colors=DARK_TEXT, labelsize=8)

        # Compute RPS per second bucket
        if self.chart_times:
            max_t = int(self.chart_times[-1]) + 1
            buckets = [0] * max_t
            for ts in self.chart_times:
                idx = int(ts)
                if idx < max_t:
                    buckets[idx] += 1
            self.ax_rps.clear()
            self.ax_rps.bar(range(max_t), buckets, color=DARK_INFO, alpha=0.7, width=0.9)
            self.ax_rps.set_ylabel("Req/sec", color=DARK_TEXT, fontsize=9)
            self.ax_rps.set_xlabel("Elapsed (s)", color=DARK_TEXT, fontsize=9)
            self.ax_rps.set_facecolor(DARK_SURFACE)
            self.ax_rps.tick_params(colors=DARK_TEXT, labelsize=8)

        self.canvas_widget.draw_idle()

    def _update_pie(self):
        results = self.engine.results
        if not results:
            return
        codes: dict[int, int] = {}
        for r in results:
            s = r["status"]
            codes[s] = codes.get(s, 0) + 1
        labels = [f"{k} ({v})" for k, v in sorted(codes.items())]
        sizes = [v for _, v in sorted(codes.items())]
        colors_list = []
        for code in sorted(codes.keys()):
            if code == 0:
                colors_list.append(DARK_ERROR)
            elif code < 300:
                colors_list.append(DARK_SUCCESS)
            elif code < 400:
                colors_list.append(DARK_INFO)
            elif code < 500:
                colors_list.append(DARK_WARN)
            else:
                colors_list.append(DARK_ERROR)

        self.ax_pie.clear()
        self.ax_pie.pie(sizes, labels=labels, colors=colors_list, autopct="%1.1f%%",
                        textprops={"color": DARK_TEXT, "fontsize": 9})
        self.ax_pie.set_title("Status Code Distribution", color=DARK_TEXT, fontsize=11)
        self.canvas2.draw_idle()

    # ── log helpers ──

    def _append_log(self, text: str):
        self.log_text.configure(state="normal")
        self.log_text.insert("end", text)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _clear_log(self):
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    # ── history ──

    def _save_history(self):
        results = self.engine.results
        if not results:
            return
        lats = [r["latency"] for r in results]
        successes = sum(1 for r in results if r["success"])
        total = len(results)
        entry = {
            "time":     datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "url":      self._test_config["url"],
            "threads":  self._test_config["threads"],
            "rps":      self._test_config["rps"],
            "duration": self._test_config["duration"],
            "total":    total,
            "avg_lat":  f"{statistics.mean(lats):.1f}",
            "success":  f"{successes / total * 100:.1f}%" if total else "0%",
        }
        self.history.append(entry)
        self.hist_tree.insert("", "end", values=tuple(entry.values()))

    # ── export ──

    def _export_json(self):
        results = self.engine.results
        if not results:
            messagebox.showinfo("No Data", "Run a test first.")
            return
        path = os.path.join(os.getcwd(), f"loadtest_{int(time.time())}.json")
        with open(path, "w") as f:
            json.dump(results, f, indent=2)
        messagebox.showinfo("Exported", f"Saved to {path}")

    def _export_csv(self):
        results = self.engine.results
        if not results:
            messagebox.showinfo("No Data", "Run a test first.")
            return
        path = os.path.join(os.getcwd(), f"loadtest_{int(time.time())}.csv")
        with open(path, "w") as f:
            f.write("timestamp,latency_ms,status,size_bytes,success,error\n")
            for r in results:
                f.write(f"{r['timestamp']},{r['latency']:.2f},{r['status']},{r['size']},{r['success']},{r.get('error', '')}\n")
        messagebox.showinfo("Exported", f"Saved to {path}")


# ─── Entry point ──────────────────────────────────────────────────────────────

def main():
    root = tk.Tk()
    LoadTesterApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()
