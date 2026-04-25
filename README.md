# Vehicle Vibration Monitor

A prototype vehicle vibration monitoring system based on **M5StickC Plus**, **ADXL345**, and **MPU6886**.

It supports:
- real-time vibration sensing
- dynamic RMS / peak analysis
- state classification (`GOOD`, `ACCEPT`, `WARN`, `DANGER`, `IMPACT`)
- Wi-Fi upload to a Flask server
- mobile web dashboard with line charts

## Project structure

```text
.
├── README.md
├── m5_firmware/
│   └── vibration_monitor_http.py
└── server/
    ├── App.py
    └── requirements.txt
```

## 1. M5 firmware

Edit the Wi-Fi configuration in `m5_firmware/vibration_monitor_http.py`:

```python
WIFI_SSID = "your_wifi_name"
WIFI_PASSWORD = "your_wifi_password"
SERVER_URL = "http://<your-computer-ip>:5000/api/v1/vibration"
```

Then run the script in UIFlow2 / MicroPython.

## 2. Server setup

Install Python and Flask:

```bash
python -m pip install -r server/requirements.txt
```

Run the server:

```bash
python server/App.py
```

The dashboard will be available at:

```text
http://<your-computer-ip>:5000/dashboard
```

## 3. API endpoints

- `POST /api/v1/vibration` — receive sensor data
- `GET /api/v1/latest` — latest data record
- `GET /api/v1/history?limit=50` — recent records
- `GET /dashboard` — mobile web dashboard

## 4. Notes

- The repository was initialized from an empty GitHub repository.
- The mobile dashboard is intended as the first stage before building a native mobile app.
