# 📺 Kanban 看板 · 旧手机改造桌面信息终端

> 把一台**旧安卓手机**（实测三星 SM-G5108Q · Android 4.4.4）变成 **常亮桌面信息面板 + PC 快捷控制台**。
> PC 负责所有数据与计算，手机只当「显示器 + 触控板」——页面刷新即最新。

![主页](docs/images/dashboard-home.png)

---

## ✨ 功能特性

### 📱 手机面板（三屏滑动）

| 屏幕 | 内容 |
|---|---|
| **第一屏 · 主页** | 本地时间 / 日期 / 星期 / 第几天 / 距元旦 · CPU·内存·显存环形仪表 · 当月日历（今天高亮）· 剪贴板最近 3 条 · 千问额度 |
| **第二屏 · 快捷控制** | 5×3 共 **15 个格子**，可配置为「**启动应用**」或「**快捷键**」，点一下即在 PC 上执行 |
| **第三屏 · 触控板** | 单指移动 · 双指滚动 · 捏合缩放 · 左/中/右键 · Ctrl+C / X / V |

**第二屏亮点**
- 🚀 **应用开关**：已打开 → 最小化；已最小化 → 唤回前台（Electron / 多窗口应用也能正确识别主窗口）
- ⌨️ **快捷键**：内置常用组合、多媒体、功能键、导航编辑，另支持**自定义录制**
- 🧮 **计算器**：下拉里一键填入，即点即开
- 📝 名称过长**自动换行**，按下有**震动反馈**（原生 Vibrator 桥，旧 WebView 也能震）

### 💻 PC 后端
- 纯 Python 标准库 HTTP 服务（`ThreadingHTTPServer` + `SQLite`），**托盘常驻**、无窗口
- **配对二维码**：手机扫码 / 输地址即可连上
- **设置页**：端口、开机自启、15 个按钮配置，全部网页操作
- 数据源：系统时间、`psutil` 系统资源、`win32clipboard` 剪贴板历史、千问 CLI 额度

### 📲 手机 APK（WebView 套壳）
- **横屏 · 全屏沉浸 · 常亮 · 暗色**，按 Home 直接进面板（极简桌面）
- **看门狗**前台服务 + **开机自启** + 返回键只退后台，被切走几秒内自动拉回
- **断网兜底**：显示「正在连接面板服务…」，PC 恢复后 **10~18 秒自动回到面板**
- 兼容 **Android 4.4 旧 WebView**（ES5，不用 flex/grid）

---

## 🖼️ 界面预览

**第一屏 · 主页** — 时间 / 系统资源 / 日历 / 剪贴板 / 千问额度

![主页](docs/images/dashboard-home.png)

**第二屏 · 快捷控制** — 15 个可配置按钮，点一下执行应用启动 / 快捷键

![第二屏](docs/images/dashboard-buttons.png)

**第三屏 · 触控板** — 手机变触摸板，远程控制 PC 光标

![触控板](docs/images/dashboard-touchpad.png)

**设置页** — 网页端配置按钮、端口、开机自启

![设置页](docs/images/settings.png)

**PC 看板** — 清单 / 卡片，可增删改查

![看板](docs/images/board.png)

---

## 🏗️ 架构

```
┌─────────────────────────┐         Wi-Fi 局域网 (66.66.66.0/24)        ┌──────────────────┐
│  PC（Windows）          │  ◄──────────────────────────────────────►  │  旧安卓手机       │
│  66.66.66.114:8080      │                                            │  66.66.66.60      │
│                         │   HTTP（轮询 / JSON API）                   │                  │
│  app.py   托盘常驻       │   ────────────────────────►               │  Kanban.apk      │
│  kanban/server.py       │   页面 / 静态资源                           │  （WebView 套壳  │
│  ├ /            看板     │                                            │   + 极简桌面）    │
│  ├ /dashboard   面板     │   ◄────────────────────────               │  横屏·全屏·常亮   │
│  ├ /settings    设置     │   点击 / 触控 / 按键上报                  │  开机自启·看门狗  │
│  ├ /pair       配对二维码 │                                            │                  │
│  └ SQLite 存储           │                                            │                  │
└─────────────────────────┘                                            └──────────────────┘
```

- **数据与计算全在 PC**：手机只是「显示器 + 触控」，刷新页面即最新。
- **PC 开机登录后**后端自动启动；**手机开机后**自动进入面板。

---

## 🚀 快速开始

### 1. PC 端（Windows）

```powershell
# 安装依赖
pip install pystray Pillow qrcode psutil pywin32 cnlunar

# 运行（源码方式）
python app.py
```

