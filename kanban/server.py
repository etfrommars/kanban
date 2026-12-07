#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Kanban 后端服务（Python 标准库，无第三方依赖）
- 提供看板网页（PC / 手机共用）
- 提供 JSON API，SQLite 存储
用法: python server.py  （默认 0.0.0.0:8080）
"""
import calendar
import ctypes
import datetime
import io
import json
import os
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_MOUSE_DEBUG = os.environ.get("MOUSE_DEBUG") == "1"

import base64
try:
    import qrcode
except Exception:
    qrcode = None
try:
    import iconex
except Exception:
    iconex = None
try:
    import psutil
except Exception:
    psutil = None
try:
    import win32clipboard
except Exception:
    win32clipboard = None


# ---------- 面板数据 ----------

_CLIP_HIST = []          # 剪贴板历史（最近 3 条）
_CLIP_HIST_LOCK = threading.Lock()


def _clip_type(t):
    if t.startswith("http://") or t.startswith("https://"):
        return "URL"
    if len(t) > 120:
        return "LONG"
    if any(c in t for c in "{};") or "=>" in t:
        return "CODE"
    return "TXT"


def get_clipboard():
    """读取系统剪贴板，内容变化时记入历史（保留最近 3 条）"""
    text = ""
    if win32clipboard:
        try:
            win32clipboard.OpenClipboard()
            try:
                data = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
            except Exception:
                data = None
            finally:
                try:
                    win32clipboard.CloseClipboard()
                except Exception:
                    pass
            text = data if isinstance(data, str) else ""
        except Exception:
            text = ""
    if text:
        with _CLIP_HIST_LOCK:
            if not _CLIP_HIST or _CLIP_HIST[0]["text"] != text:
                _CLIP_HIST.insert(0, {
                    "text": text,
                    "time": datetime.datetime.now().strftime("%H:%M"),
                    "type": _clip_type(text),
                })
                del _CLIP_HIST[3:]
    return text


def get_clip_history():
    get_clipboard()
    with _CLIP_HIST_LOCK:
        return list(_CLIP_HIST)


_CAL_CACHE = {"key": None, "data": None}

# 公历法定节假日（月, 日) -> 名称
_CN_HOLIDAYS = {
    (1, 1): "元旦", (2, 14): "情人节", (3, 8): "妇女节", (4, 1): "愚人节",
    (5, 1): "劳动节", (5, 4): "青年节", (6, 1): "儿童节", (7, 1): "建党节",
    (8, 1): "建军节", (9, 10): "教师节", (10, 1): "国庆节", (12, 25): "圣诞节",
}

# timor.tech 法定节假日/调休（按年缓存，一次拉整年）
_HOLIDAY_CACHE = {"key": None, "data": {}}


def _fetch_holidays_year(year):
    """拉取整年法定节假日/调休。返回 { "M-D": {"name":..,"off":bool} }。失败返回 {}。"""
    import json as _json
    import urllib.request
    url = "https://timor.tech/api/holiday/year/%d/" % year
    req = urllib.request.Request(url, headers={"User-Agent": "kanban-panel"})
    raw = urllib.request.urlopen(req, timeout=5).read().decode("utf-8", "replace")
    obj = _json.loads(raw)
    out = {}
    hol = obj.get("holiday") or {}
    for k, v in hol.items():
        if not isinstance(v, dict):
            continue
        name = v.get("name") or ""
        if name:
            out[k] = {"name": name, "off": bool(v.get("holiday"))}
    return out


def get_holidays(year, month):
    """返回当月 { "M-D": {"name":..,"off":bool} }。off=True 放假，False 调休补班。
    按年缓存；失败返回 {}（用本地表兜底）。"""
    key = str(year)
    if _HOLIDAY_CACHE["key"] == key:
        allyear = _HOLIDAY_CACHE["data"]
    else:
        try:
            allyear = _fetch_holidays_year(year)
        except Exception:
            allyear = {}
        _HOLIDAY_CACHE["key"] = key
        _HOLIDAY_CACHE["data"] = allyear
    prefix = "%d-" % month
    return dict((k, v) for k, v in allyear.items() if k.startswith(prefix))


def get_calendar():
    now = datetime.datetime.now()
    key = "%d-%d" % (now.year, now.month)
    if _CAL_CACHE["key"] == key:
        return _CAL_CACHE["data"]
    cal = calendar.Calendar(firstweekday=0)
    weeks = cal.monthdatescalendar(now.year, now.month)
    # 固定显示 5 行；若某月溢出到第 6 行，取"包含当日"的 5 行窗口，
    # 保证当日始终可见（被窗口切掉的上/下旬日期让给相邻月）。
    if len(weeks) > 5:
        today_idx = 0
        for i, w in enumerate(weeks):
            if now.date() in w:
                today_idx = i
                break
        start = max(0, min(today_idx - 2, len(weeks) - 5))
        weeks = weeks[start:start + 5]
    grid = []
    lunar_today = ""
    hol = get_holidays(now.year, now.month)  # timor.tech 法定节假日/调休
    for w in weeks:
        row = []
        for d in w:
            cell = {
                "day": d.day,
                "month": d.month,
                "today": (d == now.date()),
                "lunar": "",
                "sec": "",   # 日期下方副文本（节日/节气/农历）
                "kind": "",  # holiday / solar / lunar / offwork
            }
            # 农历（cnlunar 本地算，作为兜底）
            try:
                import cnlunar
                lu = cnlunar.Lunar(datetime.datetime(d.year, d.month, d.day, 12),
                                   godType="8char")
                cell["lunar"] = lu.lunarMonthCn if lu.lunarDay == 1 else lu.lunarDayCn
                st = (lu.todaySolarTerms or "").strip()
                if st and st != "无":
                    cell["sec"] = st
                    cell["kind"] = "solar"
                if d == now.date():
                    mc = lu.lunarMonthCn
                    for suf in ("大", "小"):
                        if mc.endswith(suf):
                            mc = mc[:-1]
                            break
                    if not mc.endswith("月"):
                        mc += "月"  # lunarMonthCn 有时是"十月大"有时"十月"，统一成"十月"
                    lunar_today = "%s%s" % (mc, lu.lunarDayCn)
                    if st and st != "无":
                        lunar_today += " · " + st
            except Exception:
                pass
            # 公历传统节日（本地表）
            holi = _CN_HOLIDAYS.get((d.month, d.day))
            if holi:
                cell["sec"] = holi
                cell["kind"] = "holiday"
            # timor.tech 法定节假日/调休（最高优先级）
            hk = "%d-%d" % (d.month, d.day)
            if hk in hol:
                info = hol[hk]
                if info.get("off"):
                    cell["sec"] = info["name"]
                    cell["kind"] = "holiday"
                else:
                    cell["sec"] = "班"
                    cell["kind"] = "offwork"
            row.append(cell)
        grid.append(row)
    data = {
        "year": now.year,
        "month": now.month,
        "today": now.day,
        "weeks": grid,
        "weekdays": ["一", "二", "三", "四", "五", "六", "日"],
        "lunarToday": lunar_today,
    }
    _CAL_CACHE["key"] = key
    _CAL_CACHE["data"] = data
    return data
_VRAM_CACHE = {"t": 0, "data": None}


def _vram_nvidia_smi():
    """N 卡：nvidia-smi（已用/总/利用率）。返回 (used,total,percent,method) 或 None。"""
    import subprocess
    exe = None
    for p in ("nvidia-smi.exe",
              r"C:\Windows\System32\nvidia-smi.exe",
              r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe"):
        if p == "nvidia-smi.exe":
            import shutil
            if shutil.which("nvidia-smi"):
                exe = "nvidia-smi"
                break
        elif os.path.exists(p):
            exe = p
            break
    if not exe:
        return None
    try:
        raw = subprocess.check_output(
            [exe, "--query-gpu=memory.used,memory.total,utilization.gpu",
             "--format=csv,noheader,nounits"],
            timeout=4)
        line = raw.decode("utf-8", "replace").strip().splitlines()[0]
        parts = [x.strip() for x in line.split(",")]
        used = int(float(parts[0])) * 1024 * 1024
        total = int(float(parts[1])) * 1024 * 1024
        pct = round(used * 100.0 / total, 1) if total else None
        return (used, total, pct, "NVIDIA")
    except Exception:
        return None


def _vram_amd_smi():
    """A 卡：amd-smi / rocm-smi。返回 (used,total,percent,method) 或 None。"""
    import subprocess
    for exe in ("amd-smi.exe", "rocm-smi.exe"):
        try:
            import shutil
            if not shutil.which(exe):
                continue
            raw = subprocess.check_output([exe, "metric", "--csv"], timeout=4)
            txt = raw.decode("utf-8", "replace")
            # 解析 vram used/total（字段名随版本，做宽松匹配）
            used = total = None
            for ln in txt.splitlines():
                low = ln.lower()
                if "vram" in low and "used" in low:
                    nums = [s for s in ln.replace(",", " ").split() if s.isdigit()]
                    if len(nums) >= 2:
                        used, total = int(nums[-2]) * 1024 * 1024, int(nums[-1]) * 1024 * 1024
            if used is not None and total:
                pct = round(used * 100.0 / total, 1)
                return (used, total, pct, "AMD")
        except Exception:
            continue
    return None


def _ensure_gpu_cache():
    """确保 WMI 显卡缓存已初始化（get_vram 可能先于 get_sysinfo 被调用）。"""
    if _GPU_CACHE:
        return
    try:
        import win32com.client
        wmi = win32com.client.Dispatch("WbemScripting.SWbemLocator")
        svc = wmi.ConnectServer(".", "root\\cimv2")
        for g in svc.ExecQuery("SELECT Name,AdapterRAM FROM Win32_VideoController"):
            name = str(g.Name)
            # 跳过虚拟显卡（远程/投屏软件的 Idd 虚拟设备）
            low = name.lower()
            if "idd" in low or "virtual" in low or "oray" in low:
                continue
            _GPU_CACHE.append({"name": name, "mem": int(g.AdapterRAM or 0)})
    except Exception:
        pass


def _vram_perfcounter():
    """兜底：Windows 性能计数器 'GPU Engine' 的 Dedicated Usage（只算专用显存），
    总量取 WMI 显卡 AdapterRAM。任意品牌显卡（Win10+）可用。"""
    try:
        import win32pdh
        _ensure_gpu_cache()
        total = 0
        for g in _GPU_CACHE:
            total = max(total, g.get("mem", 0))
        if total <= 0:
            return None
        _, paths = win32pdh.EnumObjectItems(None, None, "GPU Engine",
                                            win32pdh.PERF_DETAIL_WIZARD)
        # 只取 Dedicated Usage 且物理 GPU 的实例（排除 shared / vGPU）
        targets = [p for p in paths
                   if "dedicated usage" in p.lower() and "phys" in p.lower()]
        if not targets:
            targets = [p for p in paths if "dedicated usage" in p.lower()]
        if not targets:
            return None
        q = win32pdh.OpenQuery()
        used = 0
        try:
            hcs = []
            for p in targets:
                try:
                    hcs.append(win32pdh.AddCounter(q, p))
                except Exception:
                    continue
            if not hcs:
                return None
            win32pdh.CollectQueryData(q)
            time.sleep(0.2)
            win32pdh.CollectQueryData(q)
            for hc in hcs:
                try:
                    _, val = win32pdh.GetFormattedCounterValue(
                        hc, win32pdh.PDH_FMT_LARGE)
                    used += int(val)
                except Exception:
                    continue
        finally:
            win32pdh.CloseQuery(q)
        if used > 0:
            pct = round(used * 100.0 / total, 1)
            return (used, total, pct, "性能计数器")
        return (None, total, None, "性能计数器")
    except Exception:
        return None


def get_vram():
    """跨品牌显存占用：N 卡 → A 卡 → 性能计数器兜底。带 2 秒缓存。"""
    now = time.time()
    if _VRAM_CACHE["data"] and now - _VRAM_CACHE["t"] < 2:
        return _VRAM_CACHE["data"]
    _ensure_gpu_cache()  # 确保总量来源就绪
    data = None
    for fn in (_vram_nvidia_smi, _vram_amd_smi, _vram_perfcounter):
        try:
            data = fn()
        except Exception:
            data = None
        if data:
            break
    if data:
        used, total, pct, method = data
        out = {"total": total, "used": used, "percent": pct, "method": method}
    else:
        total = _GPU_CACHE[0].get("mem", 0) if _GPU_CACHE else 0
        # 无厂商 SDK 且无内存计数器（多为 Intel/AMD 核显）→ 只能给总容量
        out = {"total": total, "used": None, "percent": None,
               "method": "核显·不支持占用" if total else ""}
    _VRAM_CACHE["t"] = now
    _VRAM_CACHE["data"] = out
    return out


def get_sysinfo():
    out = {"cpu": None, "mem": None, "gpu": []}
    if psutil:
        try:
            out["cpu"] = {
                "percent": round(psutil.cpu_percent(interval=0.2), 1),
                "cores": psutil.cpu_count(logical=True),
                "physical": psutil.cpu_count(logical=False),
                "freq": round(psutil.cpu_freq().current, 0) if psutil.cpu_freq() else 0,
            }
        except Exception:
            pass
        try:
            m = psutil.virtual_memory()
            out["mem"] = {
                "total": m.total, "used": m.used, "free": m.available,
                "percent": round(m.percent, 1),
            }
        except Exception:
            pass
    # GPU：名称/显存来自 WMI，启动时缓存一次（COM 在多线程下不稳）
    if not _GPU_CACHE:
        try:
            import win32com.client
            wmi = win32com.client.Dispatch("WbemScripting.SWbemLocator")
            svc = wmi.ConnectServer(".", "root\\cimv2")
            for g in svc.ExecQuery("SELECT Name,AdapterRAM,DriverVersion FROM Win32_VideoController"):
                _GPU_CACHE.append({
                    "name": str(g.Name),
                    "mem": int(g.AdapterRAM or 0),
                    "driver": str(g.DriverVersion),
                })
        except Exception:
            pass
    out["gpu"] = _GPU_CACHE
    # 显存：跨品牌自动检测（N 卡 nvidia-smi → A 卡 amd-smi → 性能计数器兜底）。
    # 换到别的 PC 会自动选可用的后端，无需改代码。
    out["vram"] = get_vram()
    return out


def get_dashboard():
    now = datetime.datetime.now()
    d = get_sysinfo()
    d["clipboard"] = get_clipboard()
    d["clipHistory"] = get_clip_history()
    d["time"] = now.strftime("%Y-%m-%d %H:%M:%S")
    d["calendar"] = get_calendar()
    d["qwen"] = qwen_quota()
    d["buttons"] = get_buttons_public()
    return d


QWEN_NODE = r"C:\Program Files\nodejs\node.exe"
QWEN_JS = r"C:\Users\yoki_\AppData\Roaming\npm\node_modules\@qianwenai\qianwen-cli\dist\bin\qianwen.js"
_QWEN_CACHE = None
_QWEN_TS = 0.0


def _run_qianwen(*args):
    import subprocess
    r = subprocess.run([QWEN_NODE, QWEN_JS] + list(args), capture_output=True, timeout=90,
                       text=True, encoding="utf-8", errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return r.stdout


def qwen_quota():
    """千问额度：Token Plan（订阅）+ 免费额度（按模型）。后台刷新，立即返回缓存。"""
    if _QWEN_CACHE is not None and (time.time() - _QWEN_TS) < 300:
        return _QWEN_CACHE
    if _QWEN_CACHE is None:
        return {"status": "loading", "tokenplan": None, "free": []}
    return _QWEN_CACHE


def _qwen_refresh_loop():
    while True:
        try:
            _fetch_qwen()
        except Exception:
            pass
        time.sleep(300)


def _fetch_qwen():
    global _QWEN_CACHE, _QWEN_TS
    out = {"status": "ok", "tokenplan": None, "free": [], "error": None}
    try:
        data = json.loads(_run_qianwen("usage", "free-tier", "--format", "json"))
        arr = data.get("free_tier", [])
        out["free"] = [{
            "model": m.get("model_id"),
            "remaining": m["quota"].get("remaining"),
            "total": m["quota"].get("total"),
            "unit": m["quota"].get("unit"),
            "pct": m["quota"].get("used_pct"),
            "reset": m["quota"].get("resetDate"),
        } for m in arr if m.get("quota", {}).get("status") == "valid"][:6]
    except Exception as e:
        out["error"] = "free-tier: %s" % e
    try:
        tp = json.loads(_run_qianwen("subscription", "tokenplan", "status", "--format", "json"))
        ind = tp.get("individual", {}) or {}
        team = tp.get("team", {}) or {}
        out["tokenplan"] = {
            "status": ind.get("status"),
            "spec": ind.get("specCode"),
            "remainingDays": ind.get("remainingDays"),
            "fiveHour": team.get("fiveHourCredits"),
            "weekly": team.get("weeklyCredits"),
        }
    except Exception as e:
        out["error"] = (out["error"] or "") + " | tokenplan: %s" % e
    _QWEN_CACHE = out
    _QWEN_TS = time.time()
    return out


def _lan_ip():
    """探测本机局域网出口 IP（不真正发包）。失败回退 hostname 解析。"""
    try:
        _s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            _s.connect(("8.8.8.8", 80))
            ip = _s.getsockname()[0]
        finally:
            _s.close()
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass
    try:
        return socket.gethostbyname(socket.gethostname())
    except Exception:
        return "127.0.0.1"


# 已连接设备：{ip: 最后活跃时间戳}
_DEVICES = {}
_DEV_LOCK = threading.Lock()
_DEV_TTL = 300  # 5 分钟内活跃视为已连接


def _note_device(ip):
    if not ip:
        return
    with _DEV_LOCK:
        _DEVICES[ip] = time.time()


def _active_devices():
    now = time.time()
    with _DEV_LOCK:
        return [ip for ip, ts in _DEVICES.items() if now - ts < _DEV_TTL]


if getattr(sys, "frozen", False):
    # PyInstaller onefile：server.py 与 static/ 都被打进 _MEIPASS/kanban/
    # （app.py 从 _MEIPASS/kanban 加载本模块）。配置/数据库放在 exe 真实目录。
    BASE = os.path.dirname(sys.executable)
    _BUNDLED = os.path.join(getattr(sys, "_MEIPASS", BASE), "kanban")
else:
    BASE = os.path.dirname(os.path.abspath(__file__))
    _BUNDLED = BASE
STATIC = os.path.join(_BUNDLED, "static")
DB = os.path.join(BASE, "kanban.db")
# 端口：默认 8080，可被 app.py 设置，或用环境变量 KANBAN_PORT 覆盖
PORT = int(os.environ.get("KANBAN_PORT", "8080"))


# ---------- 配置文件（与 exe 同目录） ----------
CONFIG_PATH = os.path.join(BASE, "config.json")
CONFIG_DEFAULTS = {"port": 8080, "autostart": False}


def get_config():
    cfg = dict(CONFIG_DEFAULTS)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
    except Exception:
        pass
    return cfg


def save_config(cfg):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        print("save_config failed:", e)
        return False


# ---------- 开机自启（注册表 HKCU Run） ----------
_REG_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
_APP_NAME = "KanbanBoard"


def set_autostart(enable):
    try:
        import winreg
        exe = sys.executable if getattr(sys, "frozen", False) else os.path.abspath(sys.argv[0])
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _REG_RUN, 0, winreg.KEY_SET_VALUE)
        try:
            if enable:
                winreg.SetValueEx(key, _APP_NAME, 0, winreg.REG_SZ, '"%s"' % exe)
            else:
                try:
                    winreg.DeleteValue(key, _APP_NAME)
                except FileNotFoundError:
                    pass
        finally:
            winreg.CloseKey(key)
        return True
    except Exception as e:
        print("set_autostart failed:", e)
        return False

db_lock = threading.Lock()
_GPU_CACHE = []


def db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS lists(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            position INTEGER NOT NULL DEFAULT 0)""")
        c.execute("""CREATE TABLE IF NOT EXISTS cards(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            list_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            position INTEGER NOT NULL DEFAULT 0)""")
        # 第二屏：15 个快捷键/应用按钮（固定位号 1-15）
        c.execute("""CREATE TABLE IF NOT EXISTS buttons(
            pos INTEGER PRIMARY KEY,
            label TEXT NOT NULL DEFAULT '',
            kind TEXT NOT NULL DEFAULT 'none',
            value TEXT NOT NULL DEFAULT '',
            icon BLOB)""")
        # 旧库迁移：已有 buttons 表但缺 icon 列时补上
        cols = [r[1] for r in c.execute("PRAGMA table_info(buttons)").fetchall()]
        if "icon" not in cols:
            c.execute("ALTER TABLE buttons ADD COLUMN icon BLOB")

        for i in range(1, 16):
            c.execute("INSERT OR IGNORE INTO buttons(pos,label,kind,value) VALUES(?,?,?,?)",
                      (i, "位 %d" % i, "none", ""))


