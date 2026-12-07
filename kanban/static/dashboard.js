/* 暗色面板前端（ES5，兼容旧 WebView） */
function $(id) { return document.getElementById(id); }
function esc(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}
function gb(n) { return (n / 1073741824).toFixed(1) + " GB"; }
function pctOf(w) {
  if (!w || w.total == null) return 0;
  var rem = (w.remaining != null ? w.remaining : w.total);
  return Math.round((w.total - rem) * 100 / w.total);
}
function shortName(m) {
  if (!m) return "";
  var s = String(m).replace(/^qwen[-.]?/, "");
  return s.length > 12 ? s.substring(0, 12) : s;
}

var CIRC = 207.35; // 2πr, r=33
var WEEK = ["星期日", "星期一", "星期二", "星期三", "星期四", "星期五", "星期六"];
var XZ = ["白羊座", "金牛座", "双子座", "巨蟹座", "狮子座", "处女座", "天秤座",
          "天蝎座", "射手座", "摩羯座", "水瓶座", "双鱼座"];
var XZD = [20, 19, 21, 20, 21, 22, 23, 23, 23, 24, 23, 22]; // 每月星座分界日

/* 面板固定 960x540（横版设计稿）。屏幕始终横屏正放：
   - 不旋转；按 contain 等比缩放，整块面板完整可见、不裁切
   - 多余空间用黑边补上（面板居中）
   可选 URL 参数：?debug=1 左上角显示 版本/视口尺寸/缩放比 */
var DEBUG_MODE = false, fitScale = 1;
(function () {
  var q = window.location.search || "";
  if (/[?&]debug=1/.test(q)) DEBUG_MODE = true;
})();

function fitDebug(txt) {
  if (!DEBUG_MODE) return;
  var d = $("fitDebug");
  if (!d) {
    d = document.createElement("div");
    d.id = "fitDebug";
    d.style.cssText = "position:fixed;left:0;top:0;z-index:99999;background:rgba(0,0,0,.8);" +
      "color:#67e8f9;font:12px monospace;padding:4px 6px;white-space:pre;pointer-events:none;";
    document.body.appendChild(d);
  }
  d.innerHTML = txt;
}

function fit() {
  var el = $("stage"), pn = document.getElementsByClassName("panel")[0];
  if (!el || !pn) return;
  var vw = window.innerWidth, vh = window.innerHeight;
  el.style.width = vw + "px";
  el.style.height = vh + "px";
  // contain：完整显示 960x540 面板（不旋转、不裁切），居中留黑边
  var s = Math.min(vw / 960, vh / 540);
  fitScale = s;
  pn.style.left = Math.round((vw - 960 * s) / 2) + "px";
  pn.style.top = Math.round((vh - 540 * s) / 2) + "px";
  pn.style.marginLeft = "0px";
  pn.style.marginTop = "0px";
  pn.style.webkitTransformOrigin = "0 0";
  pn.style.transformOrigin = "0 0";
  pn.style.webkitTransform = "scale(" + s + ")";
  pn.style.transform = "scale(" + s + ")";
  fitDebug("v12  " + vw + "x" + vh + "  dpr=" + (window.devicePixelRatio || 1) + "  s=" + s.toFixed(3));
}

/* 中国节日表（公历固定 + 农历节日近似公历日期，含调休放假首日） */
var HOLIDAYS = [
  [1, 1, "元旦"], [2, 17, "春节"], [3, 8, "妇女节"], [4, 5, "清明"],
  [5, 1, "劳动节"], [5, 31, "端午"], [6, 1, "儿童节"], [7, 1, "建党节"],
  [8, 1, "建军节"], [9, 25, "中秋"], [10, 1, "国庆节"], [12, 25, "圣诞节"]
];

/* ISO 周数 */
function isoWeek(d) {
  var t = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  var day = (t.getDay() + 6) % 7; // 周一=0
  t.setDate(t.getDate() - day + 3); // 本周周四
  var firstThu = new Date(t.getFullYear(), 0, 4);
  var fd = (firstThu.getDay() + 6) % 7;
  firstThu.setDate(firstThu.getDate() - fd + 3);
  return 1 + Math.round((t - firstThu) / (7 * 86400000));
}

/* 距下一个节日 */
function nextHoliday(n) {
  var y = n.getFullYear();
  var best = null;
  for (var k = 0; k < 2; k++) { // 今年 + 明年
    for (var i = 0; i < HOLIDAYS.length; i++) {
      var hd = new Date(y + k, HOLIDAYS[i][0] - 1, HOLIDAYS[i][1]);
      if (hd <= n) continue;
      if (!best || hd < best[0]) best = [hd, HOLIDAYS[i][2]];
    }
  }
  if (!best) return "—";
  var days = Math.ceil((best[0] - new Date(n.getFullYear(), n.getMonth(), n.getDate())) / 86400000);
  if (days === 0) return "今天 " + best[1];
  return "距" + best[1] + " " + days + " 天";
}

/* 时钟 + 日期行 */
function tickClock() {
  var n = new Date();
  function p2(x) { return (x < 10 ? "0" : "") + x; }
  $("clock").innerHTML = p2(n.getHours()) + ":" + p2(n.getMinutes()) + ":" + p2(n.getSeconds());
  var tpClock = $("tpClock");
  if (tpClock) tpClock.innerHTML = $("clock").innerHTML;   // 触控板顶栏时间同步
  $("dateLine").innerHTML = n.getFullYear() + "年" + (n.getMonth() + 1) + "月" +
    n.getDate() + "日&nbsp;&nbsp;&nbsp;" + WEEK[n.getDay()];
  // 第几周 / 距下个节日
  $("weekNum").innerHTML = "第 " + isoWeek(n) + " 周";
  $("nextHoliday").innerHTML = nextHoliday(n);
}

