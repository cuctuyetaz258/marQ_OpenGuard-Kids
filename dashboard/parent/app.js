"use strict";
const $ = id => document.getElementById(id);
let csrf = "", role = "parent", children = [], selected = null, policy = null, slots = [];

function canWrite() {
  return role === "parent" || role === "admin";
}

function txt(tag, value, cls) {
  const n = document.createElement(tag);
  n.textContent = value;
  if (cls) n.className = cls;
  return n;
}

function button(label, fn, cls) {
  const b = txt("button", label, cls);
  b.type = "button";
  b.addEventListener("click", () => act(fn));
  return b;
}

// Tên đăng nhập chung chung và tên kỹ thuật được đổi thành cách gọi quen thuộc
function who(name) {
  return { parent: "Phụ huynh", admin: "Quản trị viên", device: "Máy của trẻ" }[name] || name;
}

function notify(message) {
  $("message").textContent = message;
}

// Hộp thoại chung: câu hỏi có/không trả về true/false; có ô nhập thì trả về chữ, hoặc null khi hủy
function ask(message, withInput) {
  return new Promise(done => {
    const dialog = $("ask"), field = $("ask-input");
    let result = withInput ? null : false;
    $("ask-text").textContent = message;
    field.hidden = !withInput;
    field.value = "";
    $("ask-ok").textContent = withInput ? "Gửi trả lời" : "Tiếp tục";
    $("ask-ok").onclick = () => {
      result = withInput ? field.value : true;
      dialog.close();
    };
    $("ask-no").onclick = () => dialog.close();
    field.onkeydown = ev => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        $("ask-ok").click();
      }
    };
    dialog.onclose = () => done(result);
    dialog.showModal();
  });
}

async function api(path, body) {
  const opts =
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
          body: JSON.stringify(body),
        };
  const r = await fetch(path, opts);
  const data = await r.json();
  if (!r.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : "Không thể thực hiện yêu cầu");
  }
  return data;
}

async function act(fn) {
  try {
    await fn();
  } catch (err) {
    notify(err.message);
  }
}

function form(id, fn) {
  $(id).addEventListener("submit", ev => {
    ev.preventDefault();
    act(() => fn(ev.target));
  });
}

function applyRoleUI() {
  const writable = canWrite();
  $("child-form").hidden = !writable;
  $("pair").hidden = !writable;
  $("erase-child").hidden = !writable;
  $("save-policy").hidden = $("undo-policy").hidden = !writable;
  const f = $("policy-form");
  for (const el of f.elements) {
    if (!["save-policy", "undo-policy"].includes(el.id)) el.disabled = !writable;
  }
}

function loggedIn(user) {
  csrf = user.csrf;
  role = user.role || "parent";
  $("login").hidden = true;
  $("workspace").hidden = false;
  $("logout").hidden = false;
  const roleLabel =
    role === "admin" ? " (Quản trị)" : role === "child-view" ? " (Chế độ chỉ xem)" : "";
  $("greeting").textContent = "Xem báo cáo, trả lời yêu cầu và đặt quy tắc sử dụng." + roleLabel;
  applyRoleUI();
}

function loggedOut() {
  $("login").hidden = false;
  $("workspace").hidden = true;
  $("logout").hidden = true;
  csrf = "";
  role = "parent";
}

form("login-form", async f => {
  loggedIn(await api("/auth/login", Object.fromEntries(new FormData(f))));
  f.reset();
  notify("");
  await refresh();
});

$("logout").onclick = () =>
  act(async () => {
    await api("/auth/logout", {});
    loggedOut();
    notify("");
  });

form("child-form", async f => {
  const c = await api("/parent/children", Object.fromEntries(new FormData(f)));
  selected = c.id;
  f.reset();
  await refresh();
});