def get_buttons():
    """返回 15 个按钮完整配置（含 value），仅供 PC 配置页 GET /api/buttons。"""
    with db() as c:
        rows = c.execute("SELECT pos,label,kind,value FROM buttons ORDER BY pos").fetchall()
    return [{"pos": r["pos"], "label": r["label"], "kind": r["kind"], "value": r["value"]} for r in rows]


def get_buttons_public():
    """返回 15 个按钮（不含 value），下发给手机第二屏，避免泄露程序路径。"""
    with db() as c:
        rows = c.execute("SELECT pos,label,kind FROM buttons ORDER BY pos").fetchall()
    return [{"pos": r["pos"], "label": r["label"], "kind": r["kind"]} for r in rows]


def get_button_full(pos):
    with db() as c:
        return c.execute("SELECT pos,label,kind,value,icon FROM buttons WHERE pos=?", (pos,)).fetchone()


def save_button(pos, label, kind, value):
    with db_lock, db() as c:
        c.execute("UPDATE buttons SET label=?,kind=?,value=? WHERE pos=?",
                  (label, kind, value, pos))


def _extract_app_icon(value):
    """从 app 路径提取真实图标 PNG 字节，失败返回 None。"""
    if iconex is None or not value:
        return None
    import io as _io
    buf = _io.BytesIO()
    try:
        if iconex.extract_icon(value.strip(), buf, 96):
            return buf.getvalue()
    except Exception:
        pass
    return None


