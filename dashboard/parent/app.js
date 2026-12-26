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
  $("save-policy").hidden = !writable;
  const f = $("policy-form");
  for (const el of f.elements) {
    if (el.id !== "save-policy") el.disabled = !writable;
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
  $("greeting").textContent = "Xin chào, " + who(user.username) + roleLabel;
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
                if (["erase", "revoke"].includes(op) && !confirm("Xác nhận " + label + "?")) return;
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

  setPolicy(c.policy);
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
    if (!confirm(`Xác nhận xóa TOÀN BỘ dữ liệu sử dụng của "${c.name}" trên server và tất cả thiết bị?`)) return;
    const r = await api("/parent/children/" + selected + "/erase", {});
    notify(`Đã xóa toàn bộ dữ liệu của ${c.name} và gửi lệnh tới ${r.devices_notified} thiết bị.`);
    await refresh();
  });

function setPolicy(p) {
  policy = p;
  slots = p.slots.map(r => r.split(""));
  const f = $("policy-form");
  const writable = canWrite();
  $("version").textContent = "Phiên bản " + p.version;

  for (const key of ["weekday_minutes", "weekend_minutes", "reason"]) {
    f.elements[key].value = p[key];
  }
  for (const key of ["blocked_domains", "allowed_domains", "blocked_apps", "allowed_apps"]) {
    f.elements[key].value = p[key]
      .map(x => (typeof x === "string" ? x : JSON.stringify(x)))
      .join("\n");
  }
  for (const key of ["safesearch", "block_doh"]) {
    f.elements[key].checked = p[key];
  }

  $("schedule").replaceChildren(
    ...slots.map((row, i) => {
      const wrap = txt("div", "", "schedule-row");
      wrap.append(txt("span", ["T2", "T3", "T4", "T5", "T6", "T7", "CN"][i]));
      row.forEach((s, j) => {
        const b = txt("button", "");
        b.type = "button";
        b.disabled = !writable;
        b.title = String(Math.floor(j / 2)).padStart(2, "0") + ":" + (j % 2 ? "30" : "00");
        b.setAttribute(
          "aria-label",
          ["T2", "T3", "T4", "T5", "T6", "T7", "CN"][i] + " " + b.title
        );
        b.setAttribute("aria-pressed", s === "1");
        if (writable) {
          b.onclick = () => {
            slots[i][j] = slots[i][j] === "1" ? "0" : "1";
            b.setAttribute("aria-pressed", slots[i][j] === "1");
          };
        }
        wrap.append(b);
      });
      return wrap;
    })
  );

  const names = {
    education: "Học tập",
    entertainment: "Giải trí",
    social: "Mạng xã hội",
    games: "Trò chơi",
    adult: "Nội dung người lớn",
    uncategorized: "Chưa phân loại",
  };
  $("categories").replaceChildren(
    ...Object.keys(names).map(k => {
      const l = txt("label", names[k]);
      const s = document.createElement("select");
      s.name = "category_" + k;
      for (const v of ["allow", "block"]) {
        const o = txt("option", v === "allow" ? "Cho phép" : "Chặn");
        o.value = v;
        s.append(o);
      }
      s.value = p.category_actions[k] || "allow";
      s.disabled = !writable || k === "adult";
      l.append(s);
      return l;
    })
  );
}

