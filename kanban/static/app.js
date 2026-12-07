/* 看板前端（ES5，兼容 Android 4.4 老 WebView） */
var state = { lists: [], cards: [] };
var POLL = 3000;

function $(id) { return document.getElementById(id); }
function esc(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}
function cardsOf(listId) {
  var out = [];
  for (var i = 0; i < state.cards.length; i++) {
    if (state.cards[i].list_id === listId) out.push(state.cards[i]);
  }
  return out;
}
function listIndex(id) {
  for (var i = 0; i < state.lists.length; i++) if (state.lists[i].id === id) return i;
  return -1;
}

function api(op, data) {
  var x = new XMLHttpRequest();
  x.open("POST", "/api/op", true);
  x.setRequestHeader("Content-Type", "application/json");
  var body = data || {};
  body.op = op;
  x.onreadystatechange = function () {
    if (x.readyState === 4) {
      if (x.status === 200) {
        try { state = JSON.parse(x.responseText); render(); } catch (e) {}
      }
      setStatus("已同步 " + new Date().toLocaleTimeString());
    }
  };
  x.send(JSON.stringify(body));
}

function setStatus(t) { $("status").innerHTML = esc(t); }

function render() {
  var board = $("board");
  board.innerHTML = "";

  for (var i = 0; i < state.lists.length; i++) {
    board.appendChild(renderList(state.lists[i]));
  }
  board.appendChild(renderAddList());
}

function renderList(list) {
  var div = document.createElement("div");
  div.className = "list";

  var h = document.createElement("h2");
  h.innerHTML = esc(list.title);
  h.title = "点击改名";
  h.onclick = function () { startRenameList(h, list); };
  var del = document.createElement("button");
  del.className = "del-list";
  del.innerHTML = "✕";
  del.onclick = function () { api("deleteList", { id: list.id }); };
  div.appendChild(h);
  div.appendChild(del);

  var cs = cardsOf(list.id);
  for (var j = 0; j < cs.length; j++) {
    div.appendChild(renderCard(cs[j], list, j, cs.length));
  }

  var add = document.createElement("div");
  add.className = "addcard";
  var inp = document.createElement("input");
  inp.placeholder = "新卡片标题，回车添加";
  var btn = document.createElement("button");
  btn.innerHTML = "添加卡片";
  function doAdd() {
    var t = inp.value.replace(/^\s+|\s+$/g, "");
    if (!t) return;
    api("addCard", { listId: list.id, title: t });
    inp.value = "";
  }
  btn.onclick = doAdd;
  inp.onkeydown = function (e) { if (e.keyCode === 13) doAdd(); };
  add.appendChild(inp);
  add.appendChild(btn);
  div.appendChild(add);

  return div;
}

function renderCard(card, list, idx, count) {
  var div = document.createElement("div");
  div.className = "card";

  var t = document.createElement("div");
  t.className = "ct";
  t.innerHTML = esc(card.title);
  t.title = "点击编辑";
  t.onclick = function () { startEditCard(card, t, d); };
  div.appendChild(t);

  var d = document.createElement("div");
  d.className = "cd";
  d.innerHTML = esc(card.description || "");
  div.appendChild(d);

  var tools = document.createElement("div");
  tools.className = "tools";

  var l = document.createElement("button");
  l.innerHTML = "◀";
  l.onclick = function () { moveCard(card, list, idx - 1); };

  var r = document.createElement("button");
  r.innerHTML = "▶";
  r.onclick = function () { moveCard(card, list, idx + 1); };

  var x = document.createElement("button");
  x.className = "del";
  x.innerHTML = "删除";
  x.onclick = function () { api("deleteCard", { id: card.id }); };

  tools.appendChild(l);
  tools.appendChild(r);
  tools.appendChild(x);
  div.appendChild(tools);

  return div;
}

function moveCard(card, list, idx) {
  var cs = cardsOf(list.id);
  if (idx < 0 || idx > cs.length - 1) return;
  api("moveCard", { id: card.id, listId: list.id, index: idx });
}

function startRenameList(h, list) {
  var inp = document.createElement("input");
  inp.className = "edit-title";
  inp.value = list.title;
  h.innerHTML = "";
  h.appendChild(inp);
  inp.focus();
  function save() {
    var t = inp.value.replace(/^\s+|\s+$/g, "");
    if (t) api("renameList", { id: list.id, title: t });
    else render();
  }
  inp.onblur = save;
  inp.onkeydown = function (e) { if (e.keyCode === 13) save(); if (e.keyCode === 27) render(); };
}

function startEditCard(card, tEl, dEl) {
  var ti = document.createElement("input");
  ti.className = "edit-title";
  ti.value = card.title;
  var ta = document.createElement("textarea");
  ta.className = "edit-title";
  ta.style.height = "60px";
  ta.value = card.description || "";
  tEl.innerHTML = ""; tEl.appendChild(ti);
  dEl.innerHTML = ""; dEl.appendChild(ta);
  ti.focus();
  function save() {
    api("updateCard", { id: card.id, title: ti.value, description: ta.value });
  }
  ta.onblur = save;
  ti.onblur = save;
}

function renderAddList() {
  var div = document.createElement("div");
  div.className = "addlist";
  var inp = document.createElement("input");
  inp.placeholder = "新列表名称";
  var btn = document.createElement("button");
  btn.innerHTML = "创建列表";
  function go() {
    var t = inp.value.replace(/^\s+|\s+$/g, "");
    if (!t) return;
    api("addList", { title: t });
    inp.value = "";
  }
  btn.onclick = go;
  inp.onkeydown = function (e) { if (e.keyCode === 13) go(); };
  div.appendChild(inp);
  div.appendChild(btn);
  return div;
}

function poll() {
  var x = new XMLHttpRequest();
  x.open("GET", "/api/state", true);
  x.onreadystatechange = function () {
    if (x.readyState === 4) {
      if (x.status === 200) {
        try { state = JSON.parse(x.responseText); render(); setStatus("已同步 " + new Date().toLocaleTimeString()); }
        catch (e) { setStatus("数据解析失败"); }
      } else {
        setStatus("连接失败 (" + x.status + ")");
      }
    }
  };
  x.send();
}

$("btnAddList").onclick = function () {
  var inp = document.querySelector(".addlist input");
  if (inp) inp.focus();
};

poll();
setInterval(poll, POLL);