async function refresh() {
  children = await api("/parent/children");
  if (!children.some(c => c.id === selected)) selected = children[0]?.id;
  $("children").replaceChildren(
    ...children.map(c =>
      button(
        c.name,
        async () => {
          if (!(await confirmDiscard())) return;
          setDirty(false);
          selected = c.id;
          $("pair-code").hidden = true;
          await refresh();
        },
        c.id === selected ? "active" : ""
      )
    )
  );
  $("details").hidden = !selected;
  if (!selected) return;

  const c = children.find(c => c.id === selected);
  $("child-title").textContent = c.name;
  $("device-count").textContent = c.devices.length;
  const writable = canWrite();

  $("devices").replaceChildren(
    ...c.devices.map(d => {
      const item = txt("div", "", "item");
      item.append(
        txt("strong", "Thiết bị " + d.id.slice(0, 8)),
        txt(
          "p",
          d.revoked
            ? "Đã thu hồi"
            : (d.seen && Date.now() / 1000 - d.seen < 120 ? "Đang kết nối" : "Ngoại tuyến") +
                " · " +
                Math.floor(d.used / 60) +
                " phút"
        )
      );
      if (writable && !d.revoked) {
        const actions = txt("div", "", "actions");
        for (const [label, op] of [
          ["Khóa", "lock"],
          ["Mở khóa", "unlock"],
          ["+15 phút", "add_time"],
          ["Xóa dữ liệu", "erase"],
          ["Thu hồi", "revoke"],
        ]) {
          actions.append(
            button(
              label,
              async () => {
                if (["erase", "revoke"].includes(op) && !await ask("Xác nhận " + label + "?")) return;
                await api("/parent/devices/" + d.id + "/command", { type: op });
                notify("Đã gửi lệnh: " + label);
                await refresh();
              },
              ["erase", "revoke"].includes(op) ? "danger" : "secondary"
            )
          );
        }
        item.append(actions);
      }
      return item;
    })
  );
  if (!c.devices.length) $("devices").append(txt("p", "Chưa ghép thiết bị", "empty"));

  // Đang sửa dở thì giữ nguyên, trừ khi đổi sang trẻ khác hoặc quy tắc đã có bản mới
  if (!dirty || policy?.id !== c.policy.id || policy?.version !== c.policy.version) setPolicy(c.policy);
  applyRoleUI();
  await reports();
}

$("pair").onclick = () =>
  act(async () => {
    const r = await api("/parent/children/" + selected + "/pair", {});
    $("pair-code").hidden = false;
    $("pair-code").textContent = "Mã ghép thiết bị: " + r.code + " (10 phút, dùng một lần).";
  });

$("erase-child").onclick = () =>
  act(async () => {
    if (!selected) return;
    const c = children.find(x => x.id === selected);
    if (!await ask(`Xác nhận xóa TOÀN BỘ dữ liệu sử dụng của "${c.name}" trên server và tất cả thiết bị?`)) return;
    const r = await api("/parent/children/" + selected + "/erase", {});
    notify(`Đã xóa toàn bộ dữ liệu của ${c.name} và gửi lệnh tới ${r.devices_notified} thiết bị.`);
    await refresh();
  });

const DAYS = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"];
const CATEGORIES = {
  education: ["Học tập", "Trang trường học, học trực tuyến, từ điển"],
  entertainment: ["Giải trí", "Phim, nhạc, truyện, video"],
  social: ["Mạng xã hội", "TikTok, Facebook, Discord..."],
  games: ["Trò chơi", "Trang chơi game và tải game"],
  uncategorized: ["Trang chưa phân loại", "Trang chưa có trong danh sách của ứng dụng"],
  adult: ["Không phù hợp lứa tuổi", "Nội dung người lớn, bạo lực"],
};
const LISTS = {
  blocked_domains: { title: "Trang web luôn chặn", hint: "vd: tiktok.com", kind: "domain", verb: ["Chặn thêm trang", "Bỏ chặn trang"] },
  allowed_domains: { title: "Trang web luôn cho phép", hint: "vd: hocmai.vn", kind: "domain", ok: true, verb: ["Cho phép thêm trang", "Bỏ cho phép trang"] },
  blocked_apps: { title: "Ứng dụng luôn chặn", hint: "vd: roblox.exe", kind: "app", verb: ["Chặn thêm ứng dụng", "Bỏ chặn ứng dụng"] },
  allowed_apps: { title: "Ứng dụng luôn cho phép", hint: "vd: winword.exe", kind: "app", ok: true, verb: ["Cho phép thêm ứng dụng", "Bỏ cho phép ứng dụng"] },
};
let lists = {}, dirty = false, usedApps = [], usedDomains = [];

function duration(minutes) {
  const h = Math.floor(minutes / 60), m = minutes % 60;
  return [h ? h + " giờ" : "", m || !h ? m + " phút" : ""].filter(Boolean).join(" ");
}

function clock(slot) {
  return Math.floor(slot / 2) + ":" + (slot % 2 ? "30" : "00");
}

