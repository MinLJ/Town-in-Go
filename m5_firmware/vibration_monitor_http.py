import os, sys, io
import M5
from M5 import *
from machine import Pin, SoftI2C
import time
import struct
import math
import network

try:
    import requests
except:
    import requests2 as requests

WIFI_SSID = "YOUR_WIFI_NAME"
WIFI_PASSWORD = "YOUR_WIFI_PASSWORD"
SERVER_URL = "http://YOUR_COMPUTER_IP:5000/api/v1/vibration"

UPLOAD_INTERVAL_MS = 1000
last_upload_ms = 0

i2c = SoftI2C(scl=Pin(33), sda=Pin(32), freq=100000)
ADXL345_ADDR = 0x53
MPU6886_ADDR = 0x68

title_label = None
status_label = None
adxl_label = None
mpu_label = None
rms_label = None
peak_label = None
wifi_label = None

WINDOW_SIZE = 10
adxl_dyn_buf = []
mpu_dyn_buf = []
gyro_buf = []
adxl_baseline = 1.0
mpu_baseline = 1.0
enter_count = 0
exit_count = 0
current_state = "GOOD"
ENTER_N = 3
EXIT_N = 4
impact_hold_until = 0
IMPACT_HOLD_MS = 600


def write_reg(addr, reg, val):
    i2c.writeto_mem(addr, reg, bytes([val]))


def read_regs(addr, reg, n):
    return i2c.readfrom_mem(addr, reg, n)


def vec_mag(x, y, z):
    return math.sqrt(x * x + y * y + z * z)


def update_buffer(buf, value, maxlen):
    buf.append(value)
    if len(buf) > maxlen:
        buf.pop(0)


def calc_rms(buf):
    if len(buf) == 0:
        return 0.0
    s = 0.0
    for v in buf:
        s += v * v
    return math.sqrt(s / len(buf))


def calc_peak(buf):
    if len(buf) == 0:
        return 0.0
    p = buf[0]
    for v in buf:
        if v > p:
            p = v
    return p


def wifi_connect():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if wlan.isconnected():
        print("Wi-Fi already connected:", wlan.ifconfig())
        return wlan
    print("Connecting Wi-Fi...")
    wlan.connect(WIFI_SSID, WIFI_PASSWORD)
    timeout = 15
    while timeout > 0:
        if wlan.isconnected():
            print("Wi-Fi connected:", wlan.ifconfig())
            return wlan
        time.sleep(1)
        timeout -= 1
    print("Wi-Fi connect failed")
    return wlan


def wifi_is_ok():
    wlan = network.WLAN(network.STA_IF)
    return wlan.isconnected()


def upload_data(display_state, adxl_mag, adxl_dyn, mpu_mag, mpu_dyn,
                gyro_absmax, adxl_dyn_rms, mpu_dyn_rms, gyro_rms):
    payload = {
        "t_ms": time.ticks_ms(),
        "state": display_state,
        "adxl_mag": round(adxl_mag, 4),
        "adxl_dyn": round(adxl_dyn, 4),
        "mpu_mag": round(mpu_mag, 4),
        "mpu_dyn": round(mpu_dyn, 4),
        "gyro_absmax": round(gyro_absmax, 2),
        "adxl_dyn_rms": round(adxl_dyn_rms, 4),
        "mpu_dyn_rms": round(mpu_dyn_rms, 4),
        "gyro_rms": round(gyro_rms, 2),
    }
    try:
        r = requests.post(SERVER_URL, json=payload)
        print("Upload status:", r.status_code)
        try:
            print("Upload resp:", r.text)
        except:
            pass
        try:
            r.close()
        except:
            pass
        return True
    except Exception as e:
        print("Upload failed:", e)
        return False


def init_adxl345():
    devid = read_regs(ADXL345_ADDR, 0x00, 1)[0]
    print("ADXL345 DEVID =", hex(devid))
    write_reg(ADXL345_ADDR, 0x2D, 0x00)
    write_reg(ADXL345_ADDR, 0x31, 0x0B)
    write_reg(ADXL345_ADDR, 0x2C, 0x0A)
    write_reg(ADXL345_ADDR, 0x2D, 0x08)


def read_adxl345():
    data = read_regs(ADXL345_ADDR, 0x32, 6)
    x = struct.unpack('<h', data[0:2])[0]
    y = struct.unpack('<h', data[2:4])[0]
    z = struct.unpack('<h', data[4:6])[0]
    ax = x * 0.0039
    ay = y * 0.0039
    az = z * 0.0039
    return ax, ay, az


