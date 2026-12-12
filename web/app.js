"use strict";
// No framework, no external requests. All text comes from /api/lang/<code>.
let text = {}, csrf = "", session = {}, timer = null;

const $ = (id) => document.getElementById(id);
const t = (key, params = {}) =>
  Object.entries(params).reduce((s, [k, v]) => s.split(`{${k}}`).join(String(v)), text[key] || key);

// h("div", {class: "x", onclick: fn}, child, ...) - strings are inserted as text, never as HTML.
function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name in node && name !== "list") node[name] = value;
    else node.setAttribute(name, value);
  }
  node.append(...children.flat().filter((c) => c !== null && c !== false && c !== undefined));
  return node;
}

async function api(path, body) {
  const options = body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
    body: JSON.stringify(body),
  };
  const response = await fetch(path, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = data.error || { key: "err.internal", params: { message: response.status } };
    if (error.key === "err.login_required") boot();
    throw new Error(t(error.key, error.params));
  }
  return data;
}

const input = (props = {}) => h("input", { autocomplete: "off", spellcheck: false, ...props });
const field = (key, control, hint) =>
  h("label", {}, t(key), control, hint ? h("div", { class: "muted" }, t(hint)) : null);
const checkbox = (key, checked = false, disabled = false) => {
  const box = input({ type: "checkbox", checked, disabled });
  return [box, h("label", { class: "check" }, box, t(key))];
};
const button = (key, onclick, kind = "") => h("button", { type: "button", class: kind, onclick }, t(key));
const card = (title, ...children) => h("div", { class: "card" }, title ? h("h2", {}, t(title)) : null, ...children);

// Line icons, drawn as DOM nodes so the strict content security policy stays as it is.
const ICONS = {
  cloudflared: "M17.5 19H7a5 5 0 1 1 .9-9.9A6 6 0 0 1 19.4 11 4 4 0 0 1 17.5 19Z",
  portainer: "M12 3 3 7.5v9L12 21l9-4.5v-9L12 3Zm-9 4.5 9 4.5 9-4.5M12 12v9",
  ssh: "M4 5h16v14H4V5Zm3 4 3 3-3 3m6 0h4",
  scan: "M4 8V5h4m8 0h4v3M4 16v3h4m8 0h4v-3M3 12h18",
  npm: "M4 7h11m0 0-3-3m3 3-3 3M20 17H9m0 0 3 3m-3-3 3-3",
  "uptime-kuma": "M3 12h4l3-8 4 16 3-8h4",
  dozzle: "M4 5h16v14H4V5Zm4 5 3 2-3 2m5 1h4",
  filebrowser: "M3 6h6l2 2h10v11H3V6Z",
  vaultwarden: "M12 3 5 6v6c0 4.5 3 7.5 7 9 4-1.5 7-4.5 7-9V6l-7-3Zm-2 9 1.5 1.5L15 10",
  n8n: "M5 12a2 2 0 1 0 0 .01M19 6a2 2 0 1 0 0 .01M19 18a2 2 0 1 0 0 .01M7 12h4l6-6m-6 6 6 6",
  postgres: "M12 3c4.4 0 8 1.1 8 2.5S16.4 8 12 8 4 6.9 4 5.5 7.6 3 12 3Zm-8 2.5v13C4 19.9 7.6 21 12 21s8-1.1 8-2.5v-13M4 12c0 1.4 3.6 2.5 8 2.5s8-1.1 8-2.5",
  adminer: "M4 5h16v14H4V5Zm0 5h16M10 10v9",
  other: "M5 5h14v14H5V5Z",
};

function icon(name) {
  const make = (tag) => document.createElementNS("http://www.w3.org/2000/svg", tag);
  const node = make("svg");
  node.setAttribute("viewBox", "0 0 24 24");
  node.setAttribute("class", "icon");
  node.setAttribute("aria-hidden", "true");
  const path = make("path");
  path.setAttribute("d", ICONS[name] || ICONS.other);
  node.append(path);
  return node;
}

const tile = (id) => h("span", { class: `tile tile-${id}` }, icon(id));

async function guard(errorNode, work) {
  errorNode.textContent = "";
  try { await work(); } catch (error) { errorNode.textContent = error.message; }
}

