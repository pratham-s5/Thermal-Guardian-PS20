import csv
import os
import time
from collections import deque
from datetime import datetime
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import serial
import serial.tools.list_ports

try:
    from PIL import Image, ImageTk
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

WARN_TEMP = 35.0
CRIT_TEMP = 50.0
RATE_LIMIT = 0.5
LOGO_FILENAME = "Logo_Transparent.png"


class ThermalGuardianApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Thermal Guardian — Semiconductor Thermal Protection (PS20)")
        self.root.geometry("1220x760")
        self.root.configure(bg="#0f172a")

        # Serial & runtime state
        self.ser = None
        self.logo_img = None
        self.start_ts = time.time()
        self.last_sample_ts = None
        self.last_temp_c = None
        self.max_points = 180
        self.history = deque(maxlen=self.max_points)
        self.full_log = []

        # UI Variables (9600 baud matches the DS18B20 Arduino sketch)
        self.port_var = tk.StringVar()
        self.baud_var = tk.StringVar(value="9600")

        self._build_ui()
        self.refresh_ports()
        self.update_loop()

    def _load_logo(self, size=(68, 68)):
        script_dir = os.path.dirname(os.path.abspath(__file__))
        logo_path = os.path.join(script_dir, LOGO_FILENAME)
        if not os.path.exists(logo_path):
            return None
        try:
            if HAS_PIL:
                img = Image.open(logo_path).convert("RGBA")
                img.thumbnail(size, Image.Resampling.LANCZOS)
                return ImageTk.PhotoImage(img)
            else:
                img = tk.PhotoImage(file=logo_path)
                factor = max(1, img.width() // size[0])
                return img.subsample(factor, factor)
        except Exception:
            return None

    def _build_ui(self):
        # Top Branding Header
        header = tk.Frame(self.root, bg="#162033", padx=18, pady=12)
        header.pack(fill="x")

        left_brand = tk.Frame(header, bg="#162033")
        left_brand.pack(side="left")

        self.logo_img = self._load_logo((68, 68))
        if self.logo_img:
            tk.Label(left_brand, image=self.logo_img, bg="#162033").pack(side="left", padx=(0, 14))

        title_block = tk.Frame(left_brand, bg="#162033")
        title_block.pack(side="left")

        title_row = tk.Frame(title_block, bg="#162033")
        title_row.pack(anchor="w")
        tk.Label(
            title_row,
            text="THERMAL GUARDIAN — ",
            font=("Segoe UI", 18, "bold"),
            bg="#162033",
            fg="#f8fafc",
        ).pack(side="left")
        tk.Label(
            title_row,
            text="PS20",
            font=("Segoe UI", 18, "bold"),
            bg="#162033",
            fg="#38bdf8",
        ).pack(side="left")

        tk.Label(
            title_block,
            text="Semiconductor Thermal Protection & Telemetry  |  VLSI DEPARTMENT — TEAM PARADOX",
            font=("Segoe UI", 9),
            bg="#162033",
            fg="#94a3b8",
        ).pack(anchor="w", pady=(2, 0))

        # Right Header Badge
        badge = tk.Label(
            header,
            text="VLSI LABS — PS20 COMPLIANT",
            font=("Segoe UI", 9, "bold"),
            bg="#1e293b",
            fg="#94a3b8",
            padx=12,
            pady=6,
            highlightbackground="#334155",
            highlightthickness=1,
        )
        badge.pack(side="right", padx=(10, 0))

        # Divider line
        tk.Frame(self.root, bg="#334155", height=1).pack(fill="x")

        # Status Alert Banner
        banner_wrap = tk.Frame(self.root, bg="#0f172a")
        banner_wrap.pack(fill="x", padx=14, pady=(10, 4))

        self.banner_var = tk.StringVar(value="DISCONNECTED — Select Arduino COM Port and Click Connect")
        self.banner = tk.Label(
            banner_wrap,
            textvariable=self.banner_var,
            font=("Segoe UI", 11, "bold"),
            bg="#334155",
            fg="white",
            pady=9,
        )
        self.banner.pack(fill="x")

        # Main Container
        main = tk.Frame(self.root, bg="#0f172a")
        main.pack(fill="both", expand=True, padx=14, pady=(6, 12))

        # Left Control Sidebar
        sidebar = tk.Frame(main, bg="#162033", width=265, padx=14, pady=14)
        sidebar.pack(side="left", fill="y", padx=(0, 12))
        sidebar.pack_propagate(False)

        tk.Label(sidebar, text="CONTROL PANEL", font=("Segoe UI", 11, "bold"), bg="#162033", fg="#38bdf8").pack(anchor="w", pady=(0, 10))

        # Serial Controls
        tk.Label(sidebar, text="Arduino COM Port:", bg="#162033", fg="#cbd5e1").pack(anchor="w")
        port_row = tk.Frame(sidebar, bg="#162033")
        port_row.pack(fill="x", pady=(3, 8))
        self.port_combo = ttk.Combobox(port_row, textvariable=self.port_var, width=15, state="readonly")
        self.port_combo.pack(side="left")
        tk.Button(port_row, text="Refresh", command=self.refresh_ports, bg="#334155", fg="white", relief="flat", padx=8).pack(side="right")

        tk.Label(sidebar, text="Baud Rate:", bg="#162033", fg="#cbd5e1").pack(anchor="w")
        ttk.Combobox(sidebar, textvariable=self.baud_var, values=["9600", "115200"], state="readonly").pack(fill="x", pady=(3, 10))

        btn_row = tk.Frame(sidebar, bg="#162033")
        btn_row.pack(fill="x", pady=(2, 16))
        tk.Button(btn_row, text="Connect", command=self.connect_serial, bg="#0284c7", fg="white", font=("Segoe UI", 9, "bold"), relief="flat", width=11, pady=5).pack(side="left")
        tk.Button(btn_row, text="Disconnect", command=self.disconnect_serial, bg="#475569", fg="white", font=("Segoe UI", 9, "bold"), relief="flat", width=11, pady=5).pack(side="right")

        # Actions
        tk.Label(sidebar, text="ACTIONS & VALIDATION", font=("Segoe UI", 10, "bold"), bg="#162033", fg="#38bdf8").pack(anchor="w", pady=(8, 8))
        tk.Button(sidebar, text="Save Run CSV Log", command=self.export_csv, bg="#16a34a", fg="white", font=("Segoe UI", 9, "bold"), relief="flat", pady=7).pack(fill="x", pady=4)
        tk.Button(sidebar, text="Compare 2 CSV Runs (Judges)", command=self.compare_csvs, bg="#7c3aed", fg="white", font=("Segoe UI", 9, "bold"), relief="flat", pady=7).pack(fill="x", pady=4)
        tk.Button(sidebar, text="Reset Current Run", command=self.reset_run, bg="#dc2626", fg="white", font=("Segoe UI", 9, "bold"), relief="flat", pady=7).pack(fill="x", pady=4)

        # Sidebar Footer
        tk.Frame(sidebar, bg="#334155", height=1).pack(side="bottom", fill="x", pady=(0, 8))
        tk.Label(
            sidebar,
            text="TEAM PARADOX • VLSI",
            font=("Segoe UI", 9, "bold"),
            bg="#162033",
            fg="#64748b",
        ).pack(side="bottom", pady=(6, 0))

        # Right Telemetry Panel
        right = tk.Frame(main, bg="#0f172a")
        right.pack(side="right", fill="both", expand=True)

        # KPI Cards Row
        kpi_row = tk.Frame(right, bg="#0f172a")
        kpi_row.pack(fill="x", pady=(0, 10))

        self.kpi_temp = self._make_kpi(kpi_row, "HEATSINK TEMP", "-- °C", "#38bdf8")
        self.kpi_rate = self._make_kpi(kpi_row, "RISE RATE (dT/dt)", "-- °C/s", "#fbbf24")
        self.kpi_pwm = self._make_kpi(kpi_row, "COOLING FAN DUTY", "-- %", "#34d399")
        self.kpi_hw = self._make_kpi(kpi_row, "THERMAL CUTOFF", "ARMED (0)", "#34d399")

        # Live Graphs Canvas
        self.canvas_temp = tk.Canvas(right, bg="#162033", height=265, highlightthickness=1, highlightbackground="#334155")
        self.canvas_temp.pack(fill="both", expand=True, pady=(0, 10))

        self.canvas_pwm = tk.Canvas(right, bg="#162033", height=200, highlightthickness=1, highlightbackground="#334155")
        self.canvas_pwm.pack(fill="both", expand=True)

    def _make_kpi(self, parent, title, init_val, color):
        card = tk.Frame(parent, bg="#162033", padx=14, pady=12, highlightbackground="#334155", highlightthickness=1)
        card.pack(side="left", fill="both", expand=True, padx=4)
        tk.Label(card, text=title, font=("Segoe UI", 9, "bold"), bg="#162033", fg="#94a3b8").pack(anchor="center")
        val_lbl = tk.Label(card, text=init_val, font=("Segoe UI", 20, "bold"), bg="#162033", fg=color)
        val_lbl.pack(anchor="center", pady=(4, 0))
        return val_lbl

    def refresh_ports(self):
        ports = [p.device for p in serial.tools.list_ports.comports()]
        self.port_combo["values"] = ports if ports else ["No COM Port"]
        if ports:
            self.port_var.set(ports[0])
        else:
            self.port_var.set("No COM Port")

    def connect_serial(self):
        port = self.port_var.get()
        if not port or port == "No COM Port":
            messagebox.showwarning("No Port", "No Arduino COM port detected. Connect USB and click Refresh.")
            return
        try:
            self.disconnect_serial()
            self.ser = serial.Serial(port, int(self.baud_var.get()), timeout=0.05)
            time.sleep(1.5)
            self.ser.reset_input_buffer()
            self.reset_run()
            self.banner.configure(bg="#0284c7")
            self.banner_var.set(f"CONNECTED ({port}) — Waiting for Arduino Telemetry...")
            messagebox.showinfo("Connected", f"Connected to Arduino on {port} at {self.baud_var.get()} baud")
        except Exception as e:
            messagebox.showerror("Serial Error", str(e))

    def disconnect_serial(self):
        if self.ser and self.ser.is_open:
            self.ser.close()
        self.ser = None
        self.banner.configure(bg="#334155")
        self.banner_var.set("DISCONNECTED — Select Arduino COM Port and Click Connect")

    def reset_run(self):
        self.history.clear()
        self.full_log.clear()
        self.start_ts = time.time()
        self.last_sample_ts = None
        self.last_temp_c = None

    def _parse_serial_line(self, raw: str, elapsed: float, now_str: str):
        parts = [p.strip() for p in raw.split(",")]

        # Format A: DS18B20 sketch -> TEMP,28.50,FAN,1,STATE,NORMAL
        if len(parts) >= 6 and parts[0].upper() == "TEMP":
            temp_c = float(parts[1])
            fan_val = int(float(parts[3]))
            fan_pwm = 100 if fan_val == 1 else (0 if fan_val == 0 else max(0, min(100, fan_val)))
            raw_state = parts[5].upper()

            now_ts = time.time()
            if self.last_temp_c is not None and self.last_sample_ts is not None and temp_c > -100:
                dt = max(0.05, now_ts - self.last_sample_ts)
                dt_dt = round((temp_c - self.last_temp_c) / dt, 2)
            else:
                dt_dt = 0.0

            if temp_c <= -50.0 or temp_c >= 125.0 or raw_state == "FAULT":
                state = "FAULT"
                temp_c = 0.0
                dt_dt = 0.0
                hw_trip = 0
            else:
                self.last_temp_c = temp_c
                self.last_sample_ts = now_ts
                hw_trip = 1 if (raw_state == "CRITICAL" or temp_c >= CRIT_TEMP) else 0
                if hw_trip:
                    state = "CRITICAL"
                elif raw_state == "WARNING" or temp_c >= WARN_TEMP or dt_dt >= RATE_LIMIT:
                    state = "WARNING"
                else:
                    state = "NORMAL"

            return {
                "elapsed_s": elapsed,
                "time": now_str,
                "temp_c": round(temp_c, 2),
                "dt_dt": dt_dt,
                "fan_pwm": fan_pwm,
                "state": state,
                "hw_trip": hw_trip,
            }

        # Format B: 5-column numeric CSV -> temp_c,dt_dt,fan_pwm,state,hw_trip
        if len(parts) >= 5:
            temp_c = float(parts[0])
            dt_dt = float(parts[1])
            fan_pwm = int(float(parts[2]))
            state = parts[3].upper()
            hw_trip = int(float(parts[4]))
            if temp_c <= -50.0 or temp_c >= 130.0:
                state = "FAULT"
            return {
                "elapsed_s": elapsed,
                "time": now_str,
                "temp_c": temp_c,
                "dt_dt": dt_dt,
                "fan_pwm": fan_pwm,
                "state": state,
                "hw_trip": hw_trip,
            }

        return None

    def read_sample(self):
        elapsed = round(time.time() - self.start_ts, 1)
        now_str = datetime.now().strftime("%H:%M:%S")

        if self.ser and self.ser.is_open and self.ser.in_waiting:
            latest_sample = None
            while self.ser.in_waiting:
                try:
                    raw = self.ser.readline().decode("utf-8", errors="ignore").strip()
                    if not raw:
                        continue
                    parsed = self._parse_serial_line(raw, elapsed, now_str)
                    if parsed:
                        latest_sample = parsed
                except ValueError:
                    continue
            return latest_sample
        return None

    def draw_chart(self, canvas: tk.Canvas, values, title, y_min, y_max, line_color, fill_color, ref_lines=None):
        canvas.delete("all")
        w = canvas.winfo_width() or 860
        h = canvas.winfo_height() or 240
        pad_l, pad_r, pad_t, pad_b = 52, 24, 36, 28
        plot_w = max(10, w - pad_l - pad_r)
        plot_h = max(10, h - pad_t - pad_b)
        bottom_y = pad_t + plot_h

        canvas.create_text(w / 2, 16, text=title, anchor="center", fill="#f8fafc", font=("Segoe UI", 10, "bold"))

        # Grid & Y labels
        for i in range(5):
            frac = i / 4
            y = pad_t + frac * plot_h
            val = y_max - frac * (y_max - y_min)
            canvas.create_line(pad_l, y, w - pad_r, y, fill="#263349")
            canvas.create_text(pad_l - 8, y, text=f"{val:.0f}", anchor="e", fill="#94a3b8", font=("Segoe UI", 8))

        # Threshold reference lines
        if ref_lines:
            for ref_val, ref_color, ref_label in ref_lines:
                if y_min <= ref_val <= y_max:
                    ry = pad_t + (1 - (ref_val - y_min) / (y_max - y_min)) * plot_h
                    canvas.create_line(pad_l, ry, w - pad_r, ry, fill=ref_color, dash=(5, 4), width=1.5)
                    canvas.create_text(w - pad_r - 4, ry - 8, text=ref_label, anchor="e", fill=ref_color, font=("Segoe UI", 8, "bold"))

        if len(values) < 2:
            return

        coords = []
        n = len(values)
        for idx, v in enumerate(values):
            v_clamped = max(y_min, min(y_max, v))
            x = pad_l + (idx / max(1, n - 1)) * plot_w
            y = pad_t + (1 - (v_clamped - y_min) / (y_max - y_min)) * plot_h
            coords.extend([x, y])

        # Subtle area fill under the curve
        poly = [coords[0], bottom_y] + coords + [coords[-2], bottom_y]
        canvas.create_polygon(*poly, fill=fill_color, outline="")
        canvas.create_line(*coords, fill=line_color, width=2.5, smooth=False)

    def update_loop(self):
        sample = self.read_sample()
        if sample:
            self.history.append(sample)
            self.full_log.append(sample)

            st_name = sample["state"]
            if st_name == "FAULT":
                self.banner.configure(bg="#b91c1c")
                self.banner_var.set("SENSOR FAULT DETECTED — Check DS18B20 Pin D2 wiring! Cooling forced to 100% failsafe.")
            elif st_name == "CRITICAL" or sample["hw_trip"] == 1:
                self.banner.configure(bg="#dc2626")
                self.banner_var.set(f"CRITICAL OVER-TEMPERATURE ({sample['temp_c']:.1f} °C) — Thermal Cutoff Active | Fan 100%")
            elif st_name == "WARNING":
                self.banner.configure(bg="#d97706")
                self.banner_var.set(f"PRE-EMPTIVE WARNING — Rapid Rise ({sample['dt_dt']:+.2f} °C/s) or Elevated Temp | Fan Active")
            else:
                self.banner.configure(bg="#15803d")
                self.banner_var.set("SYSTEM NORMAL — Semiconductor Temperature Stable")

            self.kpi_temp.configure(text=f"{sample['temp_c']:.1f} °C")
            self.kpi_rate.configure(text=f"{sample['dt_dt']:+.2f} °C/s")
            self.kpi_pwm.configure(text=f"{sample['fan_pwm']} %")
            self.kpi_hw.configure(
                text="TRIPPED (1)" if sample["hw_trip"] == 1 else "ARMED (0)",
                fg="#ef4444" if sample["hw_trip"] == 1 else "#34d399",
            )

        temps = [d["temp_c"] for d in self.history]
        pwms = [d["fan_pwm"] for d in self.history]
        self.draw_chart(
            self.canvas_temp,
            temps,
            "Live Heatsink Temperature (°C) vs. Time",
            15.0,
            70.0,
            "#38bdf8",
            "#1a3552",
            ref_lines=[
                (WARN_TEMP, "#fbbf24", f"Warn ({WARN_TEMP:.0f}°C)"),
                (CRIT_TEMP, "#f87171", f"Critical Trip ({CRIT_TEMP:.0f}°C)"),
            ],
        )
        self.draw_chart(
            self.canvas_pwm,
            pwms,
            "Cooling Fan Output Duty Cycle (%)",
            0.0,
            105.0,
            "#34d399",
            "#153e38",
        )

        self.root.after(250, self.update_loop)

    def export_csv(self):
        if not self.full_log:
            messagebox.showwarning("No Data", "No telemetry recorded yet.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            initialfile=f"thermal_run_{datetime.now().strftime('%H%M%S')}.csv",
        )
        if path:
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=["elapsed_s", "time", "temp_c", "dt_dt", "fan_pwm", "state", "hw_trip"])
                writer.writeheader()
                writer.writerows(self.full_log)
            messagebox.showinfo("Saved", f"Saved {len(self.full_log)} samples to:\n{path}")

    def compare_csvs(self):
        base_path = filedialog.askopenfilename(title="Select Run 1: Unprotected (Cooling Disabled) CSV", filetypes=[("CSV", "*.csv")])
        if not base_path:
            return
        prot_path = filedialog.askopenfilename(title="Select Run 2: Thermal Guardian Active CSV", filetypes=[("CSV", "*.csv")])
        if not prot_path:
            return

        def load_temps(p):
            with open(p, "r", encoding="utf-8") as f:
                return [float(row["temp_c"]) for row in csv.DictReader(f)]

        t_base = load_temps(base_path)
        t_prot = load_temps(prot_path)
        if not t_base or not t_prot:
            messagebox.showerror("Error", "One of the CSV files has no temperature data.")
            return

        win = tk.Toplevel(self.root)
        win.title("Validation Comparison — Unprotected vs. Thermal Guardian")
        win.geometry("860x520")
        win.configure(bg="#0f172a")

        peak_b, peak_p = max(t_base), max(t_prot)
        summary = (
            f"Unprotected Peak: {peak_b:.1f} °C   |   "
            f"Thermal Guardian Peak: {peak_p:.1f} °C   |   "
            f"Peak Temp Reduction: -{peak_b - peak_p:.1f} °C"
        )
        tk.Label(win, text=summary, font=("Segoe UI", 12, "bold"), bg="#162033", fg="#38bdf8", pady=10).pack(fill="x")

        c = tk.Canvas(win, bg="#162033", highlightthickness=0)
        c.pack(fill="both", expand=True, padx=14, pady=14)
        win.update()

        w, h = c.winfo_width(), c.winfo_height()
        pad_l, pad_r, pad_t, pad_b = 55, 25, 35, 35
        pw, ph = w - pad_l - pad_r, h - pad_t - pad_b
        y_min, y_max = 15.0, max(70.0, peak_b + 5.0)

        for i in range(6):
            frac = i / 5
            y = pad_t + frac * ph
            val = y_max - frac * (y_max - y_min)
            c.create_line(pad_l, y, w - pad_r, y, fill="#334155")
            c.create_text(pad_l - 8, y, text=f"{val:.0f}°C", anchor="e", fill="#94a3b8", font=("Segoe UI", 8))

        def plot_series(vals, color):
            pts = []
            for idx, v in enumerate(vals):
                x = pad_l + (idx / max(1, len(vals) - 1)) * pw
                y = pad_t + (1 - (v - y_min) / (y_max - y_min)) * ph
                pts.extend([x, y])
            if len(pts) >= 4:
                c.create_line(*pts, fill=color, width=2.5)

        plot_series(t_base, "#f87171")
        plot_series(t_prot, "#34d399")
        c.create_text(pad_l + 10, 16, text="Red: Unprotected (Cooling Disabled)    |    Green: Thermal Guardian Active", anchor="w", fill="white", font=("Segoe UI", 10, "bold"))


if __name__ == "__main__":
    root = tk.Tk()
    app = ThermalGuardianApp(root)
    root.mainloop()