def _button_icon(pos):
    """取按钮图标 PNG 字节。只显示真实程序图标（app 抽取成功）；
    快捷键 / 抽取失败的应用 / 未配置格一律不出图标（不再画默认框）。"""
    r = get_button_full(pos)
    if not r:
        return None
    kind = r["kind"]
    blob = None
    if kind == "app":
        blob = _extract_app_icon(r["value"])  # 抽不到就是 None，不回退默认框
    if not blob:
        # 无真实图标：清掉残留缓存，返回空（前端只显示文字）
        if r["icon"]:
            try:
                with db_lock, db() as c:
                    c.execute("UPDATE buttons SET icon=NULL WHERE pos=?", (pos,))
            except Exception:
                pass
        return None
    if blob != r["icon"]:
        try:
            with db_lock, db() as c:
                c.execute("UPDATE buttons SET icon=? WHERE pos=?", (blob, pos))
        except Exception:
            pass
    return blob


# ---------- 应用启动切换（没开→启动 / 在桌面→最小化 / 最小化→唤前台）----------
_SW_MINIMIZE = 6
_SW_RESTORE = 9
_GWL_STYLE = -16
_GWL_EXSTYLE = -20
_WS_VISIBLE = 0x10000000
_WS_EX_APPWINDOW = 0x00040000  # 有任务栏按钮 = 主窗口
_DWMWA_CLOAKED = 14