function randomPassword() {
  const sets = ["abcdefghijkmnpqrstuvwxyz", "ABCDEFGHJKLMNPQRSTUVWXYZ", "23456789", "!@#%+=?-_"];
  const pick = (chars) => chars[crypto.getRandomValues(new Uint32Array(1))[0] % chars.length];
  const out = sets.map(pick);
  while (out.length < 20) out.push(pick(sets.join("")));
  for (let i = out.length - 1; i > 0; i--) {
    const j = crypto.getRandomValues(new Uint32Array(1))[0] % (i + 1);
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out.join("");
}

// --- login --------------------------------------------------------------
function loginView() {
  const user = input({ autocomplete: "username" });
  const secret = input({ type: "password", autocomplete: "current-password" });
  const error = h("p", { class: "error" });
  const form = h("form", {
    onsubmit: (event) => {
      event.preventDefault();
      guard(error, async () => {
        await api("/api/login", { username: user.value, password: secret.value });
        await boot();
      });
    },
  },
  session.first_run ? null : field("field.username_or_email", user),
  field(session.first_run ? "field.setup_code" : "field.password", secret,
    session.first_run ? "hint.setup_code" : null),
  h("div", { class: "row" }, h("button", { type: "submit" }, t("btn.login"))), error);
  $("view").className = "auth";
  $("view").replaceChildren(card(session.first_run ? "title.welcome" : "title.login", form));
}

// --- first setup wizard ---------------------------------------------------
function wizardView(data) {
  const account = data.me || data.admin || {};  // data.admin: a backend older than this page
  const known = account.username;
  const username = input({ value: known || "admin_user", disabled: !!known });
  const email = input({ type: "email", value: known ? account.email : "", disabled: !!known });
  const password = input({ type: "password", autocomplete: "new-password" });
  const confirm = input({ type: "password", autocomplete: "new-password" });
  const generate = button("btn.generate", () => {
    password.value = confirm.value = randomPassword();
    password.type = "text";
  }, "ghost");

  const token = input({ type: "password" });
  const zone = h("select", { disabled: true });
  const zoneError = h("p", { class: "error" });
  const loadZones = () => guard(zoneError, async () => {
    const { zones } = await api("/api/zones", { api_token: token.value });
    if (!zones.length) throw new Error(t("err.zone"));
    zone.replaceChildren(...zones.map((z) => h("option", { value: z.id }, z.name)));
    zone.disabled = false;
  });

  const rows = data.apps.filter((a) => !a.system && !tooNew(a, data)).map((app) => {
    const use = input({ type: "checkbox", checked: app.required || app.installed, disabled: app.required });
    const sub = input({ value: app.subdomain || app.default_subdomain });
    const [access, accessLabel] = checkbox("field.access", !!app.access || app.require_access, app.require_access);
    return {
      app, use, sub, access,
      node: h("div", { class: "svc" },
        h("div", { class: "svc-head" }, tile(app.id), h("strong", {}, app.name),
          app.required ? h("span", { class: "badge" }, t("badge.required")) : null,
          h("span", { class: "spacer" }), use),
        h("p", { class: "muted" }, t(`app.${app.id}.desc`)),
        app.manual_account ? h("p", { class: "warn" }, t("hint.manual_account")) : null,
        app.internal ? h("p", {}, h("span", { class: "badge" }, t("badge.internal")))
          : [field("field.subdomain", sub), accessLabel]),
    };
  });

  const emails = input({ value: (data.access_emails || []).join(", ") });
  const [publish, publishLabel] = checkbox("field.publish_panel", data.panel.publish);
  const panelSub = input({ value: data.panel.subdomain });
  const [panelAccess, panelAccessLabel] = checkbox("field.access", data.panel.access);
  const [overwrite, overwriteLabel] = checkbox("field.overwrite_dns");
  const error = h("p", { class: "error" });

  const submit = () => guard(error, async () => {
    if (!known && password.value !== confirm.value) throw new Error(t("cli.mismatch"));
    if (zone.disabled) throw new Error(t("err.load_domains_first"));
    const apps = {};
    for (const row of rows) {
      if (row.use.checked) apps[row.app.id] = { subdomain: row.sub.value, access: row.access.checked };
    }
    await api("/api/setup", {
      username: username.value, email: email.value, password: password.value,
      api_token: token.value, zone_id: zone.value, apps,
      access_emails: emails.value,
      panel: { publish: publish.checked, subdomain: panelSub.value, access: panelAccess.checked },
      overwrite_dns: overwrite.checked,
    });
    watchJob();
  });

  const upgradeError = h("p", { class: "error" });
  const [upgradeNotice] = upgradeCards(data, upgradeError);

  for (const row of rows) row.use.setAttribute("aria-label", row.app.name);
  $("view").className = "wizard";
  $("view").replaceChildren(
    upgradeNotice, upgradeError,
    card("title.account", h("p", { class: "muted" }, t("hint.account")),
      field("field.username", username), field("field.email", email),
      known ? null : [field("field.password", password, "hint.password"),
        field("field.password_confirm", confirm), h("div", { class: "row" }, generate)]),
    card("title.cloudflare", h("p", { class: "muted" }, t("hint.token")),
      h("ul", { class: "muted" }, ["perm.tunnel", "perm.dns", "perm.zone", "perm.access"].map((k) => h("li", {}, t(k)))),
      h("a", { href: "https://dash.cloudflare.com/profile/api-tokens", target: "_blank", rel: "noreferrer" }, t("link.create_token")), " · ",
      h("a", { href: "https://developers.cloudflare.com/fundamentals/api/get-started/create-token/", target: "_blank", rel: "noreferrer" }, t("link.token_docs")),
      field("field.api_token", token, data.has_token ? "hint.token_saved" : null),
      h("div", { class: "row" }, button("btn.load_domains", loadZones, "ghost")),
      field("field.domain", zone), zoneError),
    card("title.services", h("div", { class: "grid" }, rows.map((r) => r.node))),
    card("title.security", field("field.access_emails", emails, "hint.access"),
      publishLabel, field("field.panel_subdomain", panelSub), panelAccessLabel, overwriteLabel,
      h("div", { class: "row" }, button("btn.deploy", submit)), error),
  );
  if (data.has_token) loadZones();
}

// --- upgrade notice ---------------------------------------------------------
// The host does the work, so poll until it has answered. An install restarts the panel.
function watchUpgrade(since) {
  clearTimeout(timer);
  timer = setTimeout(async () => {
    try {
      const { upgrade } = await api("/api/overview");
      const done = since === null ? ["ok", "failed"].includes(upgrade.result) : upgrade.checked_at !== since;
      if (done) await render();
      else watchUpgrade(since);
    } catch (error) {
      if (csrf) watchUpgrade(since);
    }
  }, 4000);
}

// Ask the host to look again when the page opens, without redrawing the page,
// so nothing typed into the setup form is lost.
const UPGRADE_FRESH = 600; // seconds
async function autoCheck(before, draw, slot) {
  if (before.result === "running" || Date.now() / 1000 - before.checked_at < UPGRADE_FRESH) return;
  await api("/api/upgrade", { choice: "check" });
  for (let tries = 0; tries < 15; tries++) {
    await new Promise((resolve) => setTimeout(resolve, 2000));
    if (!slot.isConnected) return;
    const { upgrade } = await api("/api/overview");
    if (upgrade.checked_at !== before.checked_at) return draw(upgrade);
  }
}

function upgradeCards(data, error) {
  const noticeSlot = h("div");
  const lineSlot = h("div");
  const draw = (info) => {
    const choose = (choice) => guard(error, async () => {
      const after = await api("/api/upgrade", { choice });
      if (choice === "install") {
        $("view").replaceChildren(card("title.upgrade", h("p", {}, t("hint.upgrade_running"))));
        watchUpgrade(null);
      } else if (choice === "check") {
        watchUpgrade(info.checked_at);
      } else {
        draw(after);
      }
    });
    const install = () => button("btn.upgrade_install", () => {
      if (window.confirm(t("confirm.upgrade"))) choose("install");
    });
    const name = info.version ? `${info.version} (${info.latest})` : info.latest;
    const admin = roleOf(data) === "admin";
    noticeSlot.replaceChildren(...(info.show && admin ? [card("title.upgrade", h("p", {}, h("strong", {}, name)),
      h("ul", { class: "muted" }, info.notes.map((line) => h("li", {}, line))),
      h("div", { class: "row" }, install(),
        button("btn.upgrade_skip", () => choose("skip"), "ghost"),
        button("btn.upgrade_later", () => choose("later"), "ghost")))] : []));
    let state = "hint.upgrade_unknown";
    if (info.error) state = "hint.upgrade_error";
    else if (info.result === "failed") state = "hint.upgrade_failed";
    else if (info.available) state = "cli.upgrade_available";
    else if (info.checked_at) state = "hint.upgrade_none";
    lineSlot.replaceChildren(
      h("p", { class: "muted" }, t(state, { version: name, message: info.error })),
      h("div", { class: "row" }, button("btn.upgrade_check", () => choose("check"), "ghost"),
        info.available && !info.show && admin ? install() : ""));
  };
  draw(data.upgrade);
  // Wait until the caller has put the slot on the page. A failed check is not worth a message.
  setTimeout(() => autoCheck(data.upgrade, draw, noticeSlot).catch(() => {}), 0);
  return [noticeSlot, lineSlot];
}

// --- management ------------------------------------------------------------
let activeTab = "services";
const openCards = new Set();

// What the signed-in role may see. The server enforces the same; this only hides dead controls.
// A backend older than this page sends no "me": it has a single account, the admin.
const roleOf = (data) => (data.me ? data.me.role : "admin");
// apps/ is read live, so between "download" and "install" an older backend already lists these.
// It ignores require_access and would publish Adminer unprotected: not installable until upgraded.
const tooNew = (app, data) => !("database" in data) && !app.installed && ["postgres", "adminer"].includes(app.id);
const ROLES = ["viewer", "operator", "admin"];

function serviceCard(app, data, error, overwrite) {
  const admin = roleOf(data) === "admin";
  const installed = app.installed && app.ready;
  const off = installed && !app.enabled;
  let state = ["badge.not_installed", ""];
  if (off) state = ["badge.disabled", ""];
  else if (app.status === "running") state = ["badge.running", "running"];
  else if (app.status) state = ["badge.stopped", "bad"];
  const hostname = (sub) => (sub === "@" ? data.domain : `${sub}.${data.domain}`);
  const head = h("div", { class: "svc-head" }, tile(app.id),
    h("div", {}, h("strong", {}, app.name),
      h("div", { class: `state ${state[1]}` }, h("i", { class: "dot" }), t(state[0]),
        app.required || app.system ? h("span", { class: "badge" }, t("badge.required")) : null,
        app.custom ? h("span", { class: "badge" }, t("badge.custom")) : null,
        app.internal ? h("span", { class: "badge" }, t("badge.internal")) : null)),
    h("span", { class: "spacer" }));
  const node = h("div", { class: `svc ${installed && !off ? "on" : ""}` },
    head, h("p", { class: "muted break" }, app.custom ? app.desc : t(`app.${app.id}.desc`)));
  if (app.system) {
    // The tunnel carries every domain, so its switch is locked on.
    head.append(input({ type: "checkbox", role: "switch", checked: true, disabled: true, "aria-label": app.name }));
    return node;
  }

  const sub = input({ value: app.installed ? app.subdomain : app.default_subdomain });
  const [access, accessLabel] = checkbox("field.access", !!app.access || app.require_access, app.require_access);
  const sshPort = app.host_ssh && installed ? input({ value: app.ssh_port || "", inputmode: "numeric" }) : null;
  const body = () => ({ id: app.id, subdomain: sub.value, access: access.checked, overwrite_dns: overwrite.checked,
    ssh_port: sshPort ? sshPort.value.trim() : "" });
  const send = (path, payload, undo) => guard(error, async () => {
    try {
      await api(path, payload);
    } catch (failure) {
      if (undo) undo();
      throw failure;
    }
    watchJob();
  });

  // Operators switch installed services; installing one creates an account in it, so admins only.
  const locked = (app.required && installed) || roleOf(data) === "viewer" || (!admin && !installed) || tooNew(app, data);
  const power = input({ type: "checkbox", role: "switch", checked: installed && !off, disabled: locked,
    "aria-label": app.name });
  if (!power.disabled) power.dataset.action = "1";
  power.addEventListener("change", () => {
    const undo = () => { power.checked = !power.checked; };
    const install = app.internal ? "confirm.install_internal" : "confirm.install";
    const question = !installed ? t(install, { app: app.name, hostname: hostname(sub.value) })
      : power.checked ? null : t("confirm.disable", { app: app.name });
    if (question && !window.confirm(question)) return undo();
    if (!installed) return send("/api/app/install", body(), undo);
    return send("/api/app/toggle", { id: app.id, enabled: power.checked }, undo);
  });
  head.append(power);

  if (installed && !off && !app.internal) {
    const url = `https://${hostname(app.subdomain)}${app.path || ""}`;
    node.append(h("a", { class: "url", href: url, target: "_blank", rel: "noreferrer" }, hostname(app.subdomain), " ↗"));
  }
  if (app.manual_account) node.append(h("p", { class: "warn" }, t("hint.manual_account")));
  if (installed && app.storage) {
    node.append(h("p", { class: "muted" }, t(app.storage === "postgres" ? "hint.storage_postgres" : "hint.storage_sqlite")));
  }
  if (!admin) return node;

  const more = h("details", { open: openCards.has(app.id) }, h("summary", {}, t("btn.configure")));
  more.addEventListener("toggle", () => { more.open ? openCards.add(app.id) : openCards.delete(app.id); });
  if (app.secret) {
    const secret = h("code", {});
    more.append(h("p", { class: "muted" }, t(app.custom ? "hint.custom_secret" : `app.${app.id}.secret`), " ",
      button("btn.show", () => { secret.textContent = app.secret; }, "ghost"), " ", secret));
  }
  if (!app.internal) more.append(field("field.subdomain", sub), accessLabel);
  if (sshPort) more.append(field("field.ssh_port", sshPort), h("p", { class: "muted" }, t("hint.ssh_port")));
  const actions = h("div", { class: "row" });
  if (installed && !app.internal) actions.append(button("btn.save", () => {
    const moved = sshPort && sshPort.value.trim() !== String(app.ssh_port || "");
    if (!moved || window.confirm(t("confirm.ssh_port", { port: sshPort.value.trim() }))) send("/api/app/configure", body());
  }));
  if (app.installed && !app.required) {
    const [wipe, wipeLabel] = checkbox("field.delete_data");
    actions.append(button("btn.remove", () => {
      if (window.confirm(t(wipe.checked ? "confirm.remove_data" : "confirm.remove", { app: app.name }))) {
        send("/api/app/remove", { id: app.id, delete_data: wipe.checked });
      }
    }, "danger"), wipeLabel);
  }
  if (app.custom) {
    const [wipeAll, wipeAllLabel] = checkbox("field.delete_data");
    actions.append(button("btn.delete_service", () => {
      if (window.confirm(t(wipeAll.checked ? "confirm.remove_data" : "confirm.remove", { app: app.name }))) {
        send("/api/custom/delete", { id: app.id, delete_data: wipeAll.checked });
      }
    }, "danger"), wipeAllLabel);
  }
  more.append(actions);
  node.append(more);
  return node;
}

function addServiceCard(data, error, overwrite) {
  const kind = h("select", {}, h("option", { value: "image" }, t("field.kind_image")),
    h("option", { value: "git" }, t("field.kind_git")));
  const source = input({ placeholder: "owner/image:1.0" });
  kind.addEventListener("change", () => {
    source.placeholder = kind.value === "git" ? "https://github.com/owner/repo" : "owner/image:1.0";
  });
  const name = input({ placeholder: "My service" });
  const id = input({ placeholder: "my-service" });
  const sub = input({ placeholder: "my-service" });
  // Suggest the id from the name until the user types one.
  let typed = false;
  id.addEventListener("input", () => { typed = !!id.value; });
  name.addEventListener("input", () => {
    if (!typed) id.value = name.value.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 31);
  });
  const port = input({ type: "number", min: 1, max: 65535, placeholder: "3000" });
  const paths = input({ placeholder: "/app/data" });
  const env = h("textarea", { rows: 3, spellcheck: false, placeholder: "INITIAL_PASSWORD={{secret}}" });
  const owner = input({ placeholder: "1000" });
  const [access, accessLabel] = checkbox("field.access");
  const submit = button("btn.add_service", () => guard(error, async () => {
    const subdomain = sub.value || id.value;
    const hostname = subdomain === "@" ? data.domain : `${subdomain}.${data.domain}`;
    if (!window.confirm(t("confirm.add_service", { source: source.value, hostname }))) return;
    await api("/api/custom/add", {
      kind: kind.value, source: source.value.trim(), name: name.value, id: id.value, subdomain, port: port.value,
      data_paths: paths.value, env: env.value, owner: owner.value, access: access.checked,
      overwrite_dns: overwrite.checked,
    });
    watchJob();
  }));
  const form = h("details", { open: openCards.has("+add") }, h("summary", {}, t("title.add_service")),
    h("p", { class: "warn" }, t("hint.add_service")),
    h("div", { class: "fields" },
      field("field.kind", kind), field("field.source", source), field("field.app_name", name),
      field("field.app_id", id), field("field.subdomain", sub), field("field.port", port),
      field("field.data_paths", paths, "hint.custom_data"), field("field.owner", owner)),
    field("field.env", env, "hint.custom_env"), accessLabel,
    h("p", { class: "muted" }, t("hint.custom_access")), h("div", { class: "row" }, submit));
  form.addEventListener("toggle", () => { form.open ? openCards.add("+add") : openCards.delete("+add"); });
  return h("div", { class: "card add" }, form);
}

