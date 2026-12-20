const byId = id => document.getElementById(id);
const root = document.documentElement;
const query = byId("query");
const pureFilter = byId("pureFilter");
const list = byId("packages");
const details = byId("details");
const menu = byId("menu");
const notice = byId("notice");
const versions = byId("versions");
const toast = byId("toast");
const params = new URLSearchParams(location.search);

function read(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}

function save(key, value) {
  try { localStorage.setItem(key, value); } catch { /* Storage can be unavailable. */ }
}

let language = [params.get("lang"), read("lin-site-lang")].find(value => value === "en" || value === "zh")
  ?? (navigator.language.startsWith("zh") ? "zh" : "en");
const t = (zh, en) => language === "zh" ? zh : en;
const summary = pkg => t(pkg.description_zh, pkg.description) || pkg.description || pkg.description_zh || "";
function importAlias(pkg) {
  const name = pkg.name.split("/")[1];
  return /^[a-z_][a-z0-9_]*$/.test(name) && !["core", "std"].includes(name)
    ? "" : "lib_" + name.replaceAll("-", "_").slice(0, 60);
}
function addCommand(pkg) {
  const name = importAlias(pkg);
  const alias = name ? " --as " + name : "";
  const version = pkg.vers.split("+")[0].includes("-") ? " --version " + pkg.vers : "";
  return "lin add " + pkg.name + alias + version;
}
const template = id => byId(id).content.firstElementChild.cloneNode(true);
function dependency(pkg) {
  const key = JSON.stringify(pkg.name);
  const version = JSON.stringify(pkg.vers);
  const alias = importAlias(pkg);
  return alias ? `${alias} = { pkg = ${key}, version = ${version} }` : `${key} = ${version}`;
}
let catalog;
let pureOnly = params.get("pure") === "1";
let failed = false;
let request;
let toastTimer;

function setTheme(theme) {
  root.dataset.theme = theme;
  const dark = theme === "dark";
  byId("theme").querySelector("use").setAttribute("href", dark ? "#sun" : "#moon");
  byId("theme").setAttribute("aria-label", dark ? t("切换到浅色", "Use light theme") : t("切换到深色", "Use dark theme"));
}

function translate() {
  root.lang = t("zh-CN", "en");
  document.title = t("Lin 包索引", "Lin Packages");
  for (const el of document.querySelectorAll("[data-en]")) {
    el.dataset.zh ??= el.textContent;
    el.textContent = t(el.dataset.zh, el.dataset.en);
  }
  query.placeholder = t("搜索包名、仓库所有者或关键词", "Package, owner or keyword");
  query.setAttribute("aria-label", query.placeholder);
  pureFilter.title = t("仅显示无 FFI 的纯 Lin 包", "Show pure-Lin packages without FFI only");
  pureFilter.setAttribute("aria-pressed", String(pureOnly));
  menu.setAttribute("aria-label", t("导航菜单", "Navigation menu"));
  byId("language").setAttribute("aria-label", t("Switch to English", "切换至中文"));
  for (const button of document.querySelectorAll(".close")) button.setAttribute("aria-label", t("关闭", "Close"));
  setTheme(read("lin-doc-theme") ?? root.dataset.theme ?? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
  renderList();
}

byId("theme").addEventListener("click", () => {
  setTheme(root.dataset.theme === "light" ? "dark" : "light");
  save("lin-doc-theme", root.dataset.theme);
});

byId("language").addEventListener("click", () => {
  language = t("en", "zh");
  save("lin-site-lang", language);
  if (params.has("lang")) updateQuery();
  translate();
});

function toggleMenu(open) {
  menu.setAttribute("aria-expanded", String(open));
  menu.querySelector("use").setAttribute("href", open ? "#close" : "#menu-bars");
}
menu.addEventListener("click", () => toggleMenu(menu.getAttribute("aria-expanded") !== "true"));
document.addEventListener("click", event => {
  if (!menu.contains(event.target)) toggleMenu(false);
});
document.addEventListener("focusin", event => {
  if (event.target !== menu && !byId("navigation").contains(event.target)) toggleMenu(false);
});
matchMedia("(max-width: 960px)").addEventListener("change", () => toggleMenu(false));

function setCopyLabel(button) {
  const code = button.querySelector("code").textContent;
  button.setAttribute("aria-label", t("复制 ", "Copy ") + code);
  button.title = t("复制到剪贴板", "Copy to clipboard");
}

document.addEventListener("click", async event => {
  const button = event.target.closest("[data-copy]");
  if (!button) return;
  const text = button === byId("shareLink")
    ? location.origin + location.pathname + location.hash
    : button.querySelector("code").textContent;
  // A modal makes the rest of the document inert, including the usual status area.
  (button.closest("dialog") ?? document.body).append(toast);
  try {
    await navigator.clipboard.writeText(text);
    toast.textContent = t("已复制到剪贴板", "Copied to clipboard");
  } catch {
    toast.textContent = t("无法访问剪贴板，请手动复制", "Clipboard unavailable. Please copy manually.");
  }
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.textContent = ""; }, 1800);
});

