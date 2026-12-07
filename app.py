#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Kanban 上位机（PC 端）主程序
- 托盘常驻，服务后台运行
- 所有 UI 交互都在网页上：托盘菜单「显示二维码」/「设置」跳转到浏览器页面
    配对二维码：http://127.0.0.1:<port>/pair
    软件设置：  http://127.0.0.1:<port>/settings
- 端口可配置、开机自启可选（默认关），均在网页设置页操作
- 首次运行自动打开配对二维码页
依赖：pystray、Pillow（二维码由服务端 qrcode 生成）。配置 config.json 与 exe 同目录。
"""
import os
import sys
import threading
import webbrowser

# 保证能 import 到 kanban/server.py（打包后 server 作为模块引入）
def _kanban_dir():
    if getattr(sys, "frozen", False):
        # PyInstaller：server.py 与 static/ 都在解包目录 _MEIPASS/kanban
        return os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(sys.executable)), "kanban")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "kanban")

_KDIR = _kanban_dir()
if _KDIR not in sys.path:
    sys.path.insert(0, _KDIR)

from PIL import Image, ImageDraw
import pystray

import server as srvmod

APP_NAME = "KanbanBoard"


def base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


CONFIG_PATH = os.path.join(base_dir(), "config.json")


def first_run():
    return not os.path.isfile(CONFIG_PATH)


def current_port():
    return int(getattr(srvmod, "PORT", 8080))


def open_page(page):
    """在默认浏览器打开指定页面（pair / settings）。"""
    url = "http://127.0.0.1:%d/%s" % (current_port(), page)
    try:
        webbrowser.open(url)
    except Exception as e:
        print("open browser failed:", e)


class App:
    def __init__(self):
        self.srv = None
        self.tray = None
        self.closing = False

    # ---- 服务 ----
    def start_server(self):
        def run():
            try:
                self.srv = srvmod.start_server(srvmod.get_config().get("port", 8080))
                self.srv.serve_forever()
            except Exception as e:
                print("server error:", e)
        threading.Thread(target=run, daemon=True).start()

    # ---- 托盘 ----
    def _tray_icon(self):
        img = Image.new("RGB", (64, 64), (17, 24, 39))
        d = ImageDraw.Draw(img)
        d.rectangle([12, 14, 52, 50], outline=(34, 211, 238), width=3)
        d.line([12, 26, 52, 26], fill=(34, 211, 238), width=3)
        return img

    def build_tray(self):
        menu = pystray.Menu(
            pystray.MenuItem("显示二维码", lambda i, it: open_page("pair")),
            pystray.MenuItem("设置", lambda i, it: open_page("settings")),
            pystray.MenuItem("退出", self._tray_quit),
        )
        self.tray = pystray.Icon(APP_NAME, self._tray_icon(), "看板上位机", menu)

    def _tray_quit(self, icon, item):
        if self.closing:
            return
        self.closing = True
        # 延迟执行，避免在托盘回调线程里直接 stop 造成死锁
        threading.Timer(0.2, self._shutdown).start()

    def _shutdown(self):
        try:
            if self.tray:
                self.tray.stop()
        except Exception:
            pass
        try:
            if self.srv:
                self.srv.shutdown()
                self.srv.server_close()
        except Exception:
            pass
        os._exit(0)

    # ---- 主流程 ----
    def run(self):
        self.start_server()
        self.build_tray()
        threading.Thread(target=self.tray.run, daemon=True).start()

        # 等服务端口就绪再打开页面
        self._wait_port()
        if first_run():
            try:
                srvmod.save_config(srvmod.get_config())
            except Exception:
                pass
            open_page("pair")     # 首次运行：自动打开配对二维码页
        else:
            # 托盘常驻即可，不自动弹页（避免每次开机打扰）
            pass

        # 托盘在后台线程运行，主线程阻塞等待退出
        while not self.closing:
            threading.Event().wait(0.5)

    def _wait_port(self, timeout=10.0):
        import socket
        import time
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(0.3)
                s.connect(("127.0.0.1", current_port()))
                s.close()
                return True
            except Exception:
                time.sleep(0.2)
        return False


def main():
    app = App()
    try:
        app.run()
    except Exception as e:
        # 托盘不可用等异常：退化为无界面服务
        print("tray failed (%s), fallback to headless server" % e)
        s = srvmod.start_server()
        s.serve_forever()


if __name__ == "__main__":
    main()