class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


def _proc_exe_name(value):
    """从路径里取可执行文件名（小写，含 .exe），用于匹配进程。"""
    v = (value or "").strip().strip('"')
    # 直接取最后一段，能正确处理带空格的路径（如 E:\Penleaf V1.21.0\Penleaf.exe）
    name = os.path.basename(v.replace("/", "\\")).lower()
    return name


def _toggle_app_window(exe_name):
    """找到 exe_name 进程的可见窗口并切换：最小化↔唤到前台。返回是否找到进程。"""
    if _user32 is None or not exe_name:
        return False
    k32 = ctypes.windll.kernel32
    TH32CS_SNAPPROCESS = 0x00000002

    class PEB(ctypes.Structure):
        _fields_ = [("dwSize", ctypes.c_ulong), ("cntUsage", ctypes.c_ulong),
                    ("th32ProcessID", ctypes.c_ulong),
                    ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                    ("th32ModuleID", ctypes.c_ulong), ("cntThreads", ctypes.c_ulong),
                    ("th32ParentProcessID", ctypes.c_ulong), ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", ctypes.c_ulong), ("szExeFile", ctypes.c_wchar * 260)]

    k32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    k32.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.POINTER(PEB)]
    k32.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(PEB)]
    # 前缀匹配：有的程序 launcher 起的子进程会改名（如 WorkBuddyAI.exe → WorkBuddyAI-app.exe），
    # 按去掉 .exe 的基名做前缀匹配才能命中。
    prefix = exe_name[:-4] if exe_name.lower().endswith(".exe") else exe_name
    pids = []
    h = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if h:
        pe = PEB()
        pe.dwSize = ctypes.sizeof(PEB)
        if k32.Process32FirstW(h, ctypes.byref(pe)):
            while True:
                img = (pe.szExeFile or "").lower()
                # 精确匹配，或前缀+分隔符（WorkBuddyAI → WorkBuddyAI-app，但 edge 不误匹配 edgemanager）
                if img and (img == exe_name or
                            (img.startswith(prefix) and len(img) > len(prefix) and
                             img[len(prefix)] in ("-", "_", " "))):
                    pids.append(pe.th32ProcessID)
                if not k32.Process32NextW(h, ctypes.byref(pe)):
                    break
        k32.CloseHandle(h)
    if not pids:
        return False

    user32 = _user32
    try:
        user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
        user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
        user32.GetWindowTextLengthW.argtypes = [ctypes.c_void_p]
        user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
        user32.IsIconic.argtypes = [ctypes.c_void_p]
        user32.IsZoomed.argtypes = [ctypes.c_void_p]
        user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
    except Exception:
        pass
    try:
        ctypes.windll.dwmapi.DwmGetWindowAttribute.argtypes = [
            ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(ctypes.c_int), ctypes.c_uint]
    except Exception:
        pass

    found = []

    def _cb(hwnd, _l):
        try:
            hwnd = ctypes.c_void_p(hwnd)
            pid = ctypes.c_ulong(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value in pids and user32.IsWindowVisible(hwnd):
                cloaked = ctypes.c_int(0)
                try:
                    ctypes.windll.dwmapi.DwmGetWindowAttribute(
                        hwnd, _DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
                except Exception:
                    pass
                if cloaked.value == 0:
                    found.append(hwnd)
        except Exception:
            pass
        return True

    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    user32.EnumWindows(WNDENUMPROC(_cb), 0)
    if not found:
        # 进程在但没有可见窗口（如 Electron 托盘常驻、窗口未开）：
        # 返回 False 让 run_action 照常启动/唤起窗口，否则会"没反应"。
        return False
    # 把该程序所有可见顶层窗口（主窗口+宠物等附属窗）作为一个整体切换：
    # 任一窗口正常显示 → 全部最小化；全部已最小化 → 全部还原到前台。
    any_shown = False
    for h in found:
        try:
            if not user32.IsIconic(h):
                any_shown = True
                break
        except Exception:
            pass
    if any_shown:
        for h in found:
            user32.ShowWindow(h, _SW_MINIMIZE)
    else:
        for h in found:
            user32.ShowWindow(h, _SW_RESTORE)
        try:
            user32.SetForegroundWindow(found[0])
        except Exception:
            pass
    return True


_action_last = {}  # pos -> 上次执行时间戳，后端去重（手机双触发兜底）


def _count_visible_windows():
    """统计当前桌面可见顶层窗口数（用于判断启动是否真的弹出了窗口）。"""
    cnt = [0]

    def _cb(hwnd, _l):
        try:
            hwnd = ctypes.c_void_p(hwnd)
            if _user32 is not None and _user32.IsWindowVisible(hwnd):
                cnt[0] += 1
        except Exception:
            pass
        return True

    try:
        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        _user32.EnumWindows(WNDENUMPROC(_cb), 0)
    except Exception:
        pass
    return cnt[0]


def _launch_app(value):
    """启动程序。先 os.startfile（支持应用别名/UWP 如 calc.exe）；再轮询最多 6 秒看是否
    弹出新窗口——弹了就成功（兼容 WorkBuddy 等启动慢的应用）；始终没新窗口（如 Trae 在
    startfile 下秒退）才用 explorer.exe 兜底。判据用"可见窗口数"而非进程名（UWP 进程名不符）。"""
    v = (value or "").strip().strip('"')
    before = _count_visible_windows()
    try:
        os.startfile(v)
    except Exception:
        pass
    ok = False
    for _ in range(6):  # 最多等 6 秒，每秒查一次
        time.sleep(1)
        if _count_visible_windows() > before:
            ok = True
            break
    if ok:
        return
    # 始终没弹出新窗口 → explorer.exe 兜底（Trae 等需要）
    try:
        import subprocess
        subprocess.Popen(["explorer.exe", v])
    except Exception:
        pass


def run_action(pos):
    """执行第二屏按钮：app=启动程序 / key=模拟快捷键。按 pos 查表，天然白名单。"""
    r = get_button_full(pos)
    if not r or r["kind"] == "none":
        return {"ok": False, "msg": "未配置"}
    now = time.time()
    if now - _action_last.get(pos, 0) < 0.6:
        return {"ok": True, "msg": "已执行 " + r["label"]}  # 0.6 秒内重复触发，忽略（防连点，不影响快速切换）
    _action_last[pos] = now
    try:
        if r["kind"] == "app":
            exe = _proc_exe_name(r["value"])
            # 可执行程序：没开→启动；已在桌面→最小化；最小化→唤前台。URL/文档直接打开。
            if exe.lower().endswith(".exe") and _toggle_app_window(exe):
                return {"ok": True, "msg": "已切换 " + r["label"]}
            # 启动程序（工作目录设为程序目录，模拟双击，避免 Trae 等 Electron 秒退）
            _launch_app(r["value"])
            return {"ok": True, "msg": "已启动 " + r["label"]}
        if r["kind"] == "key":
            _send_keyseq(r["value"])
            return {"ok": True, "msg": "已发送 " + r["label"]}
        return {"ok": False, "msg": "未知类型"}
    except Exception as e:
        return {"ok": False, "msg": str(e)}


def get_state():
    with db() as c:
        lists = [dict(r) for r in c.execute(
            "SELECT id,title,position FROM lists ORDER BY position,id")]
        cards = [dict(r) for r in c.execute(
            "SELECT id,list_id,title,description,position FROM cards ORDER BY position,id")]
    return {"lists": lists, "cards": cards}


def apply_op(op, data):
    with db_lock, db() as c:
        if op == "addList":
            n = c.execute("SELECT COALESCE(MAX(position),-1)+1 FROM lists").fetchone()[0]
            c.execute("INSERT INTO lists(title,position) VALUES(?,?)", (data.get("title", "未命名"), n))
        elif op == "renameList":
            c.execute("UPDATE lists SET title=? WHERE id=?", (data.get("title", ""), data["id"]))
        elif op == "deleteList":
            c.execute("DELETE FROM cards WHERE list_id=?", (data["id"],))
            c.execute("DELETE FROM lists WHERE id=?", (data["id"],))
        elif op == "addCard":
            n = c.execute("SELECT COALESCE(MAX(position),-1)+1 FROM cards WHERE list_id=?",
                          (data["listId"],)).fetchone()[0]
            c.execute("INSERT INTO cards(list_id,title,description,position) VALUES(?,?,?,?)",
                      (data["listId"], data.get("title", "新卡片"), data.get("description", ""), n))
        elif op == "updateCard":
            c.execute("UPDATE cards SET title=?, description=? WHERE id=?",
                      (data.get("title", ""), data.get("description", ""), data["id"]))
        elif op == "moveCard":
            # 先把目标位置之后的卡片依次后移，再插入
            lid = data["listId"]
            idx = int(data.get("index", 0))
            cid = data["id"]
            rows = c.execute("SELECT id FROM cards WHERE list_id=? ORDER BY position,id", (lid,)).fetchall()
            ids = [r[0] for r in rows if r[0] != cid]
            ids.insert(max(0, min(idx, len(ids))), cid)
            for i, rid in enumerate(ids):
                c.execute("UPDATE cards SET list_id=?, position=? WHERE id=?", (lid, i, rid))
        elif op == "deleteCard":
            c.execute("DELETE FROM cards WHERE id=?", (data["id"],))
        else:
            raise ValueError("unknown op: %s" % op)
    return get_state()


# ---------- 触控板：PC 端鼠标控制（ctypes，无第三方依赖） ----------

_user32 = None
try:
    if os.name == "nt":
        _user32 = ctypes.windll.user32
except Exception:
    _user32 = None

_MOUSEEVENTF_MOVE = 0x0001
_MOUSEEVENTF_LEFTDOWN = 0x0002
_MOUSEEVENTF_LEFTUP = 0x0004
_MOUSEEVENTF_RIGHTDOWN = 0x0008
_MOUSEEVENTF_RIGHTUP = 0x0010
_MOUSEEVENTF_MIDDLEDOWN = 0x0020
_MOUSEEVENTF_MIDDLEUP = 0x0040
_MOUSEEVENTF_WHEEL = 0x0800
_INPUT_MOUSE = 0
_BTN = {
    "left": (_MOUSEEVENTF_LEFTDOWN, _MOUSEEVENTF_LEFTUP),
    "right": (_MOUSEEVENTF_RIGHTDOWN, _MOUSEEVENTF_RIGHTUP),
    "middle": (_MOUSEEVENTF_MIDDLEDOWN, _MOUSEEVENTF_MIDDLEUP),
}

# 键盘（缩放用 Ctrl + 滚轮）
_VK_CONTROL = 0x11
_KEYEVENTF_KEYUP = 0x0002
_KEYBOARDINPUT = 1

# 字符键 -> (虚拟键码, 扫描码)，供 hotkey 用
_VK_MAP = {
    "c": (0x43, 0x2E), "x": (0x58, 0x2D), "v": (0x56, 0x2F),
    "a": (0x41, 0x1E), "z": (0x5A, 0x2C), "y": (0x59, 0x2B),
    "s": (0x53, 0x1F), "w": (0x57, 0x11), "n": (0x4E, 0x31),
    "f": (0x46, 0x21), "p": (0x50, 0x19), "t": (0x54, 0x14),
    # 常用特殊键（第二屏快捷键用）
    "enter": (0x0D, 0x1C), "return": (0x0D, 0x1C), "esc": (0x1B, 0x01),
    "escape": (0x1B, 0x01), "tab": (0x09, 0x0F), "space": (0x20, 0x39),
    "backspace": (0x08, 0x0E), "delete": (0x2E, 0xE0_53 & 0xFFFF),
    "home": (0x24, 0xE0_47 & 0xFFFF), "end": (0x2D, 0xE0_4F & 0xFFFF),
    "pageup": (0x21, 0xE0_49 & 0xFFFF), "pagedown": (0x22, 0xE0_51 & 0xFFFF),
    "up": (0x26, 0xE0_48 & 0xFFFF), "down": (0x28, 0xE0_50 & 0xFFFF),
    "left": (0x25, 0xE0_4B & 0xFFFF), "right": (0x27, 0xE0_4D & 0xFFFF),
}
for _i in range(1, 13):  # F1-F12
    _VK_MAP["f%d" % _i] = (0x6F + _i, 0x3B + _i)
for _d in "0123456789":  # 数字键 0-9
    _VK_MAP[_d] = (0x30 + int(_d), 0x0B + int(_d))
for _i, _ch in enumerate("abcdefghijklmnopqrstuvwxyz"):  # 全部字母 A-Z
    _VK_MAP[_ch] = (0x41 + _i, 0x1E + _i)
_MODVK = {"ctrl": (0x11, 0x1D), "shift": (0x10, 0x2A), "alt": (0x12, 0x38),
          "win": (0x5B, 0xE0_5B & 0xFFFF)}

# 多媒体/特殊键：token -> (虚拟键码, 扫描码低字节)。扫描码高字节 E0 由 _tap_key_media 补
_MEDIA_VK = {
    "volumeup":   (0xAF, 0x30), "volup":    (0xAF, 0x30),
    "volumedown": (0xAE, 0x2E), "voldown":  (0xAE, 0x2E),
    "mute":       (0xAD, 0x20), "volumemute": (0xAD, 0x20),
    "playpause":  (0xB3, 0x22), "play":     (0xB3, 0x22),
    "pause":      (0xB3, 0x22),
    "nexttrack":  (0xB0, 0x19), "next":     (0xB0, 0x19),
    "prevtrack":  (0xB1, 0x10), "prev":     (0xB1, 0x10),
    "stop":       (0xB2, 0x24),
    "brightnessup":   (0x6F, 0x75), "brightup": (0x6F, 0x75),
    "brightnessdown": (0x70, 0x76), "brightdown": (0x70, 0x76),
}


def _key_ctrl(down):
    """按下/抬起左 Ctrl（keybd_event）。"""
    if _user32 is None:
        return
    _user32.keybd_event(_VK_CONTROL, 0x1D, 0 if down else _KEYEVENTF_KEYUP, None)


def _tap_key(vk, scan):
    """单击一个键（按下并抬起）。"""
    if _user32 is None:
        return
    _user32.keybd_event(vk, scan, 0, None)
    _user32.keybd_event(vk, scan, _KEYEVENTF_KEYUP, None)


def _tap_key_media(vk, scan):
    """单击多媒体/扩展键（keybd_event 带 KEYEVENTF_EXTENDEDKEY 标志）。"""
    if _user32 is None:
        return
    ext = 0x0001  # KEYEVENTF_EXTENDEDKEY
    _user32.keybd_event(vk, scan, ext, None)
    _user32.keybd_event(vk, scan, ext | _KEYEVENTF_KEYUP, None)


def _send_hotkey(mod, key):
    """发送组合键：按住修饰键(mod) + 单击字符键(key) + 松开修饰键。"""
    if _user32 is None:
        return
    mvk = _MODVK.get(mod)
    kvk = _VK_MAP.get(key)
    if not kvk:
        return
    if mvk:
        _user32.keybd_event(mvk[0], mvk[1], 0, None)
    _tap_key(kvk[0], kvk[1])
    if mvk:
        _user32.keybd_event(mvk[0], mvk[1], _KEYEVENTF_KEYUP, None)


def _send_keyseq(seq):
    """发送按键序列，如 "win+d"、"ctrl+shift+c"、"f5"、"enter"。
    分隔符支持 + , 空格；最后一个 token 为主键，其余为修饰键。"""
    if _user32 is None or not seq:
        return
    norm = seq.lower().replace(" ", "+")
    toks = [t.strip() for t in norm.split("+") if t.strip()]
    if not toks:
        return
    mods, main, main_media = [], None, False
    for t in toks:
        if t.startswith("vk:"):
            # 录制的自定义键：vk:XX = 任意虚拟键码直发
            try:
                main = (int(t[3:], 16), 0)
                main_media = False
            except Exception:
                pass
        elif t in _MODVK:
            mods.append(_MODVK[t])
        elif t in _VK_MAP:
            main = _VK_MAP[t]
            main_media = False
        elif t in _MEDIA_VK:
            main = _MEDIA_VK[t]
            main_media = True
        else:
            # 单个字符键
            if len(t) == 1 and t.isalnum():
                main = _VK_MAP.get(t.lower())
                main_media = False
    if not main:
        return
    for vk, sc in mods:
        _user32.keybd_event(vk, sc, 0, None)
    if main_media:
        _tap_key_media(main[0], main[1])
    else:
        _tap_key(main[0], main[1])
    for vk, sc in reversed(mods):
        _user32.keybd_event(vk, sc, _KEYEVENTF_KEYUP, None)


def _mouse_move(dx, dy):
    """相对移动光标（MOUSEEVENTF_MOVE 用相对模式，无需坐标归一化）。"""
    if _user32 is None:
        return
    _user32.mouse_event(_MOUSEEVENTF_MOVE, int(dx), int(dy), 0, None)


def _mouse_button(button, action):
    """按下/抬起/单击。button: left/right/middle；action: down/up/click。"""
    if _user32 is None:
        return
    down, up = _BTN.get(button, _BTN["left"])
    if action in ("down", "click"):
        _user32.mouse_event(down, 0, 0, 0, None)
    if action in ("up", "click"):
        _user32.mouse_event(up, 0, 0, 0, None)


def _mouse_scroll(dy, dx=0):
    """滚轮：正 dy 向上滚（WHEEL_DELTA=120 的整数倍）。"""
    if _user32 is None:
        return
    d = int(round((dy or 0) * 120))
    if d:
        _user32.mouse_event(_MOUSEEVENTF_WHEEL, 0, 0, d, None)
    # 横向滚动：老系统无 MOUSEEVENTF_HWHEEL 常量（0x1000），需要时再补
    # if dx:
    #     _user32.mouse_event(0x1000, 0, 0, int(round(dx * 120)), None)


_SPI_SETMOUSE = 0x0004
_SPI_GETMOUSE = 0x0003
_SPIF_UPDATEINIFILE = 0x01
_SPIF_SENDCHANGE = 0x02


def _disable_pointer_acceleration():
    """关闭 Windows「提高指针精确度」（鼠标加速）。

    加速开启时相对移动会被放大且随速度变化，触控板 dx/dy 无法线性映射。
    1) SPI_SETMOUSE 关掉三个加速阈值（Threshold1/2/3 = 0）
    2) SPI_SETMOUSESPEED 设为 10（默认速度，1-20 线性区间中值）
    只在进程启动时调用一次。
    """
    if _user32 is None:
        return
    try:
        mouse_params = (ctypes.c_int * 3)(0, 0, 0)
        _user32.SystemParametersInfoW(_SPI_SETMOUSE, 0, mouse_params,
                                      _SPIF_UPDATEINIFILE | _SPIF_SENDCHANGE)
        _user32.SystemParametersInfoW(0x0071, 0, ctypes.c_int(10),
                                      _SPIF_UPDATEINIFILE | _SPIF_SENDCHANGE)  # SPI_SETMOUSESPEED
    except Exception:
        pass


def apply_mouse_action(action, data):
    """根据 action 分发到对应鼠标操作，返回响应 dict。"""
    if action == "move":
        dx = float(data.get("dx") or 0)
        dy = float(data.get("dy") or 0)
        _mouse_move(dx, dy)
        return {"ok": True}
    if action == "button":
        button = str(data.get("button") or "left")
        act = str(data.get("act") or "click")
        _mouse_button(button, act)
        return {"ok": True}
    if action == "scroll":
        dy = float(data.get("dy") or 0)
        dx = float(data.get("dx") or 0)
        _mouse_scroll(dy, dx)
        return {"ok": True}
    if action == "zoom":
        # 双指捏合缩放：等价于按住 Ctrl + 滚轮（Windows 通用缩放）
        # data: {delta: 滚轮格数(正=放大), start: 本次手势第一格(先按 Ctrl), end: 末格(松开 Ctrl)}
        delta = float(data.get("delta") or 0)
        try:  # 临时调试：记录 zoom 请求
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "zoom_debug.log"), "a", encoding="utf-8") as _zf:
                _zf.write("zoom delta=%s start=%s end=%s\n"
                          % (delta, data.get("start"), data.get("end")))
        except Exception:
            pass
        if data.get("start"):
            _key_ctrl(True)
        if delta:
            _mouse_scroll(delta, 0)
        if data.get("end"):
            _key_ctrl(False)
        return {"ok": True}
    if action == "hotkey":
        # 组合键：data {key: "c"/"x"/"v"..., mod: "ctrl"/"shift"/"alt"(可选)}
        _mod = str(data.get("mod") or "ctrl")
        _key = str(data.get("key") or "").lower()
        try:  # 临时调试：记录 hotkey 请求
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "zoom_debug.log"), "a", encoding="utf-8") as _zf:
                _zf.write("hotkey mod=%s key=%s\n" % (_mod, _key))
        except Exception:
            pass
        _send_hotkey(_mod, _key)
        return {"ok": True}
    raise ValueError("unknown mouse action: %s" % action)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass  # 静默

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False)
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._cors()
        self.end_headers()
        self.wfile.write(body)
        # 访问日志（仅 MOUSE_DEBUG=1 时开启，平时静默避免刷盘）
        if _MOUSE_DEBUG:
            try:
                sys.stderr.write("ACC %s %s %s %s\n" % (self.client_address[0], code, self.command, self.path))
                sys.stderr.flush()
            except Exception:
                pass

    def do_OPTIONS(self):
        self._send(204, b"")

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/state":
            self._send(200, get_state())
            return
        if path == "/api/dashboard":
            self._send(200, get_dashboard())
            return
        if path in ("/", "/index.html"):
            return self._file("static/index.html", "text/html; charset=utf-8")
        if path in ("/dashboard", "/dashboard.html"):
            return self._file("static/dashboard.html", "text/html; charset=utf-8")
        if path == "/settings":
            return self._file("static/settings.html", "text/html; charset=utf-8")
        if path == "/pair":
            return self._file("static/pair.html", "text/html; charset=utf-8")
        if path == "/qr.png":
            return self._qr_png()
        if path == "/api/config":
            self._send(200, get_config())
            return
        if path == "/api/buttons":
            self._send(200, get_buttons())
            return
        if path.startswith("/api/icon/"):
            try:
                pos = int(path.rsplit("/", 1)[1])
            except Exception:
                self._send(404, {"error": "bad pos"})
                return
            blob = _button_icon(pos)
            if blob:
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(blob)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(blob)
            else:
                self._send(404, {"error": "no icon"})
            return
        if path == "/api/status":
            devs = _active_devices()
            self._send(200, {
                "lan_ip": _lan_ip(),
                "port": PORT,
                "url": "http://%s:%d" % (_lan_ip(), PORT),
                "devices": len(devs),
                "device_ips": devs,
                "running": True,
            })
            return
        if path.startswith("/static/"):
            name = os.path.basename(path)
            ctype = "application/javascript; charset=utf-8" if name.endswith(".js") else \
                    "text/css; charset=utf-8" if name.endswith(".css") else "text/plain; charset=utf-8"
            return self._file(os.path.join("static", name), ctype)
        # 调试：手机端用 GET 把状态写到服务器日志（绕开触摸/XHR 链路验证 JS 是否在跑）
        if path.startswith("/api/mouse/log"):
            try:
                sys.stderr.write("TPLOG %s %s\n" % (self.client_address[0], self.path[len("/api/mouse/log?"):]))
                sys.stderr.flush()
            except Exception:
                pass
            self._send(200, {"ok": True})
            return
        self._send(404, {"error": "not found"})

    def _qr_png(self):
        """生成配对二维码 PNG（内容=当前访问地址）。"""
        if qrcode is None:
            self._send(500, {"error": "qrcode not available"})
            return
        import io
        url = "http://%s:%d" % (_lan_ip(), PORT)
        qr = qrcode.QRCode(box_size=8, border=2)
        qr.add_data(url)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(buf.getvalue())))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(buf.getvalue())

    def _file(self, rel, ctype):
        p = os.path.join(_BUNDLED, rel)
        if not os.path.isfile(p):
            self._send(404, {"error": "missing"})
            return
        with open(p, "rb") as f:
            body = f.read()
        # HTML/JS/CSS 强制禁止缓存：旧 WebView 可能忽略 no-store，叠加 no-cache/Pragma
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        n = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(n) if n else b"{}"
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            self._send(400, {"error": "bad json"})
            return
        # 触控板：手机高频上报，静默 + 尽快返回（不写日志/不查 DB）
        if path == "/api/mouse":
            _note_device(self.client_address[0])
            if _MOUSE_DEBUG:
                try:
                    sys.stderr.write("MOUSE %s %s\n" % (data.get("action"), {k: v for k, v in data.items() if k != "action"}))
                    sys.stderr.flush()
                except Exception:
                    pass
            try:
                self._send(200, apply_mouse_action(data.get("action"), data))
            except Exception as e:
                self._send(400, {"error": str(e)})
            return
        if path == "/api/action":
            _note_device(self.client_address[0])
            try:
                pos = int(data.get("pos", 0))
            except Exception:
                pos = 0
            self._send(200, run_action(pos))
            return
        if path == "/api/buttons":
            try:
                pos = int(data.get("pos", 0))
                label = str(data.get("label", "")).strip()
                kind = str(data.get("kind", "none")).strip()
                value = str(data.get("value", "")).strip()
                if kind not in ("none", "app", "key"):
                    kind = "none"
                if kind == "none":
                    value = ""
                if not (1 <= pos <= 15):
                    raise ValueError("pos")
            except Exception as e:
                self._send(400, {"error": str(e)})
                return
            save_button(pos, label, kind, value)
            self._send(200, {"ok": True, "pos": pos, "label": label, "kind": kind})
            return
        if path == "/api/config":
            cfg = get_config()
            try:
                new_port = int(data.get("port", cfg.get("port", 8080)))
                if not (1 <= new_port <= 65535):
                    raise ValueError()
            except Exception:
                self._send(400, {"error": "端口需为 1-65535 的数字"})
                return
            autostart = bool(data.get("autostart", cfg.get("autostart", False)))
            cfg["port"] = new_port
            cfg["autostart"] = autostart
            save_config(cfg)
            set_autostart(autostart)
            # 端口变化由 _port_watcher 自动切换；前端保存后跳转到新端口
            self._send(200, {"ok": True, "port": new_port, "autostart": autostart})
            return
        if path != "/api/op":
            self._send(404, {"error": "not found"})
            return
        try:
            state = apply_op(data.get("op"), data)
            self._send(200, state)
        except Exception as e:
            self._send(500, {"error": str(e)})