def init_mpu6886():
    who = read_regs(MPU6886_ADDR, 0x75, 1)[0]
    print("MPU6886 WHOAMI =", hex(who))
    write_reg(MPU6886_ADDR, 0x6B, 0x00)
    time.sleep_ms(10)
    write_reg(MPU6886_ADDR, 0x1C, 0x10)
    write_reg(MPU6886_ADDR, 0x1B, 0x10)


def read_mpu6886():
    acc = read_regs(MPU6886_ADDR, 0x3B, 6)
    gyr = read_regs(MPU6886_ADDR, 0x43, 6)
    ax = struct.unpack('>h', acc[0:2])[0] / 4096.0
    ay = struct.unpack('>h', acc[2:4])[0] / 4096.0
    az = struct.unpack('>h', acc[4:6])[0] / 4096.0
    gx = struct.unpack('>h', gyr[0:2])[0] / 32.8
    gy = struct.unpack('>h', gyr[2:4])[0] / 32.8
    gz = struct.unpack('>h', gyr[4:6])[0] / 32.8
    return ax, ay, az, gx, gy, gz


def setup_ui():
    global title_label, status_label, adxl_label, mpu_label, rms_label, peak_label, wifi_label
    Widgets.setRotation(1)
    Widgets.fillScreen(0x000000)
    title_label = Widgets.Label("Vibration Monitor", 8, 5, 1.0, 0xFFFFFF, 0x000000, Widgets.FONTS.DejaVu18)
    wifi_label = Widgets.Label("WiFi: INIT", 8, 28, 1.0, 0xAAAAFF, 0x000000, Widgets.FONTS.DejaVu18)
    status_label = Widgets.Label("STATUS: INIT", 8, 50, 1.0, 0xFFFF00, 0x000000, Widgets.FONTS.DejaVu18)
    adxl_label = Widgets.Label("ADXL dyn: --", 8, 75, 1.0, 0xFFFFFF, 0x000000, Widgets.FONTS.DejaVu18)
    mpu_label = Widgets.Label("MPU dyn : --", 8, 98, 1.0, 0xFFFFFF, 0x000000, Widgets.FONTS.DejaVu18)
    rms_label = Widgets.Label("RMS A/M/G: --", 8, 121, 1.0, 0xFFFFFF, 0x000000, Widgets.FONTS.DejaVu18)
    peak_label = Widgets.Label("PK  A/M/G: --", 8, 144, 1.0, 0xFFFFFF, 0x000000, Widgets.FONTS.DejaVu18)


def calibrate_baseline(samples=30):
    global adxl_baseline, mpu_baseline
    print("Calibrating baseline... keep device still")
    s1 = 0.0
    s2 = 0.0
    for _ in range(samples):
        adxl_ax, adxl_ay, adxl_az = read_adxl345()
        mpu_ax, mpu_ay, mpu_az, _, _, _ = read_mpu6886()
        s1 += vec_mag(adxl_ax, adxl_ay, adxl_az)
        s2 += vec_mag(mpu_ax, mpu_ay, mpu_az)
        time.sleep_ms(50)
    adxl_baseline = s1 / samples
    mpu_baseline = s2 / samples
    print("ADXL baseline =", adxl_baseline)
    print("MPU baseline  =", mpu_baseline)


def classify_continuous_state(adxl_dyn_rms, mpu_dyn_rms, gyro_rms):
    score = max(adxl_dyn_rms, mpu_dyn_rms)
    if score < 0.06:
        state = "GOOD"
    elif score < 0.15:
        state = "ACCEPT"
    elif score < 0.30:
        state = "WARN"
    else:
        state = "DANGER"
    if gyro_rms > 140:
        state = "DANGER"
    elif gyro_rms > 80 and state in ["GOOD", "ACCEPT"]:
        state = "WARN"
    return state


def state_level(s):
    if s == "GOOD":
        return 0
    if s == "ACCEPT":
        return 1
    if s == "WARN":
        return 2
    return 3


def apply_hysteresis(target_state):
    global current_state, enter_count, exit_count
    cur = state_level(current_state)
    tgt = state_level(target_state)
    if tgt > cur:
        enter_count += 1
        exit_count = 0
        if enter_count >= ENTER_N:
            current_state = target_state
            enter_count = 0
    elif tgt < cur:
        exit_count += 1
        enter_count = 0
        if exit_count >= EXIT_N:
            current_state = target_state
            exit_count = 0
    else:
        enter_count = 0
        exit_count = 0


def check_impact(adxl_dyn, mpu_dyn, gyro_absmax):
    if adxl_dyn > 0.45:
        return True
    if mpu_dyn > 0.70:
        return True
    if gyro_absmax > 180:
        return True
    return False