form("policy-form", async f => {
  if (!canWrite()) return;
  const b = {
    weekday_minutes: Number(f.elements.weekday_minutes.value),
    weekend_minutes: Number(f.elements.weekend_minutes.value),
    reason: f.elements.reason.value,
    slots: slots.map(r => r.join("")),
    category_actions: {},
  };
  for (const k of ["safesearch", "block_doh"]) b[k] = f.elements[k].checked;
  for (const k of ["blocked_domains", "allowed_domains", "blocked_apps", "allowed_apps"]) {
    b[k] = f.elements[k].value
      .split("\n")
      .map(x => x.trim())
      .filter(Boolean)
      .map(x => (k.endsWith("apps") && x.startsWith("{") ? JSON.parse(x) : x));
  }
  for (const s of f.querySelectorAll("select[name^=category_]")) {
    b.category_actions[s.name.slice("category_".length)] = s.value;
  }
  await api("/parent/children/" + selected + "/policy", b);
  notify("Đã lưu phiên bản quy tắc mới.");
  await refresh();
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

const REQUEST_STATES = { pending: "Đang chờ", approved: "Đã đồng ý", denied: "Đã từ chối" };

const AUDIT_ACTIONS = {
  create_child: "Tạo hồ sơ trẻ",
  create_pairing: "Tạo mã ghép thiết bị",
  enroll: "Ghép thiết bị mới",
  policy: "Cập nhật quy tắc sử dụng",
  lock: "Khóa thiết bị",
  unlock: "Mở khóa thiết bị",
  add_time: "Cộng thêm 15 phút",
  erase: "Xóa dữ liệu thiết bị",
  erase_child: "Xóa toàn bộ dữ liệu của trẻ",
  revoke: "Thu hồi thiết bị",
  respond: "Phản hồi yêu cầu của trẻ",
};

const POLICY_LABELS = {
  version: "Phiên bản",
  weekday_minutes: "Phút / ngày thường",
  weekend_minutes: "Phút / cuối tuần",
  reason: "Lý do thay đổi",
  safesearch: "SafeSearch",
  block_doh: "Chặn DoH",
  slots: "Khung giờ 7×48",
  category_actions: "Nhóm tên miền",
  blocked_domains: "Tên miền chặn",
  allowed_domains: "Tên miền cho phép",
  blocked_apps: "Ứng dụng chặn",
  allowed_apps: "Ứng dụng cho phép",
};

const DETAIL_LABELS = { name: "Tên", device_id: "Mã thiết bị", devices: "Số thiết bị" };

function fmtVal(v) {
  if (v === true) return "Bật";
  if (v === false) return "Tắt";
  if (v === null || v === undefined || v === "") return "(trống)";
  if (Array.isArray(v)) {
    return v.length
      ? v.map(x => (typeof x === "string" ? x : x.label || x.name || JSON.stringify(x))).join(", ")
      : "(trống)";
  }
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

function buildAuditDetails(a) {
  const wrap = document.createElement("div");
  // Server đã trả old/new ở dạng đối tượng, không phải chuỗi JSON
  const oldObj = a.old, newObj = a.new;

  if (a.action === "policy" && oldObj && newObj) {
    const changes = [];
    for (const [k, label] of Object.entries(POLICY_LABELS)) {
      const ov = JSON.stringify(oldObj[k]);
      const nv = JSON.stringify(newObj[k]);
      if (ov !== nv) {
        if (k === "slots") {
          changes.push(`${label}: đã cập nhật lịch`);
        } else if (k === "category_actions") {
          const catNames = {
            education: "Học tập", entertainment: "Giải trí", social: "Mạng xã hội",
            games: "Trò chơi", adult: "Nội dung người lớn", uncategorized: "Chưa phân loại",
          };
          const sub = Object.keys(catNames)
            .filter(c => oldObj[k]?.[c] !== newObj[k]?.[c])
            .map(
              c =>
                `${catNames[c]} (${oldObj[k]?.[c] === "allow" ? "Cho phép" : "Chặn"} → ${
                  newObj[k]?.[c] === "allow" ? "Cho phép" : "Chặn"
                })`
            );
          if (sub.length) changes.push(`${label}: ${sub.join("; ")}`);
        } else {
          changes.push(`${label}: ${fmtVal(oldObj[k])} → ${fmtVal(newObj[k])}`);
        }
      }
    }
    if (!changes.length) {
      wrap.append(txt("p", "Không có thay đổi giá trị."));
    } else {
      for (const line of changes) wrap.append(txt("p", "• " + line));
    }
    return wrap;
  }

  if (a.action === "respond" && newObj) {
    wrap.append(txt("p", `• Kết quả: ${newObj.approved ? "Đồng ý" : "Từ chối"}`));
    wrap.append(txt("p", `• Phản hồi: ${newObj.response || "(trống)"}`));
    return wrap;
  }
  if (newObj && typeof newObj === "object") {
    for (const [k, v] of Object.entries(newObj)) {
      wrap.append(txt("p", `• ${DETAIL_LABELS[k] || k}: ${fmtVal(v)}`));
    }
    return wrap;
  }
  wrap.append(txt("p", "Đã ghi nhận."));
  return wrap;
}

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
  renderMetric("apps", r.apps, "seconds", " giây");
  renderMetric("domains", r.domains, "count", " lượt");

  const writable = canWrite();
  $("requests").replaceChildren(
    ...week.requests.map(x => {
      const n = txt("div", "", "item");
      n.append(
        txt("strong", ["more_time", "extra_time"].includes(x.type) ? "Xin thêm 15 phút" : "Báo chặn nhầm"),
        txt("p", (x.subject ? x.subject + " · " : "") + (REQUEST_STATES[x.state] || x.state) + (x.response ? " · " + x.response : ""))
      );
      if (writable && x.state === "pending") {
        const a = txt("div", "", "actions");
        for (const v of [true, false]) {
          a.append(
            button(
              v ? "Đồng ý" : "Từ chối",
              async () => {
                const response = prompt("Lý do " + (v ? "đồng ý" : "từ chối") + " (trẻ được xem, có thể để trống):", "");
                if (response === null) return;
                await api("/parent/requests/" + x.id + "/respond", { approved: v, response });
                await reports();
              },
              v ? "" : "secondary"
            )
          );
        }
        n.append(a);
      }
      return n;
    })
  );
  if (!week.requests.length) $("requests").append(txt("p", "Chưa có yêu cầu.", "empty"));

  $("audit").replaceChildren(
    ...history.map(a => {
      const n = txt("div", "", "item");
      const label = AUDIT_ACTIONS[a.action] || a.action;
      n.append(
        txt("strong", who(a.actor) + " · " + label),
        txt("p", new Date(a.ts * 1000).toLocaleString("vi-VN") + " · IP: " + a.ip)
      );
      const d = document.createElement("details");
      d.append(txt("summary", "Chi tiết thay đổi"), buildAuditDetails(a));
      n.append(d);
      return n;
    })
  );
  if (!history.length) $("audit").append(txt("p", "Chưa có thay đổi nào.", "empty"));
}

$("period").onchange = () => act(reports);

(async () => {
  try {
    loggedIn(await api("/auth/me"));
    await refresh();
  } catch {
    loggedOut();
  }
})();