/* 圆环仪表：直接算 SVG 弧线（旧 WebView 对 dasharray/transform 支持差） */
function setGauge(id, pct) {
  var p = document.getElementById(id);
  if (!p) return;
  pct = Math.max(0, Math.min(100, pct));
  if (pct < 0.5) { p.setAttribute("d", "M 40 7"); return; }
  var r = 36, cx = 40, cy = 40;
  var a = (pct / 100) * 2 * Math.PI - Math.PI / 2; // 从顶部顺时针
  var x = cx + r * Math.cos(a), y = cy + r * Math.sin(a);
  var large = pct > 50 ? 1 : 0;
  var d = "M " + cx + " " + (cy - r) + " A " + r + " " + r + " 0 " + large + " 1 " +
          x.toFixed(2) + " " + y.toFixed(2);
  p.setAttribute("d", d);
}

function renderGauges(d) {
  if (d.cpu) {
    $("v-cpu").innerHTML = Math.round(d.cpu.percent);
    setGauge("g-cpu", d.cpu.percent);
    $("d-cpu").innerHTML = d.cpu.cores + " 线程 · " + (d.cpu.freq / 1000).toFixed(1) + " GHz";
  }
  if (d.mem) {
    var p = Math.round(d.mem.percent);
    $("v-mem").innerHTML = p;
    setGauge("g-mem", p);
    $("d-mem").innerHTML = (d.mem.used / 1073741824).toFixed(1) + " / " +
      (d.mem.total / 1073741824).toFixed(0) + " GB";
  }
  // 显存：预留位（暂无真实占用数据）
  var v = d.vram || {};
  var method = v.method ? " · " + v.method : "";
  if (v.percent != null) {
    $("v-vram").innerHTML = Math.round(v.percent);
    setGauge("g-vram", v.percent);
    $("d-vram").innerHTML = (v.used / 1073741824).toFixed(1) + " / " +
      (v.total / 1073741824).toFixed(0) + " GB" + method;
  } else {
    $("v-vram").innerHTML = "—";
    setGauge("g-vram", 0);
    var tot = v.total ? gb(v.total) : "未知";
    $("d-vram").innerHTML = "总计 " + tot + method;
  }
}

/* 日历 */
function renderCal(cal) {
  if (!cal) return;
  $("calTitle").innerHTML = cal.year + "年" + cal.month + "月";
  // 顶部 chip 显示今日农历/节气（替代原来的「今日 X 日」）
  $("calLunar").innerHTML = cal.lunarToday ? esc(cal.lunarToday) : "今天 " + cal.today + " 日";
  var html = "";
  // 星期表头
  var wk = "";
  for (var i = 0; i < cal.weekdays.length; i++) {
    wk += "<span style='left:" + (i * 50.3) + "px'" +
          ((i === 5 || i === 6) ? " class='we'" : "") + ">" + esc(cal.weekdays[i]) + "</span>";
  }
  var wkEl = document.getElementsByClassName("wkd")[0];
  if (wkEl) wkEl.innerHTML = wk;
  // 日期格子（固定 6 行）
  var cellW = 50.3, rowH = 47;
  for (var w = 0; w < cal.weeks.length; w++) {
    html += "<div class='calrow' style='top:" + (w * rowH) + "px'>";
    for (var k = 0; k < 7; k++) {
      var left = (k * cellW + 1).toFixed(1);
      var c = (cal.weeks[w] && cal.weeks[w][k]) ? cal.weeks[w][k] : null;
      if (!c) { html += "<div class='calcell muted' style='left:" + left + "px'></div>"; continue; }
      var cls = "calcell";
      var inMonth = (c.month === cal.month);
      if (c.today) cls += " today";
      if (!inMonth) cls += " muted";
      if (k === 5 || k === 6) cls += " weekend";
      // 副文本 + 颜色：holiday(红) > solar(青) > lunar(灰)；offwork=班(橙)
      // 非本月日期也显示，但整体 muted 半透明，颜色自然偏暗
      var sec = c.sec || c.lunar || "·";
      var kind = c.kind || (c.lunar ? "lunar" : "");
      html += "<div class='" + cls + "' style='left:" + left + "px'>" +
        "<span class='num'>" + c.day + "</span>" +
        "<span class='sec k-" + kind + "'>" + esc(sec) + "</span></div>";
    }
    html += "</div>";
  }
  $("calGrid").innerHTML = html;
}