function passwordField(key) {
  const box = input({ type: "password", autocomplete: "new-password" });
  const generate = button("btn.generate", () => { box.value = randomPassword(); box.type = "text"; }, "ghost");
  return [box, h("div", {}, field(key, box, "hint.password"), generate)];
}

const roleSelect = (value) => h("select", { "aria-label": t("field.role") },
  ROLES.map((role) => h("option", { value: role, selected: role === value }, t(`role.${role}`))));

function accountSection(data, error) {
  const me = data.me;
  // Changes apply at once (no background job); redraw to show the result.
  const send = (path, body, undo) => guard(error, async () => {
    try {
      await api(path, body);
    } catch (failure) {
      if (undo) undo();
      throw failure;
    }
    await render();
  });

  const current = input({ type: "password", autocomplete: "current-password" });
  const [next, nextField] = passwordField("field.new_password");
  const done = h("p", { class: "muted" });
  const mine = card("title.my_account",
    h("p", { class: "muted" }, `${me.username} · ${me.email} · ${t(`role.${me.role}`)}`),
    field("field.current_password", current), nextField,
    h("div", { class: "row" }, button("btn.change_password", () => guard(error, async () => {
      done.textContent = "";
      await api("/api/me/password", { current: current.value, password: next.value });
      current.value = next.value = "";
      done.textContent = t("hint.password_changed");
    }))), done);
  if (me.role !== "admin") return h("section", {}, mine);

  const rows = data.users.map((user) => {
    const self = user.username === me.username;
    const head = h("div", { class: "line" }, h("strong", {}, user.username),
      h("span", { class: "muted break" }, user.email),
      self ? h("span", { class: "badge" }, t("badge.you")) : null,
      user.disabled ? h("span", { class: "badge" }, t("badge.disabled")) : null,
      h("span", { class: "spacer" }));
    if (self) return h("div", {}, head);
    const role = roleSelect(user.role);
    role.addEventListener("change", () => send("/api/users/update", { username: user.username, role: role.value },
      () => { role.value = user.role; }));
    const active = input({ type: "checkbox", role: "switch", checked: !user.disabled,
      "aria-label": t("field.user_active") });
    active.addEventListener("change", () => send("/api/users/update",
      { username: user.username, disabled: !active.checked }, () => { active.checked = !active.checked; }));
    head.append(role, active);
    const [reset, resetField] = passwordField("field.new_password");
    const [sure, sureLabel] = checkbox("confirm.delete_user");
    const remove = button("btn.delete_user", () => send("/api/users/delete", { username: user.username }), "danger");
    remove.disabled = true;
    sure.addEventListener("change", () => { remove.disabled = !sure.checked; });
    return h("div", {}, head, h("details", {}, h("summary", {}, t("btn.configure")),
      resetField, h("div", { class: "row" }, button("btn.reset_password",
        () => send("/api/users/update", { username: user.username, password: reset.value }), "ghost")),
      sureLabel, h("div", { class: "row" }, remove)));
  });

  const name = input({});
  const email = input({ type: "email" });
  const role = roleSelect("viewer");
  const [password, passwordRow] = passwordField("field.password");
  return h("section", {},
    card("title.users", h("p", { class: "muted" }, t("hint.roles")), rows),
    card("title.add_user", h("div", { class: "fields" }, field("field.username", name), field("field.email", email),
      field("field.role", role)), passwordRow,
      h("div", { class: "row" }, button("btn.add_user", () => send("/api/users/add",
        { username: name.value, email: email.value, role: role.value, password: password.value })))),
    mine);
}