// A package opened from the list should dismiss back to the same filtered results.
// Opening a shared #owner/name URL directly has no catalog history entry to go back to.
list.addEventListener("click", event => {
  const link = event.target.closest("a");
  if (!link || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
  event.preventDefault();
  history.pushState({ fromCatalog: true }, "", link.href);
  openPackage();
});

function updateQuery() {
  const url = new URL(location.href);
  if (query.value.trim()) url.searchParams.set("q", query.value.trim());
  else url.searchParams.delete("q");
  if (pureOnly) url.searchParams.set("pure", "1");
  else url.searchParams.delete("pure");
  if (params.has("lang")) url.searchParams.set("lang", language);
  history.replaceState(null, "", url);
}

query.addEventListener("input", () => {
  updateQuery();
  renderList();
});
pureFilter.addEventListener("click", () => {
  pureOnly = !pureOnly;
  pureFilter.setAttribute("aria-pressed", String(pureOnly));
  updateQuery();
  renderList();
});
byId("clear").addEventListener("click", () => {
  query.value = "";
  pureOnly = false;
  pureFilter.setAttribute("aria-pressed", "false");
  updateQuery();
  renderList();
  query.focus();
});
document.addEventListener("keydown", event => {
  if (event.isComposing || event.altKey || document.querySelector("dialog[open]")) return;
  if (event.key === "Escape" && menu.getAttribute("aria-expanded") === "true") {
    toggleMenu(false);
    menu.focus();
  } else if (event.target === query && event.key === "Enter") {
    event.preventDefault();
    list.querySelector(".package-link")?.click();
  } else if ((event.ctrlKey || event.metaKey) ? event.key.toLowerCase() === "k" : event.key === "/" && event.target !== query) {
    event.preventDefault();
    query.focus();
    query.select();
  }
});

function renderPackage(pkg) {
  const row = template("packageTemplate");
  const [owner, name] = pkg.name.split("/");
  const hash = Array.from(pkg.name).reduce((n, c) => (n * 31 + c.charCodeAt(0)) >>> 0, 0);
  row.querySelector(".badge").dataset.color = (hash >> 7) & 3;
  row.querySelector(".owner").textContent = owner + "/";
  row.querySelector("strong").textContent = name;
  const pureTag = row.querySelector(".pure-tag");
  pureTag.hidden = !pkg.pure;
  if (pkg.pure) pureTag.title = t("纯 Lin（无 FFI 依赖）", "Pure Lin (no FFI)");
  for (const link of row.querySelectorAll("a")) {
    link.href = "#" + pkg.name;
    link.setAttribute("aria-haspopup", "dialog");
    link.title = t("查看版本记录", "View version history");
  }
  row.querySelector(".versions span").textContent = "v" + pkg.vers;
  row.querySelector(".versions").setAttribute("aria-label", pkg.name + t(" 的版本记录", " version history"));
  row.querySelector("p").textContent = summary(pkg);
  row.querySelector("code").textContent = addCommand(pkg);
  setCopyLabel(row.querySelector(".snippet"));
  return row;
}

function renderList() {
  const terms = query.value.toLowerCase().split(/\s+/).filter(Boolean);
  const matches = catalog?.filter(pkg => (!pureOnly || pkg.pure) && terms.every(term => pkg.search.includes(term))) ?? [];
  byId("label").textContent = (terms.length || pureOnly) ? t("搜索结果", "Results") : t("全部包", "All packages");
  byId("count").hidden = !catalog;
  byId("count").textContent = matches.length;
  list.replaceChildren(...matches.map(renderPackage));
  notice.hidden = matches.length > 0;
  byId("retry").hidden = !failed;
  byId("clear").hidden = !catalog?.length || (!terms.length && !pureOnly);
  if (!notice.hidden) {
    let message = t("正在加载包索引…", "Loading packages…");
    if (failed) message = t("暂时无法加载包索引。", "Could not load the catalog.");
    else if (catalog) message = catalog.length
      ? t("没有匹配的包，换个关键词试试。", "No matches. Try a different search.")
      : t("暂时还没有收录的包。", "No packages have been published yet.");
    notice.querySelector("p").textContent = message;
  }
  const example = matches[0] ?? catalog?.[0];
  byId("manifest").hidden = !example;
  byId("example").textContent = example ? addCommand(example) : "";
  for (const button of document.querySelectorAll("aside .snippet")) setCopyLabel(button);
}

// Read the catalog once. Only an open package needs its individual JSONL records.
async function load(path, signal) {
  const response = await fetch(path, { signal, cache: "no-cache" });
  if (!response.ok) throw new Error(String(response.status));
  return response;
}

async function loadCatalog() {
  failed = false;
  list.setAttribute("aria-busy", "true");
  renderList();
  try {
    const data = await (await load("index.json")).json();
    const validName = /^[a-z0-9][a-z0-9_-]{0,63}\/[a-z0-9][a-z0-9_-]{0,63}$/;
    catalog = data.packages.map(pkg => {
      if (!validName.test(pkg.name) || !pkg.vers) throw new Error("Invalid package record");
      return { ...pkg, search: [pkg.name, pkg.description, pkg.description_zh, pkg.license, pkg.pure ? "pure" : ""].join(" ").toLowerCase() };
    }).sort((a, b) => a.name.localeCompare(b.name));
    if (data.generated) {
      byId("updated").hidden = false;
      byId("updated").querySelector("time").textContent = data.generated;
    }
  } catch {
    failed = true;
  }
  list.setAttribute("aria-busy", "false");
  renderList();
  if (catalog) openPackage();
}

function repository(git) {
  if (!git || !/^https?:\/\//i.test(git)) return null;
  return git.replace(/\.git\/?$/, "");
}

function renderVersion(entry, pkg) {
  const row = template("versionTemplate");
  row.querySelector("strong").textContent = "v" + entry.vers;
  row.querySelector("code").textContent = dependency(entry);
  setCopyLabel(row.querySelector("button"));
  const link = row.querySelector("a");
  const repo = repository(entry.git || pkg.git);
  if (entry.rev && repo) {
    link.href = repo + "/commit/" + encodeURIComponent(entry.rev);
    link.textContent = entry.rev.slice(0, 7);
    link.title = entry.rev;
  } else link.remove();
  return row;
}

async function openPackage() {
  request?.abort();
  const pkg = catalog?.find(item => item.name === location.hash.slice(1));
  if (!pkg) {
    details.close();
    return;
  }
  request = new AbortController();
  const { signal } = request;

  byId("packageTitle").textContent = pkg.name;
  byId("description").textContent = summary(pkg);
  byId("raw").href = "./" + pkg.name;
  const repo = repository(pkg.git);
  byId("repo").hidden = !repo;
  byId("issues").hidden = !repo;
  if (repo) {
    byId("repo").href = repo;
    byId("issues").href = repo + "/issues";
  }
  const pureBadge = byId("pureBadge");
  pureBadge.hidden = !pkg.pure;
  if (pkg.pure) pureBadge.title = t("纯 Lin（无 FFI 依赖）", "Pure Lin (no FFI)");
  byId("license").hidden = !pkg.license;
  byId("license").textContent = pkg.license ?? "";
  byId("retryVersions").hidden = true;
  versions.textContent = t("正在加载版本…", "Loading versions…");
  if (!details.open) details.showModal();
  try {
    const raw = await (await load("./" + pkg.name, signal)).text();
    if (signal.aborted) return;
    const entries = raw.split(/\r?\n/).filter(line => line.trim()).map(line => JSON.parse(line));
    if (!entries.length || entries.some(entry => entry.name !== pkg.name || !entry.vers)) {
      throw new Error("Invalid version records");
    }
    // The catalog chooses the default version. Show other records in reverse publication order.
    const ordered = entries.reverse().sort((a, b) => Number(b.vers === pkg.vers) - Number(a.vers === pkg.vers));
    versions.replaceChildren(...ordered.map(entry => renderVersion(entry, pkg)));
  } catch {
    if (signal.aborted) return;
    versions.textContent = t("暂时无法读取版本记录。", "Could not load the version history.");
    byId("retryVersions").hidden = false;
  }
}

for (const dialog of document.querySelectorAll("dialog")) {
  // A native close event may arrive after the next history navigation.
  // Only dismissals initiated here should change the current URL.
  function dismiss() {
    if (dialog === details) {
      request?.abort();
      if (history.state?.fromCatalog) history.back();
      else history.replaceState(null, "", location.pathname + location.search);
    }
    dialog.close();
  }
  dialog.querySelector(".close").addEventListener("click", dismiss);
  dialog.addEventListener("cancel", event => {
    event.preventDefault();
    dismiss();
  });
  dialog.addEventListener("click", event => {
    if (event.target !== dialog) return;
    const rect = dialog.getBoundingClientRect();
    if (event.clientX < rect.left || event.clientX > rect.right ||
        event.clientY < rect.top || event.clientY > rect.bottom) dismiss();
  });
}
byId("publish").addEventListener("click", () => byId("publishDialog").showModal());
byId("retry").addEventListener("click", loadCatalog);
byId("retryVersions").addEventListener("click", openPackage);
window.addEventListener("hashchange", openPackage);

query.value = params.get("q") ?? "";
translate();
loadCatalog();
load("config.json").then(response => response.json()).then(config => {
  const button = byId("registryUrl");
  button.querySelector("code").textContent = config.dl;
  button.hidden = false;
  setCopyLabel(button);
}).catch(() => { document.querySelector(".registry").hidden = true; });