// "000111..." -> "7:00–21:00"
function slotsText(row) {
  const text = Array.isArray(row) ? row.join("") : row;
  if (!text.includes("0")) return "cả ngày";
  if (!text.includes("1")) return "không được dùng";
  return [...text.matchAll(/1+/g)].map(m => clock(m.index) + "–" + clock(m.index + m[0].length)).join(", ");
}

const itemName = x => (typeof x === "string" ? x : x.label || x.name);
const itemKey = x => (typeof x === "string" ? x : x.name).toLowerCase();

function setDirty(value) {
  dirty = value;
  $("dirty").textContent = value ? "Có thay đổi chưa lưu" : "";
  $("save-policy").disabled = $("undo-policy").disabled = !value;
}

async function confirmDiscard() {
  return !dirty || ask("Quy tắc đang sửa chưa được lưu và sẽ bị bỏ. Tiếp tục?");
}

function setPolicy(p) {
  policy = p;
  slots = p.slots.map(r => r.split(""));
  lists = Object.fromEntries(Object.keys(LISTS).map(k => [k, [...p[k]]]));
  const f = $("policy-form");
  for (const box of f.querySelectorAll("[data-quota]")) setQuota(box, p[box.dataset.quota]);
  for (const key of ["safesearch", "block_doh"]) f.elements[key].checked = p[key];
  f.elements.reason.value = "";
  $("current-reason").textContent = "Trẻ đang đọc: “" + p.reason + "”";
  drawSchedule();
  drawCategories(p.category_actions);
  drawLists();
  setDirty(false);
}

function setQuota(box, minutes) {
  box.querySelector("[data-part=h]").value = Math.floor(minutes / 60);
  box.querySelector("[data-part=m]").value = minutes % 60;
}

function drawSchedule() {
  const writable = canWrite();
  const head = txt("div", "", "schedule-row schedule-head");
  head.append(txt("span", ""), ...Array.from({ length: 24 }, (_, h) => txt("span", h + "h")));
  $("schedule").replaceChildren(
    head,
    ...slots.map((row, i) => {
      const wrap = txt("div", "", "schedule-row");
      wrap.append(txt("span", DAYS[i]));
      row.forEach((s, j) => {
        const b = txt("button", "");
        b.type = "button";
        b.disabled = !writable;
        b.dataset.day = i;
        b.dataset.slot = j;
        b.title = DAYS[i] + ", " + clock(j) + "–" + clock(j + 1);
        b.setAttribute("aria-label", b.title);
        b.setAttribute("aria-pressed", s === "1");
        wrap.append(b);
      });
      wrap.append(txt("span", slotsText(row), "sum"));
      return wrap;
    })
  );
}

function paint(cell, value) {
  const { day, slot } = cell.dataset;
  if (slots[day][slot] === value) return;
  slots[day][slot] = value;
  cell.setAttribute("aria-pressed", value === "1");
  cell.parentNode.lastChild.textContent = slotsText(slots[day]);
  setDirty(true);
}

// Chuột: bấm rồi kéo để tô nhiều ô. Cảm ứng và bàn phím: chạm hoặc nhấn từng ô.
let painting = null, mouseUsed = false;
const cellOf = ev => ev.target.closest("button[data-slot]:not(:disabled)");
$("schedule").addEventListener("pointerdown", ev => {
  const cell = cellOf(ev);
  mouseUsed = Boolean(cell) && ev.pointerType === "mouse";
  if (!mouseUsed || ev.button !== 0) return;
  painting = slots[cell.dataset.day][cell.dataset.slot] === "1" ? "0" : "1";
  paint(cell, painting);
});
$("schedule").addEventListener("pointerover", ev => {
  const cell = cellOf(ev);
  if (painting !== null && cell) paint(cell, painting);
});
document.addEventListener("pointerup", () => (painting = null));
$("schedule").addEventListener("click", ev => {
  const cell = cellOf(ev);
  if (cell && (!mouseUsed || ev.detail === 0)) paint(cell, slots[cell.dataset.day][cell.dataset.slot] === "1" ? "0" : "1");
  mouseUsed = false;
});