_SRV = None  # 当前 HTTP server 实例（供端口热切换）


def start_http(port):
    """按指定端口绑定并返回 HTTP server（不做重初始化）。"""
    return ThreadingHTTPServer(("0.0.0.0", int(port)), Handler)


def _port_watcher():
    """每秒检查 config.json 端口，变化则自动切换监听端口（网页改端口用）。"""
    global PORT, _SRV
    while True:
        try:
            p = int(get_config().get("port", PORT))
            if p != PORT:
                old = PORT
                PORT = p
                try:
                    _SRV.shutdown()
                    _SRV.server_close()
                except Exception:
                    pass
                _SRV = start_http(PORT)
                threading.Thread(target=_SRV.serve_forever, daemon=True).start()
                print("Kanban server switched to port %d (was %d)" % (PORT, old))
        except Exception:
            pass
        time.sleep(1)


def start_server(port=None):
    """初始化并返回 HTTP server 对象（不阻塞）。供 app.py 在后台线程调用。"""
    global PORT, _SRV
    if port is not None:
        PORT = int(port)
    _disable_pointer_acceleration()  # 关鼠标加速，触控板 dx/dy 才能线性映射
    init_db()
    _ensure_gpu_cache()  # 主线程预热 WMI 显卡缓存（COM 在 worker 线程不可靠）
    get_vram()           # 预热显存检测，确定可用的后端
    threading.Thread(target=_qwen_refresh_loop, daemon=True).start()
    _SRV = start_http(PORT)
    threading.Thread(target=_port_watcher, daemon=True).start()
    print("Kanban server running: http://0.0.0.0:%d  (db: %s)" % (PORT, DB))
    return _SRV


def main():
    srv = start_server()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