def setup():
    M5.begin()
    setup_ui()
    init_adxl345()
    init_mpu6886()
    calibrate_baseline()
    wlan = wifi_connect()
    if wlan.isconnected():
        wifi_label.setText("WiFi: OK")
        wifi_label.setColor(0x40C0FF)
    else:
        wifi_label.setText("WiFi: FAIL")
        wifi_label.setColor(0xFF4040)
    print("t_ms,adxl_mag,adxl_dyn,mpu_mag,mpu_dyn,gyro_absmax,adxl_dyn_rms,mpu_dyn_rms,gyro_rms,state")


def loop():
    global impact_hold_until, last_upload_ms
    M5.update()
    adxl_ax, adxl_ay, adxl_az = read_adxl345()
    mpu_ax, mpu_ay, mpu_az, mpu_gx, mpu_gy, mpu_gz = read_mpu6886()
    adxl_mag = vec_mag(adxl_ax, adxl_ay, adxl_az)
    mpu_mag = vec_mag(mpu_ax, mpu_ay, mpu_az)
    gyro_absmax = max(abs(mpu_gx), abs(mpu_gy), abs(mpu_gz))
    adxl_dyn = abs(adxl_mag - adxl_baseline)
    mpu_dyn = abs(mpu_mag - mpu_baseline)
    update_buffer(adxl_dyn_buf, adxl_dyn, WINDOW_SIZE)
    update_buffer(mpu_dyn_buf, mpu_dyn, WINDOW_SIZE)
    update_buffer(gyro_buf, gyro_absmax, WINDOW_SIZE)
    adxl_dyn_rms = calc_rms(adxl_dyn_buf)
    mpu_dyn_rms = calc_rms(mpu_dyn_buf)
    gyro_rms = calc_rms(gyro_buf)
    adxl_dyn_peak = calc_peak(adxl_dyn_buf)
    mpu_dyn_peak = calc_peak(mpu_dyn_buf)
    gyro_peak = calc_peak(gyro_buf)
    target_state = classify_continuous_state(adxl_dyn_rms, mpu_dyn_rms, gyro_rms)
    apply_hysteresis(target_state)
    now = time.ticks_ms()
    if check_impact(adxl_dyn, mpu_dyn, gyro_absmax):
        impact_hold_until = time.ticks_add(now, IMPACT_HOLD_MS)
    impact_active = time.ticks_diff(impact_hold_until, now) > 0
    display_state = "IMPACT" if impact_active else current_state
    adxl_label.setText("ADXL dyn: {:.3f}g".format(adxl_dyn))
    mpu_label.setText("MPU dyn : {:.3f}g".format(mpu_dyn))
    rms_label.setText("RMS A/M/G:{:.2f}/{:.2f}/{:.0f}".format(adxl_dyn_rms, mpu_dyn_rms, gyro_rms))
    peak_label.setText("PK  A/M/G:{:.2f}/{:.2f}/{:.0f}".format(adxl_dyn_peak, mpu_dyn_peak, gyro_peak))
    if wifi_is_ok():
        wifi_label.setText("WiFi: OK")
        wifi_label.setColor(0x40C0FF)
    else:
        wifi_label.setText("WiFi: LOST")
        wifi_label.setColor(0xFF4040)
    if display_state == "GOOD":
        status_label.setText("STATUS: GOOD")
        status_label.setColor(0x40FF40)
    elif display_state == "ACCEPT":
        status_label.setText("STATUS: ACCEPT")
        status_label.setColor(0xFFFF40)
    elif display_state == "WARN":
        status_label.setText("STATUS: WARN")
        status_label.setColor(0xFFA040)
    elif display_state == "DANGER":
        status_label.setText("STATUS: DANGER")
        status_label.setColor(0xFF4040)
    else:
        status_label.setText("STATUS: IMPACT")
        status_label.setColor(0x40C0FF)
    t = time.ticks_ms()
    print("{},{:.4f},{:.4f},{:.4f},{:.4f},{:.2f},{:.4f},{:.4f},{:.2f},{}".format(
        t, adxl_mag, adxl_dyn, mpu_mag, mpu_dyn, gyro_absmax,
        adxl_dyn_rms, mpu_dyn_rms, gyro_rms, display_state
    ))
    now2 = time.ticks_ms()
    if time.ticks_diff(now2, last_upload_ms) >= UPLOAD_INTERVAL_MS:
        upload_data(display_state, adxl_mag, adxl_dyn, mpu_mag, mpu_dyn,
                    gyro_absmax, adxl_dyn_rms, mpu_dyn_rms, gyro_rms)
        last_upload_ms = now2
    time.sleep_ms(100)


if __name__ == '__main__':
    try:
        setup()
        while True:
            loop()
    except (Exception, KeyboardInterrupt) as e:
        try:
            from utility import print_error_msg
            print_error_msg(e)
        except ImportError:
            print("Error:", e)