function setRange(from, to) {
  for (const day of $("range-days").value) slots[day] = slots[day].map((_, j) => (j >= from && j < to ? "1" : "0"));
  drawSchedule();
  setDirty(true);
}
for (let j = 0; j <= 48; j++) {
  for (const id of ["range-from", "range-to"]) {
    if ((id === "range-from" && j === 48) || (id === "range-to" && j === 0)) continue;
    const o = txt("option", clock(j));
    o.value = j;
    $(id).append(o);
  }
}
$("range-from").value = 14;
$("range-to").value = 42;
$("range-apply").onclick = () =>
  act(() => {
    const from = Number($("range-from").value), to = Number($("range-to").value);
    if (from >= to) throw new Error("Giờ kết thúc phải sau giờ bắt đầu.");
    setRange(from, to);
  });
$("range-all").onclick = () => setRange(0, 48);

function drawCategories(actions) {
  $("categories").replaceChildren(
    ...Object.entries(CATEGORIES).map(([k, [name, about]]) => {
      const card = txt("div", "", "category");
      card.append(txt("strong", name), txt("small", about));
      if (k === "adult") {
        card.append(txt("div", "Luôn chặn", "locked"));
        return card;
      }
      const seg = txt("div", "", "segment");
      seg.setAttribute("role", "radiogroup");
      seg.setAttribute("aria-label", name);
      for (const [value, label] of [["allow", "Cho phép"], ["block", "Chặn"]]) {
        const l = document.createElement("label"), input = document.createElement("input");
        input.type = "radio";
        input.name = "category_" + k;
        input.value = value;
        input.checked = (actions[k] || "allow") === value;
        l.append(input, txt("span", label));
        seg.append(l);
      }
      card.append(seg);
      return card;
    })
  );
}

