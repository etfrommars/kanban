/* 上位机设置页逻辑（兼容旧 WebView，ES5） */
(function () {
  "use strict";
  function $(id) { return document.getElementById(id); }

  var toastTimer = null;
  function toast(msg, ok) {
    var t = $("toast");
    t.textContent = msg;
    t.style.borderColor = ok === false ? "rgba(248,113,113,.5)" : "rgba(52,211,153,.5)";
    t.style.color = ok === false ? "#f87171" : "#34d399";
    t.style.display = "block";
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.style.display = "none"; }, 2600);
  }

  function loadConfig() {
    fetch("/api/config").then(function (r) { return r.json(); }).then(function (c) {
      $("port").value = c.port;
      $("autostart").checked = !!c.autostart;
    }).catch(function () {});
  }

  function loadStatus() {
    fetch("/api/status").then(function (r) { return r.json(); }).then(function (s) {
      $("sRunning").textContent = s.running ? "运行中" : "已停止";
      $("sIp").textContent = s.lan_ip;
      $("sUrl").textContent = s.url;
      $("sDev").textContent = s.devices + " 台";
    }).catch(function () {});
  }

  function save() {
    var port = parseInt($("port").value, 10);
    if (!(port >= 1 && port <= 65535)) { toast("端口需为 1-65535 的数字", false); return; }
    var body = JSON.stringify({ port: port, autostart: $("autostart").checked });
    fetch("/api/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: body
    }).then(function (r) { return r.json(); }).then(function (res) {
      if (!res.ok) { toast("保存失败", false); return; }
      toast("已保存");
      var cur = location.port ? parseInt(location.port, 10) : 80;
      if (res.port && res.port !== cur) {
        toast("端口已切换到 " + res.port + "，正在跳转…");
        setTimeout(function () {
          location.port = res.port;
        }, 900);
      }
    }).catch(function () { toast("保存失败", false); });
  }

  $("save").addEventListener("click", save);
  /* ===== 第二屏按钮编辑 ===== */
  var KINDS = [["none", "空"], ["app", "应用"], ["key", "快捷键"]];
  function bpost(url, obj, cb) {
    var x = new XMLHttpRequest();
    x.open("POST", url, true);
    x.setRequestHeader("Content-Type", "application/json");
    x.onreadystatechange = function () {
      if (x.readyState === 4) {
        var d = {};
        try { d = JSON.parse(x.responseText); } catch (e) {}
        cb(d, x.status);
      }
    };
    x.send(JSON.stringify(obj));
  }
  function loadButtons() {
    var x = new XMLHttpRequest();
    x.open("GET", "/api/buttons", true);
    x.onreadystatechange = function () {
      if (x.readyState === 4 && x.status === 200) {
        var arr = [];
        try { arr = JSON.parse(x.responseText); } catch (e) {}
        renderBtnRows(arr);
      }
    };
    x.send();
  }
  /* 快捷键下拉表（含多媒体键）+ 自定义录制 */
  var KEY_GROUPS = [
    ["常用组合", [["ctrl+c", "复制 Ctrl+C"], ["ctrl+v", "粘贴 Ctrl+V"], ["ctrl+x", "剪切 Ctrl+X"],
      ["ctrl+z", "撤销 Ctrl+Z"], ["ctrl+s", "保存 Ctrl+S"], ["ctrl+a", "全选 Ctrl+A"],
      ["ctrl+w", "关闭标签 Ctrl+W"], ["ctrl+t", "新标签 Ctrl+T"], ["alt+tab", "切换窗口 Alt+Tab"],
      ["alt+f4", "关闭程序 Alt+F4"], ["win+d", "显示桌面 Win+D"], ["win+e", "资源管理器 Win+E"],
      ["win+l", "锁屏 Win+L"], ["ctrl+shift+esc", "任务管理器 Ctrl+Shift+Esc"]]],
    ["多媒体", [["volumeup", "音量 +"], ["volumedown", "音量 −"], ["mute", "静音"],
      ["playpause", "播放/暂停"], ["nexttrack", "下一首"], ["prevtrack", "上一首"], ["stop", "停止"],
      ["brightnessup", "亮度 +"], ["brightnessdown", "亮度 −"]]],
    ["功能键", [["f1", "F1"], ["f2", "F2"], ["f3", "F3"], ["f4", "F4"], ["f5", "F5"], ["f6", "F6"],
      ["f7", "F7"], ["f8", "F8"], ["f9", "F9"], ["f10", "F10"], ["f11", "F11"], ["f12", "F12"]]],
    ["导航/编辑", [["enter", "回车 Enter"], ["esc", "Esc"], ["tab", "Tab"], ["space", "空格"],
      ["backspace", "退格"], ["delete", "Delete"], ["home", "Home"], ["end", "End"],
      ["pageup", "PageUp"], ["pagedown", "PageDown"],
      ["up", "↑ 上"], ["down", "↓ 下"], ["left", "← 左"], ["right", "→ 右"]]]
  ];
  function keyOpts() {
    var h = "<option value=''>选择键值…</option><option value='__calc__'>计算器（启动应用）</option><option value='__rec__'>⌨ 自定义录制…</option>";
    for (var g = 0; g < KEY_GROUPS.length; g++) {
      h += "<optgroup label='" + KEY_GROUPS[g][0] + "'>";
      var items = KEY_GROUPS[g][1];
      for (var i = 0; i < items.length; i++) {
        h += "<option value='" + items[i][0] + "'>" + items[i][1] + "</option>";
      }
      h += "</optgroup>";
    }
    return h;
  }
  function renderBtnRows(arr) {
    var box = $("btnRows");
    if (!box) return;
    var html = "";
    for (var i = 0; i < arr.length; i++) {
      var b = arr[i];
      var isKey = (b.kind === "key");
      html += "<div class='brow" + (isKey ? " keytype" : "") + "' data-pos='" + b.pos + "'>" +
        "<span class='bpos'>" + b.pos + "</span>" +
        "<input type='text' class='blabel' value=\"" + escAttr(b.label) + "\">" +
        "<select class='bkind'>" + kindOpts(b.kind) + "</select>" +
        "<input type='text' class='bvalue' value=\"" + escAttr(b.value || "") + "\" placeholder='" + (isKey ? "win+d" : "程序路径") + "'>" +
        "<select class='bkey'" + (isKey ? "" : " style='display:none'") + ">" + keyOpts() + "</select>" +
        "<button class='brec'" + (isKey ? "" : " style='display:none'") + ">⌨</button>" +
        "<button class='btest'>测试</button>" +
        "<button class='bsave'>保存</button>" +
        "</div>";
    }
    box.innerHTML = html;
  }
  function kindOpts(sel) {
    var h = "";
    for (var i = 0; i < KINDS.length; i++) {
      h += "<option value='" + KINDS[i][0] + "'" + (KINDS[i][0] === sel ? " selected" : "") + ">" + KINDS[i][1] + "</option>";
    }
    return h;
  }
  function escAttr(s) {
    return String(s).replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
  }
  function rowOf(btn) {
    var el = btn;
    while (el && !el.getAttribute("data-pos")) el = el.parentNode;
    return el;
  }
  function rowVals(row) {
    return {
      pos: parseInt(row.getAttribute("data-pos"), 10),
      label: row.querySelector(".blabel").value,
      kind: row.querySelector(".bkind").value,
      value: row.querySelector(".bvalue").value
    };
  }
  var recInput = null;  // 当前正在录制的 .bvalue 输入框

  function keyName(e) {
    var k = e.key;
    if (!k) return "";
    if (k === " ") return "space";
    if (/^F\d{1,2}$/.test(k)) return k.toLowerCase();
    if (k === "Escape") return "esc";
    if (k === "ArrowUp") return "up";
    if (k === "ArrowDown") return "down";
    if (k === "ArrowLeft") return "left";
    if (k === "ArrowRight") return "right";
    if (k.length === 1) return k.toLowerCase();
    return k.toLowerCase();
  }
  function stopRec() {
    if (recInput) recInput.classList.remove("recording");
    recInput = null;
  }
  function startRec(inp) {
    stopRec();
    recInput = inp;
    inp.classList.add("recording");
    inp.value = "";
    inp.placeholder = "按下组合键…";
  }
  function onRecKey(e) {
    if (!recInput) return;
    var k = e.key;
    if (k === "Escape") { stopRec(); e.preventDefault(); return; }
    var parts = [];
    if (e.ctrlKey) parts.push("ctrl");
    if (e.altKey) parts.push("alt");
    if (e.shiftKey) parts.push("shift");
    if (e.metaKey) parts.push("win");
    var name = keyName(e);
    if (["control", "shift", "alt", "meta"].indexOf(name) >= 0) {
      e.preventDefault();
      recInput.value = parts.join("+");
      return;
    }
    if (!name) return;
    parts.push(name);
    recInput.value = parts.join("+");
    stopRec();
    e.preventDefault();
  }

  function bindBtnRows() {
    var box = $("btnRows");
    if (!box || !box.addEventListener) return;
    box.addEventListener("click", function (e) {
      var t = e.target;
      if (!t || !t.tagName || t.tagName.toLowerCase() !== "button") return;
      var row = rowOf(t);
      if (!row) return;
      if (t.className === "brec") {
        var inp = row.querySelector(".bvalue");
        if (recInput === inp) { stopRec(); inp.placeholder = "win+d"; }
        else { startRec(inp); }
        return;
      }
      var v = rowVals(row);
      if (t.className === "bsave") {
        bpost("/api/buttons", v, function (d, st) {
          if (st === 200 && d.ok) {
            toast("位 " + v.pos + " 已保存");
          } else { toast("保存失败", false); }
        });
      } else if (t.className === "btest") {
        // 先存再测，保证测的是当前输入
        bpost("/api/buttons", v, function (d, st) {
          if (!(st === 200 && d.ok)) { toast("保存失败", false); return; }
          bpost("/api/action", { pos: v.pos }, function (r) {
            toast(r && r.ok ? (r.msg || "已执行") : (r && r.msg ? r.msg : "未配置"), !(r && r.ok));
          });
        });
      }
    });
    // 快捷键下拉：选中即填入（修饰键追加，可组合）
    box.addEventListener("change", function (e) {
      var t = e.target;
      if (!t || !t.className) return;
      var row = rowOf(t);
      if (!row) return;
      if (t.className === "bkey") {
        var v = t.value, inp = row.querySelector(".bvalue");
        if (v === "__calc__") {
          // 计算器：本质是启动应用，自动把该格配成"应用"+calc.exe
          t.value = "";
          row.querySelector(".bkind").value = "app";
          row.className = "brow";
          inp.value = "calc.exe";
          inp.placeholder = "程序路径";
          var ks = row.querySelector(".bkey"), kr = row.querySelector(".brec");
          if (ks) ks.style.display = "none";
          if (kr) kr.style.display = "none";
          toast("已填入计算器，点「保存」生效");
          return;
        }
        if (v === "__rec__") { t.value = ""; startRec(inp); return; }
        if (!v) return;
        inp.value = inp.value ? inp.value.replace(/\+$/, "") + "+" + v : v;
        t.value = "";
      } else if (t.className === "bkind") {
        var isKey = (t.value === "key");
        row.className = "brow" + (isKey ? " keytype" : "");
        // 显式切换键值下拉/录制按钮的显示（不依赖 CSS 类切换，兼容旧 WebView）
        var ksel = row.querySelector(".bkey"), krec = row.querySelector(".brec");
        if (ksel) ksel.style.display = isKey ? "inline-block" : "none";
        if (krec) krec.style.display = isKey ? "inline-block" : "none";
        row.querySelector(".bvalue").placeholder = isKey ? "win+d" : "程序路径";
      }
    });
    document.addEventListener("keydown", function (e) {
      if (recInput) onRecKey(e);
    }, true);
  }

  loadButtons();
  bindBtnRows();
  loadConfig();
  loadStatus();
  setInterval(loadStatus, 3000);
})();