function databaseSection(data) {
  const error = h("p", { class: "error" });
  if (!data.database.ready) return h("section", {}, card("title.databases", h("p", { class: "muted" }, t("hint.db_off"))));
  const list = h("div");
  const adminer = data.apps.find((a) => a.id === "adminer" && a.installed && a.ready && a.enabled);
  const browse = (name) => (adminer ? h("a", {
    href: `https://${adminer.subdomain === "@" ? data.domain : `${adminer.subdomain}.${data.domain}`}` +
      `/?pgsql=cfp-postgres&username=${name}&db=${name}`, target: "_blank", rel: "noreferrer",
  }, "Adminer ↗") : null);
  const result = h("div");  // the connection string: shown once, gone on the next redraw
  const send = (path, body, then) => guard(error, async () => then(await api(path, body)));
  const show = (made) => {
    const url = input({ value: made.url, readOnly: true, "aria-label": "URL" });
    url.addEventListener("focus", () => url.select());
    result.replaceChildren(card("title.db_new", h("p", { class: "warn" }, t("hint.db_once")), url,
      h("p", { class: "muted mono break" },
        `host=${made.host} port=${made.port} dbname=${made.name} user=${made.user} password=${made.password}`),
      h("p", { class: "muted" }, t("hint.db_network"))));
  };
  const draw = ({ databases }) => {
    list.replaceChildren(...(databases.length ? databases.map((db) => {
      const [sure, sureLabel] = checkbox("confirm.db_delete");
      const remove = button("btn.db_delete", () => send("/api/db/delete", { name: db.name }, (left) => {
        result.replaceChildren();
        draw(left);
      }), "danger");
      remove.disabled = true;
      sure.addEventListener("change", () => { remove.disabled = !sure.checked; });
      const head = h("div", { class: "line" }, h("strong", {}, db.name), h("span", { class: "muted" }, db.size),
        db.service ? h("span", { class: "badge" }, t("badge.service")) : null,
        h("span", { class: "spacer" }), db.service ? null : browse(db.name));
      if (db.service) return h("div", {}, head);  // belongs to a service: managed by the panel
      return h("div", {}, head,
        h("details", {}, h("summary", {}, t("btn.configure")),
          h("div", { class: "row" }, button("btn.db_reset", () => {
            if (window.confirm(t("confirm.db_reset", { name: db.name }))) send("/api/db/reset", { name: db.name }, show);
          }, "ghost")),
          sureLabel, h("div", { class: "row" }, remove)));
    }) : [h("p", { class: "muted" }, t("hint.db_empty"))]));
  };
  const reload = () => send("/api/db/list", {}, draw);
  const name = input({ placeholder: "my_project" });
  const add = button("btn.db_add", () => send("/api/db/add", { name: name.value.trim() }, async (made) => {
    show(made);
    name.value = "";
    await reload();
  }));
  // A running job (backup, update) holds the database: the list is fetched when the page redraws.
  if (!data.job.running) reload();
  return h("section", {}, card("title.databases", h("p", { class: "muted" }, t("hint.databases")), list,
    field("field.db_name", name, "hint.db_name"), h("div", { class: "row" }, add), error), result);
}