// Nhận cả đường dẫn dán từ trình duyệt; với ứng dụng thì tự thêm đuôi .exe
function cleanItem(kind, text) {
  let v = text.trim().toLowerCase();
  if (!v) return "";
  if (kind === "app") {
    v = v.split(/[\\/]/).pop();
    if (/[:*?"<>|]/.test(v)) throw new Error("Tên ứng dụng không hợp lệ: " + text);
    return v.endsWith(".exe") ? v : v + ".exe";
  }
  v = v.replace(/^[a-z]+:\/\//, "").split(/[/?#:]/)[0].replace(/^www\./, "").replace(/\.$/, "");
  if (!/^[a-z0-9-]+(\.[a-z0-9-]+)+$/.test(v)) throw new Error("Tên trang web chưa đúng: " + text + ". Ví dụ đúng: tiktok.com");
  return v;
}

function addItem(key, item) {
  const opposite = (key.startsWith("blocked") ? "allowed" : "blocked") + key.slice(7);
  if (lists[key].length >= 200) throw new Error("Danh sách tối đa 200 mục.");
  lists[key] = [...lists[key].filter(x => itemKey(x) !== itemKey(item)), item];
  lists[opposite] = lists[opposite].filter(x => itemKey(x) !== itemKey(item));
  drawLists();
  setDirty(true);
}

async function addFile(key, file) {
  if (!file) return;
  if (file.size > 500 * 1024 * 1024) throw new Error("Tệp quá lớn (trên 500 MB). Hãy thêm bằng tên.");
  notify("Đang đọc tệp...");
  const hash = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
  const sha256 = [...new Uint8Array(hash)].map(b => b.toString(16).padStart(2, "0")).join("");
  const name = cleanItem("app", file.name);
  addItem(key, { name, sha256, label: file.name.replace(/\.exe$/i, "") });
  notify("Đã thêm " + file.name + ". Nhớ bấm Lưu quy tắc.");
}

function drawLists() {
  const writable = canWrite();
  $("lists").replaceChildren(
    ...Object.entries(LISTS).map(([key, cfg]) => {
      const box = txt("div", "", "list");
      box.dataset.list = key;
      const items = txt("div", "", "items");
      for (const x of lists[key]) {
        const tag = txt("span", itemName(x), "tag" + (cfg.ok ? " ok" : ""));
        if (x.sha256) {
          tag.append(txt("small", "✓ nhận ra khi đổi tên"));
          tag.title = x.name + "\nSHA-256: " + x.sha256;
        }
        if (writable) {
          const del = txt("button", "×");
          del.type = "button";
          del.setAttribute("aria-label", "Bỏ " + itemName(x));
          del.onclick = () => {
            lists[key] = lists[key].filter(y => y !== x);
            drawLists();
            setDirty(true);
          };
          tag.append(del);
        }
        items.append(tag);
      }
      if (!lists[key].length) items.append(txt("span", "Chưa có mục nào.", "empty"));
      box.append(txt("strong", cfg.title));
      if (!writable) {
        box.append(items);
        return box;
      }
      const adder = txt("div", "", "adder"), input = document.createElement("input");
      input.placeholder = cfg.hint;
      input.setAttribute("aria-label", cfg.title);
      const add = () => {
        const v = cleanItem(cfg.kind, input.value);
        if (v) addItem(key, v);
        document.querySelector(`[data-list=${key}] .adder input`).focus();
      };
      input.onkeydown = ev => {
        if (ev.key === "Enter") {
          ev.preventDefault();
          act(add);
        }
      };
      adder.append(input, button("Thêm", add));
      box.append(adder, items);

      const extra = txt("div", "", "extra");
      const recent = (cfg.kind === "app" ? usedApps : usedDomains)
        .filter(n => !lists[key].some(x => itemKey(x) === n)).slice(0, 5);
      if (recent.length) {
        const chips = txt("div", "", "chips");
        chips.append(...recent.map(n => button("+ " + n, () => addItem(key, n))));
        extra.append(txt("span", "Trẻ đã dùng trong 7 ngày qua:"), chips);
      }
      if (key === "blocked_apps") {
        const pick = txt("label", "Chọn tệp .exe", "filepick"), file = document.createElement("input");
        file.type = "file";
        file.accept = ".exe";
        file.onchange = () => act(() => addFile(key, file.files[0]));
        pick.append(file);
        const line = txt("p", "", "hint");
        line.append(pick, " để vẫn chặn được khi trẻ đổi tên tệp. Tệp không bị gửi đi.");
        extra.append(line);
      }
      box.append(extra);
      return box;
    })
  );
}

for (const box of $("policy-form").querySelectorAll("[data-quota]")) {
  box.querySelector(".quick").append(
    ...[30, 60, 90, 120, 180].map(m =>
      button(duration(m), () => {
        setQuota(box, m);
        setDirty(true);
      })
    )
  );
}
for (const type of ["input", "change"]) {
  $("policy-form").addEventListener(type, ev => {
    if (!ev.target.closest(".range, .adder, .filepick")) setDirty(true);
  });
}
$("undo-policy").onclick = () => setPolicy(policy);

form("policy-form", async f => {
  if (!canWrite()) return;
  for (const [key, cfg] of Object.entries(LISTS)) {   // chữ đã gõ mà quên bấm Thêm
    const input = document.querySelector(`[data-list=${key}] .adder input`);
    const v = cleanItem(cfg.kind, input.value);
    if (v) addItem(key, v);
  }
  const reason = f.elements.reason.value.trim();
  if (!reason) {
    f.elements.reason.focus();
    throw new Error("Hãy ghi lý do để trẻ hiểu vì sao quy tắc thay đổi.");
  }
  const b = { reason, slots: slots.map(r => r.join("")), category_actions: { ...policy.category_actions }, ...lists };
  for (const box of f.querySelectorAll("[data-quota]")) {
    const total = Number(box.querySelector("[data-part=h]").value) * 60 + Number(box.querySelector("[data-part=m]").value);
    if (!Number.isInteger(total) || total < 0 || total > 1440) throw new Error("Thời gian mỗi ngày phải từ 0 phút đến 24 giờ.");
    b[box.dataset.quota] = total;
  }
  for (const k of ["safesearch", "block_doh"]) b[k] = f.elements[k].checked;
  for (const k of Object.keys(CATEGORIES)) {
    const checked = f.querySelector(`input[name=category_${k}]:checked`);
    if (checked) b.category_actions[k] = checked.value;
  }
  await api("/parent/children/" + selected + "/policy", b);
  setDirty(false);
  await refresh();
  notify("Đã lưu quy tắc. Máy của trẻ cập nhật sau khoảng 10 giây.");
});

function renderMetric(id, data, key, unit) {
  const max = Math.max(1, ...data.map(x => x[key]));
  $(id).replaceChildren();
  for (const x of data) {
    const row = txt("div", "", "metric");
    row.append(txt("span", x.subject || "(không có tên)"), txt("strong", Math.round(x[key]) + unit));
    const bar = txt("progress", "", "bar");
    bar.max = max;
    bar.value = x[key];
    $(id).append(row, bar);
  }
  if (!data.length) $(id).append(txt("p", "Chưa có dữ liệu.", "empty"));
}

const REQUEST_STATES = { pending: "Đang chờ", approved: "Đã đồng ý", denied: "Đã từ chối", expired: "Đã hết hạn vì qua ngày mới" };

const AUDIT_ACTIONS = {
  create_child: "Tạo hồ sơ trẻ",
  create_pairing: "Tạo mã ghép thiết bị",
  enroll: "Ghép thiết bị mới",
  policy: "Đổi quy tắc sử dụng",
  lock: "Khóa thiết bị",
  unlock: "Mở khóa thiết bị",
  add_time: "Cộng thêm 15 phút",
  erase: "Xóa dữ liệu thiết bị",
  erase_child: "Xóa toàn bộ dữ liệu của trẻ",
  revoke: "Thu hồi thiết bị",
  uninstall: "Gỡ OpenGuard Kids khỏi máy của trẻ",
  clock_skew: "Đồng hồ trên máy của trẻ bị lệch",
};

const DEVICE_ACTIONS = ["create_child", "create_pairing", "enroll", "lock", "unlock", "add_time", "erase", "erase_child", "revoke", "uninstall", "clock_skew"];
let historyItems = [], historyShown = 10;

function changeLine(before, label, after) {
  const li = txt("li", label + ": ");
  li.append(txt("span", before, "old"), " → ", txt("strong", after));
  return li;
}

function policyChanges(o, n) {
  const lines = [];
  for (const [k, label] of [["weekday_minutes", "Ngày thường"], ["weekend_minutes", "Cuối tuần"]]) {
    if (o[k] !== n[k]) lines.push(changeLine(duration(o[k]), label, duration(n[k])));
  }
  const groups = new Map();   // gộp các ngày đổi giống nhau
  n.slots.forEach((row, i) => {
    if (row === o.slots[i]) return;
    const key = o.slots[i] + row;
    if (!groups.has(key)) groups.set(key, { days: [], old: o.slots[i], new: row });
    groups.get(key).days.push(DAYS[i]);
  });
  for (const g of groups.values()) {
    lines.push(changeLine(slotsText(g.old), "Khung giờ " + (g.days.length === 7 ? "mọi ngày" : g.days.join(", ")), slotsText(g.new)));
  }
  const state = v => (v === "block" ? "Chặn" : "Cho phép");
  for (const [k, [name]] of Object.entries(CATEGORIES)) {
    const a = o.category_actions[k] || "allow", b = n.category_actions[k] || "allow";
    if (a !== b) lines.push(changeLine(state(a), name, state(b)));
  }
  for (const [k, cfg] of Object.entries(LISTS)) {
    const before = o[k].map(itemKey), after = n[k].map(itemKey);
    const added = n[k].filter(x => !before.includes(itemKey(x))), removed = o[k].filter(x => !after.includes(itemKey(x)));
    if (added.length) lines.push(txt("li", cfg.verb[0] + ": " + added.map(itemName).join(", ")));
    if (removed.length) lines.push(txt("li", cfg.verb[1] + ": " + removed.map(itemName).join(", ")));
  }
  for (const [k, label] of [["safesearch", "Tìm kiếm an toàn"], ["block_doh", "Chống vượt bộ lọc"]]) {
    if (o[k] !== n[k]) lines.push(changeLine(o[k] ? "Bật" : "Tắt", label, n[k] ? "Bật" : "Tắt"));
  }
  if (o.reason !== n.reason) {
    const li = txt("li", "Lý do: “" + n.reason + "” ");
    li.append(txt("span", "(trước đó: “" + o.reason + "”)", "old"));
    lines.push(li);
  }
  return lines;
}

function historyItem(a) {
  const o = a.old || {}, n = a.new || {}, lines = [];
  let title = AUDIT_ACTIONS[a.action] || a.action;
  if (a.action === "policy") lines.push(...policyChanges(o, n));
  if (a.action === "respond") {
    title = n.type === "wrong_block"
      ? (n.approved ? "Mở chặn " : "Vẫn chặn ") + (n.subject || "mục trẻ báo") + " theo yêu cầu của trẻ"
      : (n.approved ? "Đồng ý" : "Từ chối") + " cho trẻ thêm 15 phút";
    if (n.response) lines.push(txt("li", "Lý do: “" + n.response + "”"));
  }
  if (a.action === "clock_skew") {
    lines.push(txt("li", (n.seconds < 0 ? "Chậm " : "Nhanh ") + duration(Math.round(Math.abs(n.seconds) / 60))
      + " so với giờ server. Hạn mức của trẻ không thay đổi."));
  }
  if (a.action === "create_child" && n.name) title += ": " + n.name;
  const row = txt("div", "", "item history"), body = txt("div", "");
  body.append(txt("strong", title));
  if (lines.length) {
    const ul = document.createElement("ul");
    ul.append(...lines);
    body.append(ul);
  }
  body.append(txt("p", [who(a.actor), "IP " + a.ip, n.version ? "phiên bản " + n.version : "",
    n.device_id ? "thiết bị " + n.device_id.slice(0, 8) : ""].filter(Boolean).join(" · "), "meta"));
  row.append(txt("time", when(a.ts)), body);
  return row;
}

function drawHistory() {
  const filter = $("audit-filter").value;
  const items = historyItems.filter(a => !filter || (filter === "device" ? DEVICE_ACTIONS.includes(a.action) : a.action === filter));
  $("audit").replaceChildren(...items.slice(0, historyShown).map(historyItem));
  if (!items.length) $("audit").append(txt("p", "Chưa có thay đổi nào.", "empty"));
  if (items.length > historyShown) {
    $("audit").append(button("Xem thêm (" + (items.length - historyShown) + ")", () => { historyShown += 20; drawHistory(); }, "secondary"));
  }
}
$("audit-filter").onchange = () => { historyShown = 10; drawHistory(); };

function renderChart(id, data, label) {
  const max = Math.max(1, ...data.map(x => x.seconds));
  $(id).replaceChildren(
    ...data.map(x => {
      const minutes = Math.round(x.seconds / 60);
      const col = txt("div", "", "chart-col");
      const bar = txt("div", "", "chart-bar");
      bar.style.height = Math.round((x.seconds / max) * 100) + "%";
      const area = txt("div", "", "chart-area");
      area.append(bar);
      col.append(txt("strong", String(minutes)), area, txt("span", label(x)));
      col.title = label(x) + ": " + minutes + " phút";
      return col;
    })
  );
}

function shortDate(iso) {
  const [, m, d] = iso.split("-");
  return Number(d) + "/" + Number(m);
}

function when(ts) {
  const d = new Date(ts * 1000), day = x => new Date(x.getFullYear(), x.getMonth(), x.getDate());
  const ago = Math.round((day(new Date()) - day(d)) / 86400000);
  const time = d.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
  return time + " " + (ago === 0 ? "hôm nay" : ago === 1 ? "hôm qua" : "ngày " + d.getDate() + "/" + (d.getMonth() + 1));
}

function requestItem(x, canAnswer) {
  const moreTime = ["more_time", "extra_time"].includes(x.type);
  const subject = x.subject || "";
  const n = txt("div", "", "item");
  n.append(txt("strong", moreTime ? "Xin thêm 15 phút" : "Báo chặn nhầm" + (subject ? ": " + subject : "")));
  const result = moreTime || !subject
    ? REQUEST_STATES[x.state]
    : { approved: "Đã mở chặn", denied: "Vẫn chặn" }[x.state] || REQUEST_STATES[x.state];
  n.append(txt("p", "Gửi lúc " + when(x.ts) + (x.state === "pending" ? "" : " · " + result)));
  if (x.response) n.append(txt("p", "Lý do: " + x.response));
  if (!canAnswer) return n;

  const labels = moreTime || !subject ? ["Đồng ý", "Từ chối"] : ["Mở chặn", "Vẫn chặn"];
  const a = txt("div", "", "actions");
  [true, false].forEach((v, i) =>
    a.append(
      button(
        labels[i],
        async () => {
          if (v && subject && !(await confirmDiscard())) return;
          const response = await ask("Lý do (trẻ được xem, có thể để trống):", true);
          if (response === null) return;
          await api("/parent/requests/" + x.id + "/respond", { approved: v, response });
          await refresh();
          notify(
            !v ? "Đã trả lời trẻ."
              : moreTime ? "Đã cộng thêm 15 phút."
              : subject ? "Đã mở chặn " + subject + ". Máy của trẻ cập nhật sau khoảng 10 giây."
              : "Đã trả lời trẻ."
          );
        },
        v ? "" : "secondary"
      )
    )
  );
  n.append(a);
  return n;
}

async function reports() {
  if (!selected) return;
  const base = "/parent/children/" + selected;
  const [daily, week, history] = await Promise.all([
    api(base + "/report?days=1"),
    api(base + "/report?days=7"),
    api(base + "/audit"),
  ]);
  const r = $("period").value === "1" ? daily : week;
  $("blocked-count").textContent = daily.blocked;
  $("pending-count").textContent = week.requests.filter(x => x.state === "pending").length;
  renderChart("usage-day", daily.usage_by_day, x => shortDate(x.date));
  renderChart("usage-week", daily.usage_by_week, x => "Từ " + shortDate(x.week_start));
  renderMetric("apps", r.apps.map(x => ({ ...x, seconds: x.seconds / 60 })), "seconds", " phút");
  renderMetric("domains", r.domains, "count", " lượt");

  const writable = canWrite();
  const waiting = week.requests.filter(x => x.state === "pending");
  const done = week.requests.filter(x => x.state !== "pending");
  $("requests").replaceChildren(...waiting.map(x => requestItem(x, writable)));
  if (!waiting.length) $("requests").append(txt("p", "Không có yêu cầu nào đang chờ.", "empty"));
  if (done.length) {
    const old = document.createElement("details");
    old.append(txt("summary", "Đã xử lý trong 7 ngày qua (" + done.length + ")"), ...done.map(x => requestItem(x, false)));
    $("requests").append(old);
  }

  historyItems = history;
  const saved = history.find(a => a.action === "policy");
  $("version").textContent = saved ? "Cập nhật lần cuối: " + when(saved.ts)
    : policy.version === 1 ? "Đang dùng quy tắc mặc định" : "";
  drawHistory();

  usedApps = week.apps.map(x => x.subject);
  usedDomains = week.domains.map(x => x.subject);
  if (!dirty) drawLists();
}

$("period").onchange = () => act(reports);

// ----- Xuất báo cáo 7 ngày -----
function printTable(title, head, lines) {
  const section = document.createElement("section"), table = document.createElement("table");
  section.append(txt("h2", title));
  if (!lines.length) {
    section.append(txt("p", "Chưa có dữ liệu."));
    return section;
  }
  for (const [tag, cells] of [["th", head], ...lines.map(x => ["td", x])]) {
    const row = document.createElement("tr");
    row.append(...cells.map(x => txt(tag, x)));
    table.append(row);
  }
  section.append(table);
  return section;
}

// Trình duyệt tạo tệp PDF qua hộp thoại in, nên server không cần thêm thư viện
$("export-pdf").onclick = () => act(async () => {
  const r = await api("/parent/children/" + selected + "/report?days=7");
  const days = r.usage_by_day, minutes = s => Math.round(s / 60) + " phút";
  const first = shortDate(days[0].date), last = shortDate(days[days.length - 1].date);
  $("print-report").replaceChildren(
    txt("h1", "Báo cáo sử dụng máy tính trong tuần"),
    txt("p", "Trẻ: " + children.find(c => c.id === selected).name + " · Từ " + first + " đến " + last),
    txt("p", "Tổng thời gian dùng máy: " + minutes(days.reduce((sum, d) => sum + d.seconds, 0)) + " · Số lần bị chặn: " + r.blocked),
    printTable("Thời gian dùng máy theo ngày", ["Ngày", "Thời gian"], days.map(d => [shortDate(d.date), minutes(d.seconds)])),
    printTable("Ứng dụng dùng nhiều nhất", ["Ứng dụng", "Thời gian"], r.apps.map(a => [a.subject, minutes(a.seconds)])),
    printTable("Tên miền truy cập nhiều nhất", ["Tên miền", "Số lượt"], r.domains.map(d => [d.subject, d.count + " lượt"])),
    txt("p", "OpenGuard Kids. Chỉ ghi tên ứng dụng và tên miền, không ghi nội dung trẻ xem.")
  );
  notify("Trong hộp thoại in, chọn máy in “Lưu dưới dạng PDF” (Save as PDF) rồi bấm Lưu.");
  const title = document.title;
  document.title = "OpenGuardKids_bao_cao_tuan_" + days[days.length - 1].date;  // tên tệp PDF gợi ý
  window.addEventListener("afterprint", () => { document.title = title; }, { once: true });
  window.print();
});

$("export-csv").onclick = () => act(async () => {
  const r = await fetch("/parent/children/" + selected + "/report.csv");
  if (!r.ok) throw new Error("Không tải được báo cáo. Hãy đăng nhập lại rồi thử lần nữa.");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(await r.blob());
  link.download = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition"))[1];
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  notify("Đã tải báo cáo CSV. Mở được bằng Excel.");
});

(async () => {
  try {
    loggedIn(await api("/auth/me"));
    await refresh();
  } catch {
    loggedOut();
  }
})();