首次运行会**自动弹出配对二维码页**；之后托盘常驻，菜单可打开「二维码 / 设置 / 退出」。

打包成单文件 exe：

```powershell
pyinstaller --onefile --noconsole --collect-all sqlite3 --collect-all qrcode `
  --collect-all cnlunar --collect-all pywin32 --hidden-import pystray._win32 `
  --hidden-import win32clipboard --add-data "kanban/static;kanban/static" `
  --add-data "kanban/server.py;kanban" --add-data "kanban/iconex.py;kanban" app.py
```

### 2. 手机端

1. 手机与 PC 连**同一 Wi-Fi**（本项目用 PC 开热点 `Hardware`）。
2. 安装 `Kanban.apk`，打开后按提示进入面板。
3. 若显示「正在连接面板服务…」，确认 PC 已开机登录、后端已启动即可自动恢复。

### 3. 配对

手机浏览器 / 相机扫 PC 上 `http://<PC-IP>:8080/pair` 的二维码，或直接访问 `http://<PC-IP>:8080/dashboard`。

---

## ⚙️ 配置说明

在 **设置页**（`http://<PC-IP>:8080/settings`）操作，改动即时生效：

- **按钮**：每格可选「应用 / 快捷键 / 空」
  - 应用：填程序路径（如 `D:\Program Files\Trae CN\Trae CN.exe`）
  - 快捷键：从下拉选择组合键，或点 `⌨` 自定义录制
- **端口**：默认 `8080`，修改后自动热切换
- **开机自启**：写入启动文件夹快捷方式（`pythonw.exe` 静默启动）

> 按钮配置存于 SQLite `kanban.db`，**路径不下发手机**，只下发位号 / 名称 / 类型。

---

## 📦 构建 APK

```powershell
# 依赖：JDK 17+、Android SDK（platforms;android-19、build-tools;34.0.0）
python android/build_apk.py
# 产物：android/Kanban.apk
```

路径可用环境变量覆盖：`KANBAN_JDK`、`ANDROID_HOME`。
首次构建若无 `android/keystore.jks` 会自动生成签名。

安装到手机：

```powershell
adb install -r android/Kanban.apk
```

---

## 📁 目录结构

```
kanban/
├── app.py                    # PC 端主程序（托盘常驻）
├── kanban/
│   ├── server.py             # 后端：HTTP 服务 + JSON API + SQLite
│   ├── iconex.py             # 程序图标提取
│   ├── config.json.example   # 配置示例（端口 / 开机自启）
│   └── static/               # 网页（兼容旧 WebView，ES5）
│       ├── index.html / app.js / style.css        # PC 看板
│       ├── dashboard.html / dashboard.js / panel.css   # 手机面板（三屏）
│       └── settings.html / settings.js / settings.css   # 设置页
├── android/                  # 手机 APK 工程
│   ├── build_apk.py          # 手动构建（aapt2→javac→d8→zipalign→apksigner）
│   ├── AndroidManifest.xml
│   ├── src/com/example/kanban/
│   │   ├── MainActivity.java     # WebView + 沉浸式 + 常亮 + 震动桥
│   │   ├── WatchdogService.java  # 看门狗前台服务
│   │   └── BootReceiver.java     # 开机自启
│   ├── res/                  # 资源
│   └── assets/               # 断网兜底页
└── docs/images/              # 本文档截图
```

---

## ⚠️ 安全说明

- 后端监听局域网 `0.0.0.0`，**请勿暴露到公网**。
- 执行类接口（`/api/action`）按 **位号查表**，天然白名单：未配置的格子（`kind=none`）直接拒绝，**不提供「执行任意命令」接口**。
- 程序路径只存后端、不下发手机，避免泄露本机路径。
- 模拟全局快捷键 / 鼠标控制需在前台桌面会话中运行。

---

## 🙋 常见问题

**Q：手机一直显示「正在连接面板服务…」？**
A：确认 PC 已开机并登录、后端已启动、手机与 PC 在同一网段。PC 恢复后一般 10~18 秒内自动回到面板。

**Q：第二屏按钮点了没反应？**
A：检查设置页该格是否已配置（类型非「空」）；应用路径是否正确。

**Q：旧手机能跑吗？**
A：面板按 **Android 4.4 / Chromium 30** 兼容编写（ES5、绝对定位、无 flex/grid），老设备也能正常显示。

**Q：能连多台手机吗？**
A：可以，同一后端地址即可；面板为只读展示，点击 / 触控由最近操作的设备上报。

---

## 📄 许可

个人项目，仅供学习交流。请遵守所在网络与设备的使用规范。