function stat(label, value, kind = "") {
  return h("div", { class: `stat ${kind}` }, h("div", { class: "stat-value" }, String(value)),
    h("div", { class: "stat-label" }, t(label)));
}

function dashboardView(data) {
  const error = h("p", { class: "error" });
  const run = (path, body) => guard(error, async () => { await api(path, body); watchJob(); });
  const [overwrite, overwriteLabel] = checkbox("field.overwrite_dns");
  const [routeOverwrite, routeOverwriteLabel] = checkbox("field.overwrite_dns");
  const upgradeError = h("p", { class: "error" });
  const admin = roleOf(data) === "admin";
  const operator = roleOf(data) !== "viewer";
  const [upgradeNotice, upgradeLine] = operator ? upgradeCards(data, upgradeError) : [null, null];

  const real = data.apps.filter((a) => !a.system);
  const enabled = real.filter((a) => a.installed && a.ready && a.enabled);
  const running = enabled.filter((a) => a.status === "running").length;
  const info = data.upgrade;
  const stats = h("div", { class: "stats" },
    stat("stat.running", `${running}/${enabled.length}`, running === enabled.length ? "ok" : "bad"),
    stat("stat.domains", enabled.filter((a) => !a.internal).length + data.routes.length + (data.panel.publish ? 1 : 0)),
    stat("stat.backups", data.backups.length),
    stat("stat.version", t(info.available ? "stat.new" : info.checked_at && !info.error ? "stat.latest" : "stat.unknown"),
      info.available ? "accent" : ""));

  const services = h("section", {},
    h("div", { class: "toolbar" }, h("p", { class: "muted" }, t("hint.toggle")), admin ? overwriteLabel : null),
    h("div", { class: "grid" }, data.apps.map((app) => serviceCard(app, data, error, overwrite))),
    admin ? addServiceCard(data, error, overwrite) : null);

  const routeSub = input({ placeholder: "app" });
  const routeZone = h("select", {}, h("option", { value: data.zone_id }, data.domain));
  if (admin) {
    api("/api/zones", {}).then(({ zones }) => {
      routeZone.replaceChildren(...zones.map((z) => h("option", { value: z.id, selected: z.id === data.zone_id }, z.name)));
    }).catch((e) => { error.textContent = e.message; });
  }
  const service = input({ placeholder: "http://192.168.1.10:8080" });
  const [routeAccess, routeAccessLabel] = checkbox("field.access");
  const [noTls, noTlsLabel] = checkbox("field.no_tls_verify");
  const routeRows = data.routes.map((r) => h("div", { class: "line" },
    h("a", { href: `https://${r.hostname}`, target: "_blank", rel: "noreferrer" }, r.hostname),
    h("span", { class: "muted" }, "→"), h("code", {}, r.service),
    r.access ? h("span", { class: "badge" }, "Access") : null, h("span", { class: "spacer" }),
    r.disabled ? h("span", { class: "badge" }, t("badge.disabled")) : null,
    button(r.disabled ? "btn.route_on" : "btn.route_off", () => run("/api/route/toggle", { id: r.id, enabled: !!r.disabled })),
    button("btn.remove", () => {
      if (window.confirm(t("confirm.remove", { app: r.hostname }))) run("/api/route/remove", { id: r.id });
    }, "danger")));
  const routes = h("section", {}, card("title.routes", h("p", { class: "muted" }, t("hint.routes")), routeRows,
    field("field.subdomain", routeSub), field("field.domain", routeZone),
    field("field.service", service, "hint.service"), routeAccessLabel, noTlsLabel, routeOverwriteLabel,
    h("div", { class: "row" }, button("btn.add_route", () => run("/api/route/add", {
      subdomain: routeSub.value, zone_id: routeZone.value, service: service.value,
      access: routeAccess.checked, no_tls_verify: noTls.checked, overwrite_dns: routeOverwrite.checked,
    })))));

  const emails = input({ value: data.access_emails.join(", ") });
  const token = input({ type: "password" });
  const [publish, publishLabel] = checkbox("field.publish_panel", data.panel.publish);
  const panelSub = input({ value: data.panel.subdomain });
  const [panelAccess, panelAccessLabel] = checkbox("field.access", data.panel.access);
  const security = h("section", {}, card("title.security", field("field.access_emails", emails, "hint.access"),
    field("field.new_api_token", token, "hint.token_saved"),
    publishLabel, field("field.panel_subdomain", panelSub), panelAccessLabel,
    h("div", { class: "row" }, button("btn.save", () => run("/api/settings", {
      access_emails: emails.value, api_token: token.value,
      panel: { publish: publish.checked, subdomain: panelSub.value, access: panelAccess.checked },
    })))));

  const maintenance = h("section", {}, card("title.maintenance", h("p", { class: "muted" }, t("hint.maintenance")),
    h("div", { class: "row" },
      button("btn.update", () => { if (window.confirm(t("confirm.update"))) run("/api/update", {}); }),
      button("btn.backup", () => { if (window.confirm(t("confirm.backup"))) run("/api/backup", {}); }, "ghost"),
      button("btn.repair", () => run("/api/repair", {}), "ghost")),
    h("ul", { class: "muted mono" }, data.backups.map((name) => h("li", {}, `backups/${name}`))),
    upgradeLine, upgradeError));

  const panels = {
    services,
    ...(admin ? { routes, security } : {}),
    // A backend older than this page sends no "database".
    ...(data.database ? { database: databaseSection(data) } : {}),
    ...(operator ? { maintenance } : {}),
    ...(data.me ? { users: accountSection(data, error) } : {}),
  };
  const label = (name) => t(name === "users" && !admin ? "tab.account" : `tab.${name}`);
  const tabs = Object.keys(panels).map((name) => h("button", { type: "button", class: "tab" }, label(name)));
  const select = (name) => {
    activeTab = name;
    Object.entries(panels).forEach(([key, panel], index) => {
      panel.hidden = key !== name;
      tabs[index].setAttribute("aria-selected", String(key === name));
    });
  };
  Object.keys(panels).forEach((name, index) => tabs[index].addEventListener("click", () => select(name)));
  select(activeTab in panels ? activeTab : "services");

  $("view").className = "dashboard";
  $("view").replaceChildren(upgradeNotice, stats, h("nav", { class: "tabs" }, tabs), error, ...Object.values(panels));
}

