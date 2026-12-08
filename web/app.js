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
  $("view").replaceChildren(card(session.first_run ? "title.welcome" : "title.login", form));
}

// --- first setup wizard ---------------------------------------------------
function wizardView(data) {
  const known = data.admin && data.admin.username;
  const username = input({ value: known ? data.admin.username : "admin_user", disabled: !!known });
  const email = input({ type: "email", value: known ? data.admin.email : "", disabled: !!known });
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

  const rows = data.apps.filter((a) => !a.system).map((app) => {
    const use = input({ type: "checkbox", checked: app.required || app.installed, disabled: app.required });
    const sub = input({ value: app.subdomain || app.default_subdomain });
    const [access, accessLabel] = checkbox("field.access", !!app.access);
    return {
      app, use, sub, access,
      node: h("div", { class: "service" },
        h("label", { class: "check" }, use, h("strong", {}, app.name),
          app.required ? h("span", { class: "badge" }, t("badge.required")) : null),
        h("p", { class: "muted" }, t(`app.${app.id}.desc`)),
        app.manual_account ? h("p", { class: "warn" }, t("hint.manual_account")) : null,
        field("field.subdomain", sub), accessLabel),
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
    card("title.services", rows.map((r) => r.node)),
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
    noticeSlot.replaceChildren(...(info.show ? [card("title.upgrade", h("p", {}, h("strong", {}, name)),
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
        info.available && !info.show ? install() : ""));
  };
  draw(data.upgrade);
  // Wait until the caller has put the slot on the page. A failed check is not worth a message.
  setTimeout(() => autoCheck(data.upgrade, draw, noticeSlot).catch(() => {}), 0);
  return [noticeSlot, lineSlot];
}

// --- management ------------------------------------------------------------
function dashboardView(data) {
  const error = h("p", { class: "error" });
  const run = (path, body) => guard(error, async () => { await api(path, body); watchJob(); });
  const [overwrite, overwriteLabel] = checkbox("field.overwrite_dns");
  const upgradeError = h("p", { class: "error" });
  const [upgradeNotice, upgradeLine] = upgradeCards(data, upgradeError);

  const services = data.apps.map((app) => {
    const head = h("div", {}, h("strong", {}, app.name), " ",
      h("span", { class: `badge ${app.status || ""}` }, app.status || t("badge.not_installed")));
    const node = h("div", { class: "service" }, head, h("p", { class: "muted" }, t(`app.${app.id}.desc`)));
    if (app.system) return node;
    const sub = input({ value: app.installed ? app.subdomain : app.default_subdomain });
    const [access, accessLabel] = checkbox("field.access", !!app.access);
    const body = () => ({ id: app.id, subdomain: sub.value, access: access.checked, overwrite_dns: overwrite.checked });
    if (app.installed && app.ready) {
      const url = `https://${app.subdomain === "@" ? data.domain : `${app.subdomain}.${data.domain}`}`;
      head.append(" ", h("a", { href: url, target: "_blank", rel: "noreferrer" }, url));
    }
    if (app.manual_account) node.append(h("p", { class: "warn" }, t("hint.manual_account")));
    if (app.secret) {
      const secret = h("code", {});
      node.append(h("p", { class: "muted" }, t(`app.${app.id}.secret`), " ",
        button("btn.show", () => { secret.textContent = app.secret; }, "ghost"), " ", secret));
    }
    node.append(field("field.subdomain", sub), accessLabel);
    const actions = h("div", { class: "row" });
    if (app.installed && app.ready) actions.append(button("btn.save", () => run("/api/app/configure", body()), "ghost"));
    else actions.append(button("btn.install", () => run("/api/app/install", body())));
    if (app.installed && !app.required) {
      const [wipe, wipeLabel] = checkbox("field.delete_data");
      actions.append(button("btn.remove", () => {
        if (window.confirm(t(wipe.checked ? "confirm.remove_data" : "confirm.remove", { app: app.name }))) {
          run("/api/app/remove", { id: app.id, delete_data: wipe.checked });
        }
      }, "danger"), wipeLabel);
    }
    node.append(actions);
    return node;
  });

  const routeSub = input({ placeholder: "app" });
  const routeZone = h("select", {}, h("option", { value: data.zone_id }, data.domain));
  api("/api/zones", {}).then(({ zones }) => {
    routeZone.replaceChildren(...zones.map((z) => h("option", { value: z.id, selected: z.id === data.zone_id }, z.name)));
  }).catch((e) => { error.textContent = e.message; });
  const service = input({ placeholder: "http://192.168.1.10:8080" });
  const [routeAccess, routeAccessLabel] = checkbox("field.access");
  const [noTls, noTlsLabel] = checkbox("field.no_tls_verify");
  const routes = data.routes.map((r) => h("div", { class: "service" },
    h("a", { href: `https://${r.hostname}`, target: "_blank", rel: "noreferrer" }, r.hostname),
    " → ", h("code", {}, r.service), " ", r.access ? h("span", { class: "badge" }, "Access") : null, " ",
    button("btn.remove", () => {
      if (window.confirm(t("confirm.remove", { app: r.hostname }))) run("/api/route/remove", { id: r.id });
    }, "danger")));

  const emails = input({ value: data.access_emails.join(", ") });
  const token = input({ type: "password" });
  const [publish, publishLabel] = checkbox("field.publish_panel", data.panel.publish);
  const panelSub = input({ value: data.panel.subdomain });
  const [panelAccess, panelAccessLabel] = checkbox("field.access", data.panel.access);

  $("view").replaceChildren(
    upgradeNotice,
    card("title.services", overwriteLabel, error, services),
    card("title.routes", h("p", { class: "muted" }, t("hint.routes")), routes,
      field("field.subdomain", routeSub), field("field.domain", routeZone),
      field("field.service", service, "hint.service"), routeAccessLabel, noTlsLabel,
      h("div", { class: "row" }, button("btn.add_route", () => run("/api/route/add", {
        subdomain: routeSub.value, zone_id: routeZone.value, service: service.value,
        access: routeAccess.checked, no_tls_verify: noTls.checked, overwrite_dns: overwrite.checked,
      })))),
    card("title.security", field("field.access_emails", emails, "hint.access"),
      field("field.new_api_token", token, "hint.token_saved"),
      publishLabel, field("field.panel_subdomain", panelSub), panelAccessLabel,
      h("div", { class: "row" }, button("btn.save", () => run("/api/settings", {
        access_emails: emails.value, api_token: token.value,
        panel: { publish: publish.checked, subdomain: panelSub.value, access: panelAccess.checked },
      })))),
    card("title.maintenance", h("p", { class: "muted" }, t("hint.maintenance")),
      h("div", { class: "row" },
        button("btn.update", () => { if (window.confirm(t("confirm.update"))) run("/api/update", {}); }),
        button("btn.backup", () => { if (window.confirm(t("confirm.backup"))) run("/api/backup", {}); }, "ghost"),
        button("btn.repair", () => run("/api/repair", {}), "ghost")),
      h("ul", { class: "muted" }, data.backups.map((name) => h("li", {}, `backups/${name}`))),
      upgradeLine, upgradeError),
  );
}

// --- job progress ----------------------------------------------------------
function showJob(job) {
  $("job").hidden = !job.number;
  $("job-title").textContent = t(job.running ? "job.running" : job.error ? "job.failed" : "job.done");
  $("job-log").replaceChildren(...job.log.map((line) => h("li", {}, t(line.key, line.params))));
  $("job-log").scrollTop = $("job-log").scrollHeight;
  $("job-error").textContent = job.error ? t(job.error.key, job.error.params) : "";
  document.querySelectorAll("#view button").forEach((b) => { b.disabled = job.running; });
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
  $("job").scrollIntoView({ behavior: "smooth", block: "nearest" });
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
  const languages = await api("/api/languages");
  $("language").replaceChildren(...Object.entries(languages).map(([code, name]) => h("option", { value: code }, name)));
  $("language").addEventListener("change", async (event) => {
    localStorage.setItem("lang", event.target.value);
    if (csrf) await api("/api/lang", { lang: event.target.value }).catch(() => {});
    await boot();
  });
  $("logout").addEventListener("click", async () => {
    await api("/api/logout", {}).catch(() => {});
    csrf = "";
    await boot();
  });
  await boot();
})();