/* 剪贴板：最近 3 条 */
function clipType(t) {
  if (/^https?:\/\//i.test(t)) return "URL";
  if (/[{};]|=>|<\/?[a-z]/i.test(t)) return "CODE";
  if (t.length > 120) return "LONG";
  return "TXT";
}
function renderClip(d) {
  var list = d.clipHistory || [];
  var n = list.length ? list.length : (d.clipboard ? 1 : 0);
  $("clipCount").innerHTML = n ? ("最近 " + Math.min(3, n) + " 条") : "暂无记录";
  if (!list.length) {
    $("clipList").innerHTML = "<div class='clipempty'>剪贴板为空，复制内容后自动出现</div>";
    return;
  }
  var colors = { URL: "URL", CODE: "CODE", TXT: "TXT", LONG: "LONG" };
  var html = "";
  for (var i = 0; i < list.length && i < 3; i++) {
    var it = list[i];
    var t = it.type || clipType(it.text || "");
    var cls = colors[t] || "TXT";
    html += "<div class='clipitem' style='top:" + (i * 36) + "px'>" +
      "<span class='tag " + cls + "'>" + esc(t) + "</span>" +
      "<div class='txt'>" + esc(it.text) + "</div>" +
      "<div class='meta'>" + esc(it.time || "") + " · 系统剪贴板</div></div>";
  }
  $("clipList").innerHTML = html;
}

/* 千问额度 */
function qwenBar(idx, label, pct) {
  var c = pct >= 85 ? "#fb7185" : pct >= 60 ? "#fbbf24" : "#34d399";
  return "<div class='qrow' style='top:" + (idx * 28) + "px'>" +
    "<span class='qlab'>" + esc(label) + "</span>" +
    "<span class='qpct' style='color:" + c + "'>" + pct + "%</span>" +
    "<div class='bar'><i style='width:" + pct + "%;background:" + c + "'></i></div></div>";
}
function renderQwen(q) {
  q = q || {};
  var h = "";
  if (q.status === "loading") {
    $("qwenSub").innerHTML = "加载中";
    $("qwenSub").className = "chip";
    $("qwenList").innerHTML = "<div class='clipempty'>正在获取额度…</div>";
    return;
  }
  if (q.status === "not-configured") {
    $("qwenSub").innerHTML = "未配置";
    $("qwenList").innerHTML = "<div class='clipempty'>需要千问登录态</div>";
    return;
  }
  // 卡片内最多放 4 行（列表高 112 / 行高 28），多出的在标题 chip 里提示
  var MAXROWS = 4, rows = [], tp = q.tokenplan;
  if (tp && tp.fiveHour && tp.fiveHour.total != null) {
    rows.push({ label: "5小时额度", pct: pctOf(tp.fiveHour) });
  }
  if (tp && tp.weekly && tp.weekly.total != null) {
    rows.push({ label: "7天额度", pct: pctOf(tp.weekly) });
  }
  if (q.free && q.free.length) {
    for (var i = 0; i < q.free.length; i++) {
      var f = q.free[i];
      rows.push({
        label: shortName(f.model),
        pct: f.total ? Math.round((f.total - f.remaining) * 100 / f.total) : 0
      });
    }
  }
  var extra = rows.length > MAXROWS ? rows.length - MAXROWS : 0;
  if (tp && tp.status && tp.status !== "not_subscribed" && tp.spec) {
    $("qwenSub").innerHTML = esc(tp.spec) + " · 剩 " + (tp.remainingDays != null ? tp.remainingDays : "-") + " 天" + (extra ? " · 另 " + extra + " 项" : "");
    $("qwenSub").className = "chip ok";
  } else {
    $("qwenSub").innerHTML = "Token Plan 未订阅" + (extra ? " · 另 " + extra + " 项" : "");
    $("qwenSub").className = "chip warn";
  }
  for (var k = 0; k < rows.length && k < MAXROWS; k++) {
    h += qwenBar(k, rows[k].label, rows[k].pct);
  }
  if (!h) h = "<div class='clipempty'>暂无可用额度数据</div>";
  $("qwenList").innerHTML = h;
}

function render(d) {
  renderGauges(d);
  renderCal(d.calendar);
  renderClip(d);
  renderQwen(d.qwen);
  if (d.buttons) renderBtnGrid(d.buttons);
}

function poll() {
  var x = new XMLHttpRequest();
  x.open("GET", "/api/dashboard", true);
  x.onreadystatechange = function () {
    if (x.readyState === 4 && x.status === 200) {
      try { render(JSON.parse(x.responseText)); } catch (e) { }
    }
  };
  x.send();
}

fit();
window.onresize = fit;
tickClock();
setInterval(tickClock, 1000);
poll();
setInterval(poll, 2000);

/* ===== OLED 防烧屏 + 夜间调暗 ===== */
// 防烧屏：每 2 分钟把整屏内容平移几像素，分散固定亮块（时钟/仪表）的烧灼
var oledIdx = 0;
var oledOffsets = [
  [0, 0], [6, 0], [0, 6], [-6, 0], [0, -6], [4, 4], [-4, -4]
];
function oledShift() {
  // 防烧屏只在主页生效：第二/三屏有 5 分钟无操作自动回主页，无需平移
  if (typeof curPage !== "undefined" && curPage !== 1) return;
  oledIdx = (oledIdx + 1) % oledOffsets.length;
  var o = oledOffsets[oledIdx];
  // 位移作用在 .content（面板内层），避免覆盖 .panel 的 fit 变换和 .pages 的切页变换
  var el = document.getElementsByClassName("content")[0];
  if (!el) return;
  var t = "translate(" + o[0] + "px," + o[1] + "px)";
  el.style.webkitTransform = t;
  el.style.transform = t;
}
setInterval(oledShift, 120000); // 2 分钟

// 夜间调暗：22:00–07:00 显示半透明黑遮罩（旧 WebView 不支持 filter，用遮罩层）
function updateNight() {
  var h = new Date().getHours();
  var night = (h >= 22 || h < 7);
  var ov = $("nightOverlay");
  if (!ov) return;
  if (night) ov.className = "on"; else ov.className = "";
}
updateNight();
setInterval(updateNight, 60000); // 每分钟检查

/* ===== 多页面滑动（鼠标拖拽模拟 / 触摸），不循环 ===== */
/* 屏幕顺序：[快捷键] <-> [主页(默认)] <-> [触控板]  主页居中 */
var pageW = 960, pageNums = 3, swipeThrD = 200;
var pageX = [pageW, 0, -pageW];    // 各页 x 偏移（快捷键在左 / 主页居中 / 触控板在右）
var curPage = 1;                   // 默认主页（中间）
var pagesEl = $("pages");

function setPagesX(x, animate) {
  if (!pagesEl) return;
  if (animate === false) pagesEl.className = "pages dragging";
  else pagesEl.className = "pages";
  var t = "translateX(" + x + "px)";
  pagesEl.style.webkitTransform = t;
  pagesEl.style.transform = t;
}
function gotoPage(n, animate) {
  if (n < 0) n = 0;
  if (n > pageNums - 1) n = pageNums - 1;
  curPage = n;
  setPagesX(pageX[n], animate);
  // 调试：切页时回传服务器日志（?tpdebug=1）
  if (typeof TPDBG !== "undefined" && TPDBG) {
    try {
      var img = new Image();
      img.src = "/api/mouse/log?" + encodeURIComponent("gotoPage n=" + n + " x=" + pageX[n]) + "&t=" + Date.now();
    } catch (e) {}
  }
}

/* ===== 空闲自动返回主页：5 分钟无触摸回到第一屏 ===== */
var IDLE_HOME_MS = 5 * 60 * 1000; // 5 分钟无操作返回主页
var lastActive = Date.now();
function markActive() { lastActive = Date.now(); }
// 捕获阶段监听，任何触摸/按键都算活动（触控板手势、按键、滑页均覆盖）
if (window.addEventListener) {
  document.addEventListener("touchstart", markActive, true);
  document.addEventListener("touchend", markActive, true);
  document.addEventListener("touchmove", markActive, true);
  document.addEventListener("mousedown", markActive, true);
  document.addEventListener("keydown", markActive, true);
}
setInterval(function () {
  if (Date.now() - lastActive >= IDLE_HOME_MS && curPage !== 1) {
    gotoPage(1, true);   // 回第一屏主页（curPage=1 为主页，带动画）
    markActive();        // 重置，避免每秒重复触发
  }
}, 1000);

var swipe = null;
function swipeStart(x) {
  // 第三屏固定：不建立 swipe，页面完全不跟手（触控板手势区，禁止拖动/滑动）
  if (curPage === pageNums - 1) return;
  swipe = { x0: x, dx: 0 }; setPagesX(pageX[curPage], false);
}
function swipeMove(x) {
  if (!swipe) return;
  swipe.dx = x - swipe.x0;
  var base = pageX[curPage];
  // 边缘不循环：首/末页给阻尼（拖动减半）
  if ((curPage === 0 && swipe.dx > 0) ||
      (curPage === pageNums - 1 && swipe.dx < 0)) {
    swipe.dx = swipe.dx / 3;
  }
  setPagesX(base + swipe.dx, false);
}
function swipeEnd() {
  if (!swipe) return;
  var dx = swipe.dx; swipe = null;
  var thr = Math.max(40, swipeThrD * (fitScale || 1)); // 按面板缩放换算成屏幕像素
  // 自然滑动：向右滑(dx>0)切到左边(前一个)，向左滑(dx<0)切到右边(后一个)
  // 第三屏(pageNums-1)禁用滑动返回：触控板手势会与滑动冲突，只能用右上角"主页"按钮回
  if (dx >= thr && curPage > 0 && curPage !== pageNums - 1) gotoPage(curPage - 1, true);
  else if (dx <= -thr && curPage < pageNums - 1) gotoPage(curPage + 1, true);
  else gotoPage(curPage, true); // 回弹
}

// 鼠标拖拽（PC 网页）
document.addEventListener("mousedown", function (e) { swipeStart(e.clientX); });
document.addEventListener("mousemove", function (e) { if (swipe) swipeMove(e.clientX); });
document.addEventListener("mouseup", function () { swipeEnd(); });
// 触摸（手机触摸屏，后续 APK 生效）
document.addEventListener("touchstart", function (e) {
  if (e.touches && e.touches.length) swipeStart(e.touches[0].clientX);
}, false);
document.addEventListener("touchmove", function (e) {
  if (swipe && e.touches && e.touches.length) { swipeMove(e.touches[0].clientX); e.preventDefault(); }
}, false);
document.addEventListener("touchend", function () { swipeEnd(); }, false);
// 第三屏右上角"返回主页"按钮：第三屏是触控板，滑动返回会与触控手势冲突，改用按钮
var backBtn = $("backBtn");
if (backBtn) backBtn.addEventListener("click", function (e) {
  e.stopPropagation();
  gotoPage(1, true); // 回主页（page1）
});
// 键盘左右方向键切页（自然方向：→ 切左边屏/前一个，← 切右边屏/后一个）
document.addEventListener("keydown", function (e) {
  if (e.key === "ArrowRight" || e.key === "PageDown") { gotoPage(curPage - 1, true); e.preventDefault(); }
  else if (e.key === "ArrowLeft" || e.key === "PageUp") { gotoPage(curPage + 1, true); e.preventDefault(); }
  else if (e.key === "Home") { gotoPage(1, true); e.preventDefault(); }
});
// 深链：?page=0 第二屏 / ?page=1 主页 / ?page=2 触控板（默认主页）
(function () {
  var m = /[?&]page=(\d+)/.exec(window.location.search || "");
  var p = m ? parseInt(m[1], 10) : 1;
  gotoPage((p >= 0 && p <= pageNums - 1) ? p : 1, false);
})();

/* ===== 第二屏：PC 快捷键/应用启动 5列×3行=15 格（真实配置，点击执行）===== */
function renderBtnGrid(btns) {
  var el = $("btnGrid");
  if (!el) return;
  var cols = 5, cw = 160, ch = 160, gx = 15, gy = 15;
  var html = "";
  for (var i = 0; i < 15; i++) {
    var col = i % cols, row = Math.floor(i / cols);
    var x = col * (cw + gx), y = row * (ch + gy);
    var b = (btns && btns[i]) || { pos: i + 1, label: "", kind: "none" };
    var off = (b.kind === "none") ? " off" : "";
    var label = b.label || ("位 " + (i + 1));
    html += "<div class='btn-cell' style='left:" + x + "px;top:" + y + "px' data-pos='" + b.pos + "'>" +
      "<div class='btn-ico" + off + "'>" +
        "<span class='btn-label" + off + "'>" + esc(label) + "</span>" +
      "</div></div>";
  }
  el.innerHTML = html;
}
renderBtnGrid(null);

/* 第二屏格子点击执行（区分点按与滑页：位移小于阈值才算点按） */
(function () {
  var grid = $("btnGrid");
  if (!grid || !window.addEventListener) return;
  var sx = 0, sy = 0, tracking = null, touchhandled = false;
  function start(x, y) { sx = x; sy = y; tracking = true; }
  function end(x, y) {
    if (!tracking) return;
    tracking = false;
    touchhandled = true; // 标记本次点击已由 touchend 处理，屏蔽随后合成的 click
    if (Math.abs(x - sx) > 15 || Math.abs(y - sy) > 15) return; // 视为滑动，忽略
    var t = e_target(x, y);
    if (t) fireAction(t);
  }
  function e_target(x, y) {
    var el = document.elementFromPoint ? document.elementFromPoint(x, y) : null;
    while (el && el !== grid && !el.getAttribute("data-pos")) el = el.parentNode;
    return (el && el !== grid) ? el : null;
  }
  /* 按下震动反馈：优先原生桥（双震更明显），回退 Web API */
  function buzz() {
    try {
      if (window.kanban && window.kanban.buzz) { window.kanban.buzz(0); return; } // 0=原生双震
      var n = navigator;
      if (n.vibrate) n.vibrate([40, 50, 40]);
      else if (n.webkitVibrate) n.webkitVibrate([40, 50, 40]);
    } catch (e) {}
  }
  function fireAction(cell) {
    buzz(); // 按下瞬间短震反馈
    var pos = parseInt(cell.getAttribute("data-pos"), 10);
    if (!(pos >= 1)) return;
    var x = new XMLHttpRequest();
    x.open("POST", "/api/action", true);
    x.setRequestHeader("Content-Type", "application/json");
    x.send(JSON.stringify({ pos: pos }));
  }
  grid.addEventListener("touchstart", function (e) {
    if (e.touches && e.touches[0]) start(e.touches[0].clientX, e.touches[0].clientY);
  }, false);
  grid.addEventListener("touchend", function (e) {
    if (e.changedTouches && e.changedTouches[0]) {
      end(e.changedTouches[0].clientX, e.changedTouches[0].clientY);
      if (e.preventDefault) e.preventDefault(); // 阻止浏览器合成 click，避免双触发
      setTimeout(function () { touchhandled = false; }, 500); // 兜底复位
    }
  }, false);
  grid.addEventListener("click", function (e) {
    if (touchhandled) { touchhandled = false; return; } // 触屏已处理，忽略合成 click
    var el = e.target;
    while (el && el !== grid && !el.getAttribute("data-pos")) el = el.parentNode;
    if (el && el !== grid) fireAction(el);
  });
})();

/* ===== 第三屏：笔记本触摸板 =====
   A1 单指移动 / B5 左右键区（含长按拖动）/ C1 双指滚动 / C2 右侧滚动条
   事件用 touchstart/move/end，preventDefault 阻止页面滚动；
   移动/滚轮事件节流 16ms 合并发送，降低请求数。 */
var TP = (function () {
  var SEND_MS = 16;        // 发送节流间隔
  var TAP_MS = 180;        // tap 最长按下时长
  var TAP_MOVE = 10;       // tap 允许的最大位移
  var DBL_MS = 320;        // 双击间隔
  var DRAG_DELAY = 320;    // 长按左键区多久后进入拖动

  var pad = $("tpPad");
  var leftKey = $("tpLeft"), middleKey = $("tpMiddle"), rightKey = $("tpRight");
  var hotC = $("tpCtrlC"), hotX = $("tpCtrlX"), hotV = $("tpCtrlV");
  var statEl = $("tpStat");
  var dragging = false, pendingTap = null, lastTapTime = 0, tapCount = 0;
  var moveAccX = 0, moveAccY = 0, lastSend = 0, moveTimer = null, lastRtt = 0;
  var curMode = "idle", startX = 0, startY = 0, curX = 0, curY = 0, downTime = 0, moved = false;
  var scrollLastY = 0, scrollAcc = 0, scrollLastSend = 0, scrollTimer = null;
  var keyMode = null, keyTimer = null;
  // 双指捏合缩放：捏合=按住 Ctrl + 滚轮。dist0=起始指距，zoomAcc=累计滚轮格数(正=放大)
  var pinchDist0 = 0, pinchLastDist = 0, pinchMode = false, zoomAcc = 0, zoomCtrl = false;
  var PINCH_LOCK = 28;   // 指距变化超过该值(面板px)才判定为捏合，否则当双指滚动

  // 结束一次缩放手势：上报剩余量并松开 Ctrl
  function endZoom() {
    if (zoomAcc) { post("zoom", { delta: Math.round(zoomAcc), end: true }); zoomAcc = 0; }
    else if (zoomCtrl) { post("zoom", { delta: 0, end: true }); }
    zoomCtrl = false;
    pinchMode = false;
    pinchDist0 = 0;
  }

  var xhrStats = { sent: 0, ok: 0, err: 0, lastErr: "" };
  // 调试：把关键状态用 GET 回传服务器日志（?tpdebug=1 时开启）
  var TPDBG = /[?&]tpdebug=1/.test(window.location.search || "");
  function tplog(msg) {
    if (!TPDBG) return;
    try {
      var img = new Image();
      img.src = "/api/mouse/log?" + encodeURIComponent(msg).slice(0, 180) + "&t=" + Date.now();
    } catch (e) {}
  }
  function post(action, extra) {
    var payload = extra || {};
    payload.action = action;          // 后端按 body.action 分发
    var body = JSON.stringify(payload);
    var t0 = (window.performance && performance.now) ? performance.now() : 0;
    var xhr = new XMLHttpRequest();
    xhrStats.sent++;
    xhr.open("POST", "/api/mouse", true);
    xhr.setRequestHeader("Content-Type", "application/json");
    xhr.onreadystatechange = function () {
      if (xhr.readyState === 4) {
        if (xhr.status >= 200 && xhr.status < 300) xhrStats.ok++;
        else { xhrStats.err++; xhrStats.lastErr = "HTTP " + xhr.status; }
        tplog("xhr done status=" + xhr.status + " ok=" + xhrStats.ok + " err=" + xhrStats.err);
        if (t0 && statEl) {
          lastRtt = Math.round(performance.now() - t0);
          statEl.innerHTML = lastRtt + " ms";
        }
      }
    };
    xhr.onerror = function () { xhrStats.err++; xhrStats.lastErr = "net-err"; tplog("xhr onerror"); };
    try { xhr.send(body); }
    catch (e) { xhrStats.err++; xhrStats.lastErr = "exc:" + (e && e.message || e); tplog("xhr exc " + (e && e.message || e)); }
  }

  function scaleVal(v) { return v / (fitScale || 1); }

  // 移动：节流 16ms 合并 dx/dy
  function queueMove(dx, dy) {
    moveAccX += dx; moveAccY += dy;
    var now = (window.performance && performance.now) ? performance.now() : 0;
    var elapsed = now - lastSend;
    if (elapsed >= SEND_MS) {
      flushMove();
    } else if (!moveTimer) {
      moveTimer = window.setTimeout(flushMove, SEND_MS - elapsed);
    }
  }
  function flushMove() {
    if (moveTimer) { window.clearTimeout(moveTimer); moveTimer = null; }
    var now = (window.performance && performance.now) ? performance.now() : 0;
    if (!moveAccX && !moveAccY) { lastSend = now; return; }
    var dx = Math.round(moveAccX), dy = Math.round(moveAccY);
    moveAccX = 0; moveAccY = 0;
    lastSend = now;
    if (dx || dy) post("move", { dx: dx, dy: dy });
  }

  // 滚轮：节流 40ms 合并
  function queueScroll(dy) {
    scrollAcc += dy;
    var now = (window.performance && performance.now) ? performance.now() : 0;
    var elapsed = now - scrollLastSend;
    if (elapsed >= 40) flushScroll();
    else if (!scrollTimer) scrollTimer = window.setTimeout(flushScroll, 40 - elapsed);
  }
  function flushScroll() {
    if (scrollTimer) { window.clearTimeout(scrollTimer); scrollTimer = null; }
    var now = (window.performance && performance.now) ? performance.now() : 0;
    if (!scrollAcc) { scrollLastSend = now; return; }
    var dy = Math.round(scrollAcc);
    scrollAcc = 0; scrollLastSend = now;
    if (dy) post("scroll", { dy: dy });
  }

  // 手指按下：判定模式
  function touchStart(e) {
    e.preventDefault();
    var touches = e.touches || [];
    var t0 = touches[0];
    curX = t0.clientX; curY = t0.clientY;
    tplog("ts n=" + touches.length + " xy=" + Math.round(curX) + "," + Math.round(curY));
    if (touches.length === 1) {
      curMode = "move";
      startX = curX; startY = curY;
      downTime = (window.performance && performance.now) ? performance.now() : 0;
      moved = false;
    } else if (touches.length === 2) {
      // 进入第二指：若此前是未触发的 tap，先补左键 down 进入拖动
      if (curMode === "move" && !moved && !dragging &&
          (window.performance.now() - downTime) < TAP_MS) {
        post("button", { button: "left", act: "down" });
        dragging = true;
      }
      curMode = "scroll";
      scrollLastY = (touches[0].clientY + touches[1].clientY) / 2;
      // 记录起始指距，用于区分捏合(缩放)与双指滚动
      var ddx = touches[0].clientX - touches[1].clientX;
      var ddy = touches[0].clientY - touches[1].clientY;
      pinchDist0 = Math.sqrt(ddx * ddx + ddy * ddy) / (fitScale || 1);
      pinchLastDist = pinchDist0;
      pinchMode = false;
      zoomAcc = 0;
      flushMove();
    } else if (touches.length >= 3) {
      curMode = "middle";
      flushMove();
      if (!dragging) post("button", { button: "middle", act: "click" });
    }
  }

  function touchMove(e) {
    e.preventDefault();
    var touches = e.touches || [];
    if (!touches.length) return;
    var t0 = touches[0];
    if (curMode === "move") {
      var dx = t0.clientX - curX, dy = t0.clientY - curY;
      curX = t0.clientX; curY = t0.clientY;
      var total = Math.abs(t0.clientX - startX) + Math.abs(t0.clientY - startY);
      if (total > TAP_MOVE) moved = true;
      tplog("tm dx=" + Math.round(dx) + " dy=" + Math.round(dy) + " acc=" + Math.round(moveAccX) + "," + Math.round(moveAccY));
      // 已进入拖动状态时按住左键移动；否则普通移动
      queueMove(scaleVal(dx), scaleVal(dy));
    } else if (curMode === "scroll" && touches.length >= 2) {
      // 先算指距变化，判定捏合(缩放)还是平移(滚动)
      var ddx = touches[0].clientX - touches[1].clientX;
      var ddy = touches[0].clientY - touches[1].clientY;
      var dist = Math.sqrt(ddx * ddx + ddy * ddy) / (fitScale || 1);
      if (!pinchMode && pinchDist0 > 0 && Math.abs(dist - pinchDist0) > PINCH_LOCK) {
        pinchMode = true;      // 指距变化超阈值，锁定为缩放手势
      }
      if (pinchMode) {
        // 捏合：指距每变化约 26 面板px 折算 1 格滚轮（张开=放大，捏合=缩小）
        var d = dist - pinchLastDist;
        pinchLastDist = dist;
        zoomAcc += d / 26;
        var steps = 0;
        while (zoomAcc >= 1 || zoomAcc <= -1) {
          steps += (zoomAcc >= 1) ? 1 : -1;
          zoomAcc -= (zoomAcc >= 1) ? 1 : -1;
        }
        // 进入捏合即按住 Ctrl（与是否有整格解耦，避免重复 start 卡 Ctrl）
        if (!zoomCtrl) { post("zoom", { delta: 0, start: true }); zoomCtrl = true; }
        if (steps) post("zoom", { delta: steps });
      } else {
        var mid = (touches[0].clientY + touches[1].clientY) / 2;
        var sdy = mid - scrollLastY;
        scrollLastY = mid;
        queueScroll(scaleVal(sdy) * 0.6);
      }
    }
  }

  function touchEnd(e) {
    e.preventDefault();
    var touches = (e.touches && e.touches.length) ? e.touches : [];
    var now = (window.performance && performance.now) ? performance.now() : 0;
    if (curMode === "move" && touches.length === 0) {
      flushMove();
      if (!moved && (now - downTime) < TAP_MS) {
        // tap：与上次 tap 间隔短 → 双击
        if (pendingTap) { window.clearTimeout(pendingTap); pendingTap = null; }
        if (now - lastTapTime < DBL_MS) {
          post("button", { button: "left", act: "click" });
          post("button", { button: "left", act: "click" });
          lastTapTime = 0;
        } else {
          pendingTap = window.setTimeout(function () {
            pendingTap = null;
            post("button", { button: "left", act: "click" });
          }, 30);
          lastTapTime = now;
        }
      }
      curMode = "idle";
    } else if (curMode === "scroll") {
      flushScroll();          // 双指滚动结束，只上报滚动（右键用底部实体键，不做双指轻点右键）
      if (touches.length === 0) {
        if (pinchMode || zoomCtrl) endZoom();   // 捏合结束：上报剩余量并松开 Ctrl
        curMode = "idle";
      } else if (touches.length === 1) {
        if (pinchMode || zoomCtrl) endZoom();   // 抬起一指：先收尾缩放
        curMode = "move";
        var t0 = touches[0];
        curX = t0.clientX; curY = t0.clientY;
        startX = curX; startY = curY;
        moved = true;
        downTime = now;
      }
    } else if (curMode === "middle") {
      if (pinchMode || zoomCtrl) endZoom();     // 三指落下会打断缩放，收尾防卡 Ctrl
      if (touches.length === 0) curMode = "idle";
    } else if (touches.length === 0) {
      if (pinchMode || zoomCtrl) endZoom();
      curMode = "idle";
    }
  }

  // 底部按键区
  function bindKey(el, button) {
    if (!el) return;
    function down(e) {
      e.preventDefault(); e.stopPropagation();
      el.className += " down";
      keyMode = button;
      post("button", { button: button, act: "down" });
      // 长按后进入拖动（左键长按拖动用）
      if (button === "left") {
        keyTimer = window.setTimeout(function () { dragging = true; }, DRAG_DELAY);
      }
    }
    function up(e) {
      e.preventDefault(); e.stopPropagation();
      el.className = el.className.replace(/\s*down\b/, "");
      if (keyTimer) { window.clearTimeout(keyTimer); keyTimer = null; }
      post("button", { button: button, act: "up" });
      dragging = false;
      keyMode = null;
    }
    if (window.addEventListener) {
      el.addEventListener("touchstart", down, false);
      el.addEventListener("touchend", up, false);
      el.addEventListener("touchcancel", up, false);
      el.addEventListener("mousedown", function (e) { down({ preventDefault: function(){}, stopPropagation: function(){}, touches: null }); });
      el.addEventListener("mouseup", function (e) { up({ preventDefault: function(){}, stopPropagation: function(){}, touches: null }); });
    }
  }

  // 底部快捷键区：按下即发送组合键（Ctrl+C / X / V）
  function bindHot(el, key) {
    if (!el) return;
    function tap(e) {
      e.preventDefault(); e.stopPropagation();
      el.className += " down";
      post("hotkey", { key: key, mod: "ctrl" });
      window.setTimeout(function () {
        el.className = el.className.replace(/\s*down\b/, "");
      }, 120);
    }
    if (window.addEventListener) {
      el.addEventListener("touchstart", tap, false);
      el.addEventListener("mousedown", function (e) { tap({ preventDefault: function(){}, stopPropagation: function(){} }); });
    }
  }

  function init() {
    if (!pad) { tplog("init: no pad"); return; }
    tplog("init ok pad=" + !!pad + " fs=" + (fitScale || 1));
    // 调试：document 级 touchstart 记录 target，判断触摸到底落在哪个元素
    if (TPDBG) {
      document.addEventListener("touchstart", function (e) {
        var t = (e.touches && e.touches[0]) || {};
        var tg = e.target || {};
        tplog("doc-ts tgt=" + (tg.tagName || "?") + "#" + (tg.id || "") + "." + (tg.className || "") +
          " xy=" + Math.round(t.clientX) + "," + Math.round(t.clientY));
      }, false);
      // 报告 touchpad / page3 的实际位置（相对视口）
      window.setInterval(function () {
        try {
          var r = pad.getBoundingClientRect();
          var pg = document.getElementsByClassName("page3")[0];
          var pr = pg ? pg.getBoundingClientRect() : null;
          var ct = document.getElementsByClassName("content")[0];
          var pagesEl = document.getElementById("pages");
          tplog("curPage=" + curPage + " vp=" + window.innerWidth + "x" + window.innerHeight +
            " pagesX=" + (pagesEl ? (pagesEl.style.webkitTransform || pagesEl.style.transform || "none") : "?") +
            " pad.x=" + Math.round(r.left) + ".." + Math.round(r.right) + " y=" + Math.round(r.top) + ".." + Math.round(r.bottom) +
            " p3=" + (pr ? Math.round(pr.left) + ".." + Math.round(pr.right) : "null"));
        } catch (e) { tplog("rect err " + (e && e.message || e)); }
      }, 1500);
    }
    pad.addEventListener("touchstart", touchStart, false);
    pad.addEventListener("touchmove", touchMove, false);
    pad.addEventListener("touchend", touchEnd, false);
    pad.addEventListener("touchcancel", touchEnd, false);
    // 可视调试层：?tpdebug=1 时在手势区底部显示最近事件
    if (/[?&]tpdebug=1/.test(window.location.search || "")) {
      var dbg = document.createElement("div");
      dbg.id = "tpDbg";
      dbg.style.cssText = "position:absolute;left:6px;bottom:6px;width:844px;height:76px;" +
        "background:rgba(0,0,0,.75);color:#67e8f9;font:11px monospace;padding:4px 6px;" +
        "white-space:pre;pointer-events:none;z-index:99;overflow:hidden;";
      pad.appendChild(dbg);
      var dbgEvs = ["touchstart", "touchmove", "touchend", "touchcancel"];
      for (var di = 0; di < dbgEvs.length; di++) {
        (function (ev) {
          pad.addEventListener(ev, function (e) {
            var t = (e.touches && e.touches[0]) || (e.changedTouches && e.changedTouches[0]) || {};
            var line = ev + " n=" + ((e.touches && e.touches.length) || 0) +
              " xy=" + Math.round(t.clientX) + "," + Math.round(t.clientY) +
              " mode=" + curMode + " fs=" + (fitScale || 1).toFixed(2);
            dbg.innerHTML = line + "\n" + dbg.innerHTML.split("\n").slice(0, 5).join("\n");
          }, false);
        })(dbgEvs[di]);
      }
      // 每 500ms 刷新 XHR 统计行（调试层顶部）
      window.setInterval(function () {
        if (!dbg) return;
        var stat = "XHR sent=" + xhrStats.sent + " ok=" + xhrStats.ok + " err=" + xhrStats.err +
          (xhrStats.lastErr ? " last=" + xhrStats.lastErr : "");
        var lines = dbg.innerHTML.split("\n");
        if (lines[0] && lines[0].indexOf("XHR") === 0) lines.shift();
        dbg.innerHTML = stat + "\n" + lines.slice(0, 6).join("\n");
      }, 500);
    }
    bindKey(leftKey, "left");
    bindKey(middleKey, "middle");
    bindKey(rightKey, "right");
    bindHot(hotC, "c");
    bindHot(hotX, "x");
    bindHot(hotV, "v");
  }
  init();

  return {
    flush: function () { flushMove(); flushScroll(); }
  };
})();