// --- job progress ----------------------------------------------------------
let jobNumber = 0, dismissed = 0;

function showJob(job) {
  jobNumber = job.number;
  $("job").hidden = !job.number || (!job.running && job.number === dismissed);
  $("job").classList.toggle("failed", !!job.error);
  $("job-title").textContent = t(job.running ? "job.running" : job.error ? "job.failed" : "job.done");
  $("job-log").replaceChildren(...job.log.map((line) => h("li", {}, t(line.key, line.params))));
  $("job-log").scrollTop = $("job-log").scrollHeight;
  $("job-error").textContent = job.error ? t(job.error.key, job.error.params) : "";
  // Give back only what the job took: a delete button waiting for its tick stays disabled.
  document.querySelectorAll("#view button:not(.tab), #view [data-action]").forEach((b) => {
    if (job.running && !b.disabled) {
      b.disabled = true;
      b.dataset.held = "1";
    } else if (!job.running && b.dataset.held) {
      b.disabled = false;
      delete b.dataset.held;
    }
  });
}

function watchJob() {
  clearTimeout(timer);
  timer = setTimeout(async () => {
    try {
      const job = await api("/api/job");
      showJob(job);
      if (job.running) watchJob();
      // After a failed first setup keep the form, so nothing has to be typed again.
      else if (!job.error || !$("view").dataset.wizard) await render();
    } catch (error) {
      $("job-error").textContent = error.message;
      if (csrf) watchJob();
    }
  }, 1200);
  $("job").hidden = false;
}

