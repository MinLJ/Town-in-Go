from flask import Flask, request, jsonify
from datetime import datetime
import json
import os

app = Flask(__name__)

DATA_FILE = "vibration_log.jsonl"
LATEST_FILE = "latest.json"


def append_record(record: dict):
    with open(DATA_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def save_latest(record: dict):
    with open(LATEST_FILE, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)


def load_latest():
    if not os.path.exists(LATEST_FILE):
        return None
    with open(LATEST_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def load_history(limit: int = 50):
    if not os.path.exists(DATA_FILE):
        return []

    with open(DATA_FILE, "r", encoding="utf-8") as f:
        lines = f.readlines()

    records = []
    for line in lines[-limit:]:
        line = line.strip()
        if not line:
            continue
        try:
            records.append(json.loads(line))
        except Exception:
            pass
    return records


@app.route("/api/v1/vibration", methods=["POST"])
def receive_vibration():
    data = request.get_json(force=True)

    record = {
        "server_time": datetime.now().isoformat(timespec="seconds"),
        **data
    }

    append_record(record)
    save_latest(record)

    return jsonify({"ok": True, "message": "received"})


@app.route("/api/v1/latest", methods=["GET"])
def latest():
    data = load_latest()
    if data is None:
        return jsonify({"ok": False, "message": "no data yet"}), 404
    return jsonify(data)


@app.route("/api/v1/history", methods=["GET"])
def history():
    limit = request.args.get("limit", default=50, type=int)
    limit = max(1, min(limit, 500))
    return jsonify(load_history(limit))


@app.route("/dashboard", methods=["GET"])
def dashboard():
    return """
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>Vehicle Vibration Dashboard</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
  <style>
    body { font-family: Arial, sans-serif; margin: 16px; background: #111; color: #eee; }
    .card { background: #1c1c1c; border-radius: 12px; padding: 14px; margin-bottom: 14px; box-shadow: 0 2px 8px rgba(0,0,0,0.25); }
    .title { font-size: 26px; font-weight: bold; margin-bottom: 8px; }
    .subtitle { font-size: 18px; font-weight: bold; margin-bottom: 8px; }
    .state { font-size: 28px; font-weight: bold; }
    .GOOD { color: #5CFF5C; }
    .ACCEPT { color: #FFE45C; }
    .WARN { color: #FFB35C; }
    .DANGER { color: #FF5C5C; }
    .IMPACT { color: #5CC8FF; }
    .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
    .metric { font-size: 16px; margin: 6px 0; }
    .chart-wrap { height: 280px; }
    table { width: 100%; border-collapse: collapse; font-size: 14px; }
    th, td { border-bottom: 1px solid #333; padding: 8px; text-align: left; }
    @media (max-width: 700px) { .grid { grid-template-columns: 1fr; } .chart-wrap { height: 240px; } }
  </style>
</head>
<body>
  <div class="card">
    <div class="title">Vehicle Vibration Dashboard</div>
    <div class="metric">设备状态：<span id="state" class="state">--</span></div>
    <div class="metric">更新时间：<span id="updated">--</span></div>
  </div>

  <div class="grid">
    <div class="card">
      <div class="subtitle">当前数值</div>
      <div class="metric">ADXL RMS: <span id="adxl_rms">--</span></div>
      <div class="metric">MPU RMS: <span id="mpu_rms">--</span></div>
      <div class="metric">Gyro RMS: <span id="gyro_rms">--</span></div>
      <div class="metric">ADXL dyn: <span id="adxl_dyn">--</span></div>
      <div class="metric">MPU dyn: <span id="mpu_dyn">--</span></div>
      <div class="metric">Gyro abs max: <span id="gyro_absmax">--</span></div>
    </div>

    <div class="card">
      <div class="subtitle">说明</div>
      <div class="metric">GOOD：正常</div>
      <div class="metric">ACCEPT：轻微振动，可接受</div>
      <div class="metric">WARN：持续振动偏大</div>
      <div class="metric">DANGER：持续振动明显异常</div>
      <div class="metric">IMPACT：短时冲击 / 轻敲事件</div>
    </div>
  </div>

  <div class="card">
    <div class="subtitle">RMS 折线图</div>
    <div class="chart-wrap"><canvas id="rmsChart"></canvas></div>
  </div>

  <div class="card">
    <div class="subtitle">动态分量折线图</div>
    <div class="chart-wrap"><canvas id="dynChart"></canvas></div>
  </div>

  <div class="card">
    <div class="subtitle">最近记录</div>
    <table>
      <thead>
        <tr><th>时间</th><th>状态</th><th>ADXL RMS</th><th>MPU RMS</th><th>Gyro RMS</th></tr>
      </thead>
      <tbody id="history_body"></tbody>
    </table>
  </div>

  <script>
    let rmsChart = null;
    let dynChart = null;
    function buildOrUpdateCharts(labels, adxlRms, mpuRms, gyroRms, adxlDyn, mpuDyn) {
      const rmsCtx = document.getElementById('rmsChart').getContext('2d');
      const dynCtx = document.getElementById('dynChart').getContext('2d');
      if (!rmsChart) {
        rmsChart = new Chart(rmsCtx, {
          type: 'line',
          data: { labels: labels, datasets: [
            { label: 'ADXL RMS', data: adxlRms, tension: 0.25 },
            { label: 'MPU RMS', data: mpuRms, tension: 0.25 },
            { label: 'Gyro RMS', data: gyroRms, tension: 0.25 }
          ]},
          options: { responsive: true, maintainAspectRatio: false, animation: false,
            scales: { x: { ticks: { color: '#ccc' }, grid: { color: '#333' } }, y: { ticks: { color: '#ccc' }, grid: { color: '#333' } } },
            plugins: { legend: { labels: { color: '#eee' } } } }
        });
      } else {
        rmsChart.data.labels = labels;
        rmsChart.data.datasets[0].data = adxlRms;
        rmsChart.data.datasets[1].data = mpuRms;
        rmsChart.data.datasets[2].data = gyroRms;
        rmsChart.update();
      }
      if (!dynChart) {
        dynChart = new Chart(dynCtx, {
          type: 'line',
          data: { labels: labels, datasets: [
            { label: 'ADXL dyn', data: adxlDyn, tension: 0.25 },
            { label: 'MPU dyn', data: mpuDyn, tension: 0.25 }
          ]},
          options: { responsive: true, maintainAspectRatio: false, animation: false,
            scales: { x: { ticks: { color: '#ccc' }, grid: { color: '#333' } }, y: { ticks: { color: '#ccc' }, grid: { color: '#333' } } },
            plugins: { legend: { labels: { color: '#eee' } } } }
        });
      } else {
        dynChart.data.labels = labels;
        dynChart.data.datasets[0].data = adxlDyn;
        dynChart.data.datasets[1].data = mpuDyn;
        dynChart.update();
      }
    }

    async function refreshData() {
      try {
        const latestResp = await fetch('/api/v1/latest');
        const latest = await latestResp.json();
        const stateEl = document.getElementById('state');
        stateEl.textContent = latest.state ?? '--';
        stateEl.className = 'state ' + (latest.state ?? '');
        document.getElementById('updated').textContent = latest.server_time ?? '--';
        document.getElementById('adxl_rms').textContent = latest.adxl_dyn_rms ?? '--';
        document.getElementById('mpu_rms').textContent = latest.mpu_dyn_rms ?? '--';
        document.getElementById('gyro_rms').textContent = latest.gyro_rms ?? '--';
        document.getElementById('adxl_dyn').textContent = latest.adxl_dyn ?? '--';
        document.getElementById('mpu_dyn').textContent = latest.mpu_dyn ?? '--';
        document.getElementById('gyro_absmax').textContent = latest.gyro_absmax ?? '--';

        const histResp = await fetch('/api/v1/history?limit=50');
        const hist = await histResp.json();
        const labels = hist.map((item, idx) => idx + 1);
        const adxlRms = hist.map(item => item.adxl_dyn_rms ?? null);
        const mpuRms = hist.map(item => item.mpu_dyn_rms ?? null);
        const gyroRms = hist.map(item => item.gyro_rms ?? null);
        const adxlDyn = hist.map(item => item.adxl_dyn ?? null);
        const mpuDyn = hist.map(item => item.mpu_dyn ?? null);
        buildOrUpdateCharts(labels, adxlRms, mpuRms, gyroRms, adxlDyn, mpuDyn);

        const tbody = document.getElementById('history_body');
        tbody.innerHTML = '';
        hist.slice().reverse().forEach(item => {
          const tr = document.createElement('tr');
          tr.innerHTML = `<td>${item.server_time ?? '--'}</td><td class="${item.state ?? ''}">${item.state ?? '--'}</td><td>${item.adxl_dyn_rms ?? '--'}</td><td>${item.mpu_dyn_rms ?? '--'}</td><td>${item.gyro_rms ?? '--'}</td>`;
          tbody.appendChild(tr);
        });
      } catch (err) {
        console.error(err);
      }
    }
    refreshData();
    setInterval(refreshData, 1000);
  </script>
</body>
</html>
    """


@app.route("/")
def home():
    return """
    <h2>Vehicle Vibration Monitor API</h2>
    <p>POST data to <code>/api/v1/vibration</code></p>
    <p>View latest data at <code>/api/v1/latest</code></p>
    <p>View history at <code>/api/v1/history?limit=50</code></p>
    <p>Dashboard at <code>/dashboard</code></p>
    """


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
