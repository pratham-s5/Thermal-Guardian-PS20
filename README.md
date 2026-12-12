# Thermal Guardian — Real-Time Semiconductor Thermal Protection (PS20)

Real-time semiconductor thermal protection and live telemetry system built for *METANOIA 2026* by *Team PARA*.

## Key Features
- *Continuous Temperature & Rate Monitoring:* Tracks heatsink temperature via a DS18B20 sensor and calculates rate of rise ($dT/dt$) in real time.
- *Automated Multi-Stage Cooling & Alerts:* Triggers status LEDs, an audible buzzer, and an IRLZ44N MOSFET-driven 12V cooling fan across calibrated Warning (35 °C) and Critical (50 °C) thresholds.
- *Live Python Telemetry Dashboard:* Built with Python (tkinter and pyserial) for live temperature/fan graphs, threshold calibration, CSV logging, and 2-run comparison benchmarking.

## How to Run the Dashboard
1. Install pyserial: pip install pyserial
2. Run python dashboard.py
3. Use *Simulator Mode* for offline testing or select your Arduino COM port at 9600 baud for live hardware telemetry.