async function render() {
  const data = await api("/api/overview");
  $("view").dataset.wizard = data.setup_done ? "" : "1";
  if (data.setup_done) dashboardView(data);
  else wizardView(data);
  showJob(data.job);
  if (data.job.running) watchJob();
}

async function setLanguage(code) {
  text = await api(`/api/lang/en`);
  if (code !== "en") Object.assign(text, await api(`/api/lang/${code}`));
  document.documentElement.lang = code;
  $("language").value = code;
  $("logout").textContent = t("btn.logout");
}

async function boot() {
  clearTimeout(timer);
  session = await api("/api/session");
  csrf = session.csrf;
  await setLanguage(localStorage.getItem("lang") || session.lang);
  $("logout").hidden = !session.logged_in;
  $("job").hidden = true;
  if (session.logged_in) await render();
  else loginView();
}

(async () => {
  const theme = (name) => { document.documentElement.dataset.theme = name; };
  theme(localStorage.getItem("theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
  $("theme").addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
    localStorage.setItem("theme", next);
    theme(next);
  });
  const languages = await api("/api/languages");
  $("language").replaceChildren(...Object.entries(languages).map(([code, name]) => h("option", { value: code }, name)));
  $("language").addEventListener("change", async (event) => {
    localStorage.setItem("lang", event.target.value);
    if (csrf) await api("/api/lang", { lang: event.target.value }).catch(() => {});
    await boot();
  });
  $("job-close").addEventListener("click", () => {
    dismissed = jobNumber;
    $("job").hidden = true;
  });
  $("logout").addEventListener("click", async () => {
    await api("/api/logout", {}).catch(() => {});
    csrf = "";
    await boot();
  });
  await boot();
})();
