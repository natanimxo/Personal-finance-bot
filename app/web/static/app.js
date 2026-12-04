/* Expense Tracker Mini App. Plain JS, no build step.
   Every request carries Telegram's signed initData; the server derives the user from it. */
(() => {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp;
  // In Telegram, initData comes from telegram-web-app.js. The local preview
  // (scripts/preview_app.py) passes it in the URL hash the same way Telegram does.
  const initData = (tg && tg.initData) || new URLSearchParams(location.hash.slice(1)).get("tgWebAppData") || "";
  const insideTelegram = !!(tg && tg.initData && tg.platform && tg.platform !== "unknown");
  const screen = document.getElementById("screen");
  const tabs = document.getElementById("tabs");
  const fallbackMain = document.getElementById("fallback-main");
  const toastEl = document.getElementById("toast");

  if (insideTelegram) document.documentElement.classList.add("tg");

  const state = { me: null, period: "week", route: "home", currency: "" };  // the user's own; "" until picked

  // ---------------------------------------------------------------- language
  // Every label comes from the server (app.* in app/strings.py and app/locales/). The few
  // below are only for when the server can't be reached at all.
  let L = { lang: "en", dir: "ltr", decimal: ".", group: ",", languages: [],
    strings: { wrong: "Something went wrong", please_try_again: "Please try again.", try_again: "Try again" } };

  const T = (name, vars = {}) => String(L.strings[name] ?? name).replace(/\{(\w+)\}/g, (m, k) => (k in vars ? vars[k] : m));
  const dateLocale = () => (L.lang === "ar" ? "ar-u-nu-latn" : L.lang);

  function setDirection(lang) {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
  }

  function setLanguage(data) {
    L = { lang: data.lang, dir: data.dir, decimal: data.decimal, group: data.group, strings: data.strings, languages: data.languages };
    setDirection(data.lang);
    const names = { home: "tab_home", transactions: "tab_history", budgets: "tab_budgets", income: "tab_income", settings: "tab_settings" };
    tabs.querySelectorAll("button[data-route]").forEach((b) => (b.lastElementChild.textContent = T(names[b.dataset.route])));
  }

  function telegramLanguage() {
    try {
      return JSON.parse(new URLSearchParams(initData).get("user")).language_code || "";
    } catch (_) { return ""; }
  }

  // An amount in a text box, with the language's decimal mark.
  const inputAmount = (minor) => (minor / 100).toFixed(2).replace(".", L.decimal);

  // ---------------------------------------------------------------- helpers
  function h(tag, attrs = {}, ...children) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") el.className = v;
      else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else if (k === "text") el.textContent = v;
      else el.setAttribute(k, v === true ? "" : v);
    }
    for (const c of children.flat()) {
      if (c === null || c === undefined || c === false) continue;
      el.append(c instanceof Node ? c : document.createTextNode(String(c)));
    }
    return el;
  }

  // Same format as the bot (app/services/money.py): "USD 1,500", "USD 1,500.50", "−USD 200",
  // or just "1,500" before the user has picked a currency.
  function money(minor, { sign = false } = {}) {
    const abs = Math.abs(minor);
    const whole = String(Math.floor(abs / 100)).replace(/\B(?=(\d{3})+(?!\d))/g, L.group);
    const text = whole + (abs % 100 ? L.decimal + String(abs % 100).padStart(2, "0") : "");
    const prefix = sign ? (minor > 0 ? "+" : minor < 0 ? "−" : "") : (minor < 0 ? "−" : "");
    const out = `${prefix}${state.currency ? state.currency + " " : ""}${text}`;
    return L.dir === "rtl" ? `\u2066${out}\u2069` : out;   // keep sign, currency and digits in order
  }

  function haptic(kind) {
    try { tg && tg.HapticFeedback && tg.HapticFeedback.notificationOccurred(kind); } catch (_) {}
  }

  let undoAction = null;  // id of the entry a quick add just created
  let toastTimer;
  function toast(text, kind = "") {
    toastEl.replaceChildren(document.createTextNode(text));
    if (undoAction) {
      const id = undoAction;
      undoAction = null;
      toastEl.append(h("button", { class: "toast-action", onclick: async () => {
        toastEl.hidden = true;
        try { await api(`/api/transactions/${id}`, { method: "DELETE" }); toast(T("undone")); go(state.route); }
        catch (err) { toast(err.message); }
      } }, T("undo")));
    }
    toastEl.className = "toast " + kind;
    toastEl.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (toastEl.hidden = true), kind === "warn" ? 5000 : 2500);
  }

  function confirmDialog(text) {
    return new Promise((resolve) => {
      if (insideTelegram && tg.showConfirm) tg.showConfirm(text, resolve);
      else resolve(window.confirm(text));
    });
  }

  function localDay(isoDate) {  // "2026-11-22" -> "Sun, Nov 22, 2026"
    const [y, m, d] = isoDate.split("-").map(Number);
    return new Date(y, m - 1, d).toLocaleDateString(dateLocale(), { weekday: "short", day: "numeric", month: "short", year: "numeric" });
  }

  function todayIso() {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  }

  function categoryLabel(type, key) {
    const list = (state.me && state.me.categories[type]) || [];
    const found = list.find((c) => c.key === key);
    return found ? found.label : key;
  }

  function warningText(w) {
    if (!w) return "";
    const used = `${money(w.spent_minor)} / ${money(w.limit_minor)}`;
    return T(w.level === "over" ? "over_budget" : "near_budget", { label: w.label, used, percent: w.percent });
  }

  // Opens a link. A plain <a href> to t.me often does nothing inside a Mini App, so inside Telegram a
  // t.me link goes through openTelegramLink, then openLink; anywhere else (or if all throw) window.open.
  function openLink(url) {
    if (insideTelegram) {
      const isTelegram = /^https?:\/\/(t|telegram)\.me\//i.test(url);
      for (const open of isTelegram ? [tg.openTelegramLink, tg.openLink] : [tg.openLink]) {
        if (typeof open !== "function") continue;
        try { open.call(tg, url); return; } catch (e) { /* try the next way */ }
      }
    }
    window.open(url, "_blank", "noopener");
  }

  // A banner for every budget at 80% or more (the biggest first, at most three).
  function budgetBanner(budgets) {
    const hot = (budgets || []).filter((b) => b.limit_minor && b.spent_minor / b.limit_minor >= 0.8)
      .sort((a, b) => b.spent_minor / b.limit_minor - a.spent_minor / a.limit_minor).slice(0, 3);
    if (!hot.length) return null;
    return h("div", { class: "banner", role: "alert" }, hot.map((b) => {
      const pct = Math.round((b.spent_minor / b.limit_minor) * 100);
      const name = b.label.replace(/^[^\p{L}\p{N}]+/u, "");   // the name without its emoji
      return h("div", {}, T(pct > 100 ? "banner_over" : "banner_near", { name, percent: pct }));
    }));
  }

  // ---------------------------------------------------------------- API
  class ApiError extends Error {
    constructor(status, body) {
      super((body && (body.error || (body.detail && body.detail.error))) || T("request_failed", { status }));
      this.status = status;
      this.body = body;
    }
  }

  async function api(path, { method = "GET", body } = {}) {
    const res = await fetch(path, {
      method,
      headers: { Authorization: "tma " + initData, ...(body ? { "Content-Type": "application/json" } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
    let data = null;
    try { data = await res.json(); } catch (_) {}
    if (!res.ok) throw new ApiError(res.status, data);
    return data;
  }

  // ---------------------------------------------------------------- Main / Back buttons
  let mainHandler = null;
  function setMainButton(text, handler) {
    mainHandler = handler;
    if (insideTelegram) {
      tg.MainButton.offClick(onMain);
      if (!text) return tg.MainButton.hide();
      tg.MainButton.setText(text);
      tg.MainButton.onClick(onMain);
      tg.MainButton.show();
    } else {
      fallbackMain.hidden = !text;
      fallbackMain.textContent = text || "";
      document.body.classList.toggle("has-fallback", !!text);
    }
  }
  function onMain() { if (mainHandler) mainHandler(); }
  fallbackMain.addEventListener("click", onMain);

  function setMainBusy(busy) {
    if (insideTelegram) busy ? tg.MainButton.showProgress(false) : tg.MainButton.hideProgress();
    else fallbackMain.disabled = busy;
  }

  let backHandler = null;
  function setBackButton(handler) {
    backHandler = handler;
    if (!insideTelegram) return;
    handler ? tg.BackButton.show() : tg.BackButton.hide();
  }
  if (tg && tg.BackButton) tg.BackButton.onClick(() => backHandler && backHandler());

  // ---------------------------------------------------------------- routing
  function go(route, params = {}) {
    state.route = route;
    const showTabs = !["add", "edit"].includes(route);
    tabs.hidden = !showTabs;
    document.body.classList.toggle("no-tabs", !showTabs);
    const tab = route === "accounts" ? "settings" : route;   // Accounts lives inside Settings
    tabs.querySelectorAll("button").forEach((b) =>
      b.setAttribute("aria-current", b.dataset.route === tab ? "page" : "false"));
    setMainButton(null);
    setBackButton(null);
    window.scrollTo(0, 0);
    const view = { home: viewHome, transactions: viewTransactions, add: viewEntry, edit: viewEntry,
                   budgets: viewBudgets, income: viewIncome, accounts: viewAccounts, settings: viewSettings }[route];
    render(view, params);
  }
  tabs.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-route]");
    if (b) go(b.dataset.route);
  });

  async function render(view, params) {
    screen.replaceChildren(h("div", { class: "spinner", "aria-label": T("loading") }));
    try {
      const content = await view(params);
      if (content) screen.replaceChildren(content);
    } catch (err) {
      showError(err);
    }
  }

  function showError(err) {
    console.error(err);
    tabs.hidden = true;
    setMainButton(null);
    if (err instanceof ApiError && err.status === 403 && err.body && err.body.detail && err.body.detail.error === "not_subscribed") {
      // Every text comes from the server's strings file (app/strings.py).
      const d = err.body.detail;
      if (d.lang) setDirection(d.lang);
      const link = d.join_link;
      screen.replaceChildren(h("div", { class: "state join" },
        h("h1", {}, d.title),
        h("p", {}, d.body),
        link ? h("button", { class: "btn", onclick: () => openLink(link) }, d.join_button) : null,
        h("p", {}, h("button", { class: "btn secondary", onclick: () => boot({ recheck: d.not_yet, welcome: d.welcome }) }, d.joined_button))));
      if (state.recheckNote) { toast(state.recheckNote); state.recheckNote = null; }
      return;
    }
    if (err instanceof ApiError && err.status === 401) {
      screen.replaceChildren(h("div", { class: "state" },
        h("div", { class: "big" }, "📱"),
        h("h1", {}, T("open_from_bot")),
        h("p", {}, T(insideTelegram ? "session_expired" : "only_in_telegram"))));
      return;
    }
    screen.replaceChildren(h("div", { class: "state" },
      h("div", { class: "big" }, "⚠️"),
      h("h1", {}, T("wrong")),
      h("p", {}, err.message || T("please_try_again")),
      h("button", { class: "btn", onclick: () => (state.me ? go(state.route) : boot()) }, T("try_again"))));
  }

  // ---------------------------------------------------------------- Home
  async function viewHome() {
    const data = await api(`/api/summary?period=${state.period}`);
    setMainButton(T("add_entry"), () => go("add"));

    const seg = h("div", { class: "seg", role: "group", "aria-label": T("period") },
      ["week", "month"].map((p) => h("button", {
        "aria-pressed": String(state.period === p),
        onclick: () => { state.period = p; go("home"); },
      }, T(p === "week" ? "this_week" : "this_month"))));

    const net = data.net_minor;
    const stats = h("div", { class: "stats" },
      h("div", { class: "stat" }, h("div", { class: "label" }, T("income")), h("div", { class: "value amount income" }, money(data.income_minor))),
      h("div", { class: "stat" }, h("div", { class: "label" }, T("expenses")), h("div", { class: "value" }, money(data.expense_minor))),
      h("div", { class: "stat wide" },
        h("div", {}, h("div", { class: "label" }, T("net")),
          data.savings_rate !== null ? h("div", { class: "note" }, T("savings_rate", { rate: Math.round(data.savings_rate) })) : null),
        h("div", { class: "value amount " + (net < 0 ? "neg" : "income") }, money(net, { sign: true }))));

    const maxCat = Math.max(1, ...data.by_category.map((c) => c.total_minor));
    const spending = data.by_category.length
      ? h("div", { class: "list" }, data.by_category.map((c) => h("div", { class: "bar-row" },
          h("div", { class: "bar-head" }, h("span", {}, c.label), h("span", { class: "amount" }, money(c.total_minor))),
          h("div", { class: "track" }, h("div", { class: "fill", style: `width:${(c.total_minor / maxCat) * 100}%` })))))
      : h("div", { class: "card empty" }, T("no_spending"));

    const withLimits = data.budgets.filter((b) => b.limit_minor);
    const budgetList = withLimits.length
      ? h("div", { class: "list" }, withLimits.map(budgetBar))
      : h("button", { class: "card row", onclick: () => go("budgets") },
          h("span", { class: "main" }, T("set_budget")), h("span", { class: "hint" }, "›"));

    const accounts = h("div", { class: "list" }, data.accounts.filter((a) => !a.archived || a.balance_minor).map((a) => h("div", { class: "row" },
      h("span", { class: "main title" }, a.label, a.is_default ? " ⭐" : ""),
      h("span", { class: "amount " + (a.balance_minor < 0 ? "neg" : "") }, money(a.balance_minor)))));

    const quickInput = h("input", { class: "input", placeholder: T("quick_placeholder"), "aria-label": T("quick_label"),
      enterkeyhint: "done", autocomplete: "off" });
    const quickForm = h("form", { class: "quick", onsubmit: async (e) => {
      e.preventDefault();
      const text = quickInput.value.trim();
      if (!text) return;
      try {
        const res = await api("/api/quick", { method: "POST", body: { text } });
        if (res.draft) { go("add", { draft: res.draft }); return; }
        haptic(res.warning ? "warning" : "success");
        undoAction = res.entry.id;  // set before toast() so this toast gets the Undo button
        toast(res.warning ? warningText(res.warning) : T("added_entry", { category: res.entry.category_label, amount: money(res.entry.amount_minor) }), res.warning ? "warn" : "");
        go("home");
      } catch (err) { haptic("error"); toast(err.message); }
    } }, quickInput, h("button", { class: "btn", type: "submit" }, T("add")));

    return h("div", {}, seg, quickForm, stats,
      h("h2", {}, T("spending_by_category")), spending,
      budgetBanner(withLimits) ? h("div", { style: "margin-top:20px" }, budgetBanner(withLimits)) : null,
      h("h2", {}, T("budgets_this_month")), budgetList,
      h("h2", {}, T("account_balances")), accounts);
  }

  function budgetBar(b) {
    const pct = b.limit_minor ? (b.spent_minor / b.limit_minor) * 100 : 0;
    const cls = pct > 100 ? "over" : pct >= 80 ? "warn" : "";
    return h("div", { class: "bar-row" },
      h("div", { class: "bar-head" }, h("span", {}, b.label),
        h("span", { class: "hint" }, T("of", { spent: money(b.spent_minor), limit: money(b.limit_minor) }))),
      h("div", { class: "track", role: "progressbar", "aria-valuenow": Math.round(pct), "aria-valuemin": 0, "aria-valuemax": 100 },
        h("div", { class: "fill " + cls, style: `width:${Math.min(pct, 100)}%` })));
  }

  // ---------------------------------------------------------------- Transactions
  const filters = { type: "", category: "", account: "", from: "", to: "", q: "" };

  async function viewTransactions() {
    setMainButton(T("add_entry"), () => go("add"));
    const me = state.me;
    const list = h("div");
    const sentinel = h("div", { class: "sentinel" });
    let cursor = null, loading = false, done = false, lastDay = null, dayList = null, total = 0;

    const query = () => {
      const p = new URLSearchParams();
      for (const [k, v] of Object.entries(filters)) if (v) p.set(k, v);
      if (cursor) p.set("cursor", cursor);
      return p.toString();
    };

    async function loadMore() {
      if (loading || done) return;
      loading = true;
      try {
        const data = await api(`/api/transactions?${query()}`);
        for (const e of data.items) {
          const day = localDay(e.date);
          if (day !== lastDay) {
            lastDay = day;
            dayList = h("div", { class: "list" });
            list.append(h("div", { class: "day" }, day), dayList);
          }
          dayList.append(entryRow(e));
          total++;
        }
        cursor = data.next_cursor;
        done = !cursor;
        if (done && total === 0) list.append(h("div", { class: "card empty" }, T(anyFilter() ? "nothing_matches" : "no_transactions")));
      } catch (err) {
        done = true;
        list.append(h("div", { class: "card empty" }, err.message));
      } finally {
        loading = false;
      }
    }

    const typeSeg = h("div", { class: "seg", role: "group", "aria-label": T("type") },
      [["", T("all")], ["expense", T("expenses")], ["income", T("income")], ["transfer", T("transfers")]].map(([v, label]) => h("button", {
        "aria-pressed": String(filters.type === v),
        onclick: () => { filters.type = v; if (v && filters.category && (v === "transfer" || !me.categories[v].some((c) => c.key === filters.category))) filters.category = ""; go("transactions"); },
      }, label)));

    let timer;
    const search = h("input", { class: "input wide", type: "search", placeholder: T("search_notes"), value: filters.q,
      "aria-label": T("search_notes"),
      oninput: (e) => { clearTimeout(timer); timer = setTimeout(() => { filters.q = e.target.value.trim(); go("transactions"); }, 400); } });

    const cats = filters.type === "transfer" ? [] : filters.type ? me.categories[filters.type] : [...me.categories.expense, ...me.categories.income.filter((c) => c.key !== "other")];
    const select = (name, label, options) => h("select", { class: "input", "aria-label": label,
      onchange: (e) => { filters[name] = e.target.value; go("transactions"); } },
      h("option", { value: "" }, label), options.map((o) => h("option", { value: o.key, selected: filters[name] === o.key }, o.label)));
    const date = (name, label) => h("label", { class: "date-field" + (filters[name] ? " filled" : "") },
      h("input", { class: "input", type: "date", value: filters[name], "aria-label": label, title: label,
        onchange: (e) => { filters[name] = e.target.value; go("transactions"); } }),
      h("span", { class: "date-placeholder" }, label));

    const filterBox = h("div", { class: "filters" },
      search, select("category", T("all_categories"), cats),
      select("account", T("all_accounts"), me.accounts.map((a) => ({ key: a.account, label: a.label }))),
      date("from", T("from_date")), date("to", T("to_date")),
      anyFilter() ? h("button", { class: "btn secondary wide", onclick: () => { Object.keys(filters).forEach((k) => (filters[k] = "")); go("transactions"); } }, T("clear_filters")) : null);

    const root = h("div", {}, h("h1", {}, T("history")), typeSeg, filterBox, list, sentinel);
    screen.replaceChildren(root);
    await loadMore();
    const io = new IntersectionObserver((items) => { if (items[0].isIntersecting) loadMore(); }, { rootMargin: "400px" });
    io.observe(sentinel);
    return null;
  }

  function anyFilter() { return Object.values(filters).some(Boolean); }

  function entryRow(e, back = "transactions") {
    const transfer = e.type === "transfer";
    const signed = e.type === "income" ? e.amount_minor : -e.amount_minor;
    return h("button", { class: "row", onclick: () => go("edit", { entry: e, back }) },
      h("span", { class: "main" },
        h("div", { class: "title" }, e.category_label),
        h("div", { class: "sub" }, transfer ? `${e.account_label} ${L.dir === "rtl" ? "←" : "→"} ${e.to_account_label}` : e.account_label,
          e.note ? [" · ", h("bdi", {}, e.note)] : null)),
      h("span", { class: "amount " + (e.type === "income" ? "income" : "") }, transfer ? money(e.amount_minor) : money(signed, { sign: true })));
  }

  // ---------------------------------------------------------------- Add / Edit
  async function viewEntry({ entry, draft, type, back } = {}) {
    const me = state.me;
    const editing = !!entry;
    const start = entry || draft || {};
    const returnTo = back || (editing ? "transactions" : "home");
    const form = {
      type: start.type || type || "expense",
      category: start.category || null,
      account: start.account || me.default_account || "cash",
      note: start.note || "",
      date: start.date || todayIso(),
      to: start.to_account || null,
      repeat: "",
    };
    const lockedType = editing && (entry.type === "transfer" ? "transfer" : "money");  // can't switch in or out of transfer
    setBackButton(() => go(returnTo));

    const amount = h("input", { class: "input amount-input", inputmode: "decimal", autocomplete: "off",
      placeholder: inputAmount(0), "aria-label": T("amount"), value: start.amount_minor ? inputAmount(start.amount_minor) : "" });
    const catBox = h("div", { class: "chips", role: "group", "aria-label": T("category") });
    const drawCats = () => {
      catField.hidden = form.type === "transfer";
      if (form.type === "transfer") return;
      catBox.replaceChildren(...me.categories[form.type].filter((c) => !c.hidden || c.key === form.category).map((c) => h("button", {
      class: "chip", "aria-pressed": String(form.category === c.key),
      onclick: () => { form.category = c.key; drawCats(); },
    }, c.label)));
    };

    const typeSeg = h("div", { class: "seg", role: "group", "aria-label": T("type") });
    const typeOptions = [["expense", T("expense")], ["income", T("income")], ["transfer", T("transfer")]].filter(([v]) =>
      !lockedType || (lockedType === "transfer" ? v === "transfer" : v !== "transfer"));
    const drawType = () => typeSeg.replaceChildren(...typeOptions.map(([v, label]) => h("button", {
      "aria-pressed": String(form.type === v),
      onclick: () => { if (form.type !== v) { form.type = v; form.category = null; drawType(); drawCats(); drawAccounts(); drawRepeat(); } },
    }, label)));

    const accBox = h("div", { class: "chips", role: "group", "aria-label": T("account") });
    const toBox = h("div", { class: "chips", role: "group", "aria-label": T("to_account") });
    const accLabel = h("label", {}, T("account"));
    const chipsFor = (selected, pick, exclude) => me.accounts
      .filter((a) => (!a.archived || a.account === selected) && a.account !== exclude)
      .map((a) => h("button", { class: "chip", "aria-pressed": String(selected === a.account), onclick: () => pick(a.account) },
        a.label, a.is_default && form.type !== "transfer" ? " ⭐" : ""));
    const drawAccounts = () => {
      const transfer = form.type === "transfer";
      accLabel.textContent = T(transfer ? "from" : "account");
      toField.hidden = !transfer;
      if (transfer && form.to === form.account) form.to = null;
      accBox.replaceChildren(...chipsFor(form.account, (k) => { form.account = k; drawAccounts(); }));
      toBox.replaceChildren(...chipsFor(form.to, (k) => { form.to = k; drawAccounts(); }, form.account));
    };

    const counter = h("div", { class: "counter", dir: "ltr" });
    const note = h("textarea", { class: "input", rows: 2, maxlength: 200, placeholder: T("optional"), "aria-label": T("note"), dir: "auto",
      oninput: () => (counter.textContent = `${note.value.length} / 200`) });
    note.value = form.note;
    counter.textContent = `${note.value.length} / 200`;

    const dateInput = h("input", { class: "input", type: "date", value: form.date, max: todayIso(), "aria-label": T("date"),
      onchange: (e) => (form.date = e.target.value || todayIso()) });

    const repeatBox = h("div", { class: "seg", role: "group", "aria-label": T("repeat") });
    const drawRepeat = () => {
      repeatField.hidden = editing || form.type === "transfer";
      repeatBox.replaceChildren(...[["", T("once")], ["weekly", T("weekly")], ["monthly", T("monthly")]].map(([v, label]) => h("button", {
        "aria-pressed": String(form.repeat === v), onclick: () => { form.repeat = v; drawRepeat(); },
      }, label)));
    };
    const repeatField = h("div", { class: "field" }, h("label", {}, T("repeat")), repeatBox);
    const catField = h("div", { class: "field" }, h("label", {}, T("category")), catBox);
    const toField = h("div", { class: "field" }, h("label", {}, T("to")), toBox);
    drawType(); drawCats(); drawAccounts(); drawRepeat();

    async function save() {
      const transfer = form.type === "transfer";
      if (!amount.value.trim()) { toast(T("type_amount")); amount.focus(); return; }
      if (transfer && !form.to) { toast(T("pick_to")); return; }
      if (!transfer && !form.category) { toast(T("pick_category")); return; }
      const body = transfer
        ? { amount: amount.value.trim(), account: form.account, to_account: form.to, note: note.value, date: form.date }
        : { amount: amount.value.trim(), type: form.type, category: form.category, account: form.account,
            note: note.value, date: form.date, ...(!editing && form.repeat ? { repeat: form.repeat } : {}) };
      setMainBusy(true);
      try {
        const res = editing
          ? await api(`/api/transactions/${entry.id}`, { method: "PATCH", body })
          : transfer
            ? await api("/api/transfers", { method: "POST", body: { amount: body.amount, from_account: form.account,
                                                                      to_account: form.to, note: body.note, date: body.date } })
            : await api("/api/transactions", { method: "POST", body });
        haptic(res.warning ? "warning" : "success");
        if (res.warning) toast(warningText(res.warning), "warn");
        else toast(T(editing ? "saved" : res.recurring ? (res.recurring.frequency === "weekly" ? "added_weekly" : "added_monthly") : "added"));
        go(returnTo);
      } catch (err) {
        haptic("error");
        toast(err.message);
      } finally {
        setMainBusy(false);
      }
    }
    setMainButton(T(editing ? "save_changes" : "save"), save);

    async function remove() {
      if (!(await confirmDialog(T("delete_confirm")))) return;
      try {
        await api(`/api/transactions/${entry.id}`, { method: "DELETE" });
        haptic("success");
        toast(T("deleted"));
        go(returnTo);
      } catch (err) { toast(err.message); }
    }

    const view = h("div", {},
      h("h1", {}, T(editing ? "edit_entry" : form.type === "income" ? "new_income" : form.type === "transfer" ? "new_transfer" : "new_entry")),
      typeSeg,
      h("div", { class: "field" }, h("label", {}, T("amount"), state.currency ? ` (${state.currency})` : ""), amount),
      catField,
      h("div", { class: "field" }, accLabel, accBox),
      toField,
      h("div", { class: "field" }, h("label", {}, T("date")), dateInput),
      repeatField,
      h("div", { class: "field" }, h("label", {}, T("note")), note, counter),
      editing ? h("p", { class: "hint" }, T("logged_at", { when: new Date(entry.created_at).toLocaleString(dateLocale()) })) : null,
      editing ? h("button", { class: "btn danger", onclick: remove }, T("delete_entry")) : null);
    if (!editing && !draft) setTimeout(() => amount.focus(), 50);
    if (draft) toast(T("pick_to_finish"));
    return view;
  }

  // ---------------------------------------------------------------- Income
  async function viewIncome() {
    const data = await api(`/api/income?period=${state.period}`);
    const addIncome = () => go("add", { type: "income", back: "income" });   // the button on the page

    const seg = h("div", { class: "seg", role: "group", "aria-label": T("period") },
      ["week", "month"].map((p) => h("button", {
        "aria-pressed": String(state.period === p),
        onclick: () => { state.period = p; go("income"); },
      }, T(p === "week" ? "this_week" : "this_month"))));

    const span = state.period === "week" ? "week" : "month";
    const pct = data.change_percent;
    const change = pct === null
      ? (data.total_minor ? T(`nothing_last_${span}`) : "")
      : pct === 0 ? T(`same_last_${span}`) : T(`vs_last_${span}`, { change: `${pct > 0 ? "+" : "−"}${Math.abs(pct)}` });
    const total = h("div", { class: "stats" },
      h("div", { class: "stat wide" },
        h("div", {}, h("div", { class: "label" }, T("total_income")),
          change ? h("div", { class: "note change " + (pct > 0 ? "up" : pct < 0 ? "down" : "") }, change) : null),
        h("div", { class: "value amount income" }, money(data.total_minor))));

    const maxSource = Math.max(1, ...data.by_source.map((s) => s.total_minor));
    const sources = data.by_source.length
      ? h("div", { class: "list" }, data.by_source.map((s) => h("div", { class: "bar-row" },
          h("div", { class: "bar-head" }, h("span", {}, s.label),
            h("span", { class: "amount" }, money(s.total_minor), h("span", { class: "hint" }, ` · ${s.percent}%`))),
          h("div", { class: "track" }, h("div", { class: "fill income", style: `width:${(s.total_minor / maxSource) * 100}%` })))))
      : h("div", { class: "card empty" }, T("no_income"));

    // Income entries of the period, newest first, by day; more load as you scroll.
    const list = h("div");
    const sentinel = h("div", { class: "sentinel" });
    let cursor = null, loading = false, done = false, lastDay = null, dayList = null, count = 0;
    async function loadMore() {
      if (loading || done) return;
      loading = true;
      try {
        const p = new URLSearchParams({ type: "income", from: data.from_date });
        if (cursor) p.set("cursor", cursor);
        const page = await api(`/api/transactions?${p}`);
        for (const e of page.items) {
          const day = localDay(e.date);
          if (day !== lastDay) {
            lastDay = day;
            dayList = h("div", { class: "list" });
            list.append(h("div", { class: "day" }, day), dayList);
          }
          dayList.append(entryRow(e, "income"));
          count++;
        }
        cursor = page.next_cursor;
        done = !cursor;
        if (done && count === 0) list.append(h("div", { class: "card empty" }, T("no_income_entries")));
      } catch (err) {
        done = true;
        list.append(h("div", { class: "card empty" }, err.message));
      } finally {
        loading = false;
      }
    }

    const root = h("div", {}, h("h1", {}, T("income")), seg, total,
      h("button", { class: "btn wide add-income", onclick: addIncome }, T("add_income")),
      h("h2", {}, T("by_source")), sources,
      h("h2", {}, T("entries")), list, sentinel);
    screen.replaceChildren(root);
    await loadMore();
    const io = new IntersectionObserver((items) => { if (items[0].isIntersecting) loadMore(); }, { rootMargin: "400px" });
    io.observe(sentinel);
    return null;
  }

  // ---------------------------------------------------------------- Budgets
  async function viewBudgets() {
    const data = await api("/api/budgets");
    const list = h("div", { class: "list" });
    const banner = h("div");
    let open = null;

    function draw() {
      banner.replaceChildren(...[budgetBanner(data.budgets)].filter(Boolean));
      list.replaceChildren(...data.budgets.map((b) => {
        const head = h("button", { class: "row", onclick: () => { open = open === b.category ? null : b.category; draw(); } },
          h("span", { class: "main" },
            h("div", { class: "title" }, b.label),
            h("div", { class: "sub" }, b.limit_minor ? T("of_this_month", { spent: money(b.spent_minor), limit: money(b.limit_minor) }) : T("no_limit", { spent: money(b.spent_minor) }))),
          h("span", { class: "hint" }, open === b.category ? "▴" : "▾"));
        const parts = [head];
        if (b.limit_minor) parts.push(h("div", { style: "padding:0 16px 12px" }, budgetBar(b).lastChild));
        if (open === b.category) {
          const input = h("input", { class: "input", inputmode: "decimal", placeholder: T("monthly_limit"),
            value: b.limit_minor ? inputAmount(b.limit_minor) : "", "aria-label": T("monthly_limit_for", { label: b.label }) });
          const save = async (limit) => {
            try {
              const res = await api("/api/budgets", { method: "PUT", body: { category: b.category, limit } });
              data.budgets = res.budgets;
              open = null;
              haptic("success");
              toast(T(limit ? "budget_saved" : "budget_removed"));
              draw();
            } catch (err) { toast(err.message); }
          };
          parts.push(h("div", { class: "inline-edit" }, input,
            h("button", { class: "btn", onclick: () => save(input.value.trim() || null) }, T("save")),
            b.limit_minor ? h("button", { class: "btn secondary", onclick: () => save(null) }, T("remove")) : null));
          setTimeout(() => input.focus(), 30);
        }
        return h("div", {}, ...parts);
      }));
    }
    draw();
    return h("div", {}, h("h1", {}, T("budgets")),
      h("p", { class: "hint" }, T("budgets_hint")), banner, list);
  }

  // ---------------------------------------------------------------- Accounts
  async function viewAccounts() {
    let data = await api("/api/accounts");
    setBackButton(() => go("settings"));
    const root = h("div");
    let editing = null;  // key of the account being renamed

    async function change(request, done) {
      try {
        data = await request();
        state.me.accounts = data.accounts;
        state.me.default_account = data.default_account;
        editing = null;
        haptic("success");
        if (done) toast(done);
        draw();
      } catch (err) { haptic("error"); toast(err.message); }
    }

    function accountRow(a) {
      if (editing === a.account) {
        const input = h("input", { class: "input", value: a.label, maxlength: 30, "aria-label": T("account_name") });
        setTimeout(() => input.focus(), 30);
        return h("div", { class: "row" }, h("div", { class: "inline-edit", style: "padding:0;flex:1" }, input,
          h("button", { class: "btn", onclick: () => change(() => api(`/api/accounts/${a.account}`, { method: "PATCH", body: { name: input.value } }), T("renamed")) }, T("save")),
          h("button", { class: "btn secondary", onclick: () => { editing = null; draw(); } }, "✕")));
      }
      const actions = a.archived
        ? [h("button", { class: "btn secondary", onclick: () => change(() => api(`/api/accounts/${a.account}`, { method: "PATCH", body: { archived: false } }), T("restored")) }, T("restore"))]
        : [
            a.is_default ? null : h("button", { class: "chip", title: T("make_default"), "aria-label": T("make_default_of", { label: a.label }),
              onclick: () => change(() => api("/api/accounts", { method: "PUT", body: { default_account: a.account } }), T("default_set")) }, "⭐"),
            h("button", { class: "chip", "aria-label": T("rename_of", { label: a.label }), onclick: () => { editing = a.account; draw(); } }, "✏️"),
            h("button", { class: "chip", "aria-label": T("archive_of", { label: a.label }), onclick: async () => {
              if (await confirmDialog(T("archive_confirm", { label: a.label })))
                change(() => api(`/api/accounts/${a.account}`, { method: "PATCH", body: { archived: true } }), T("archived_toast"));
            } }, "🗄️"),
          ];
      return h("div", { class: "row" },
        h("span", { class: "main" },
          h("div", { class: "title" }, a.label, a.is_default ? " ⭐" : ""),
          h("div", { class: "sub amount " + (a.balance_minor < 0 ? "neg" : "") }, money(a.balance_minor))),
        ...actions);
    }

    function draw() {
      const active = data.accounts.filter((a) => !a.archived);
      const archived = data.accounts.filter((a) => a.archived);
      const newName = h("input", { class: "input", placeholder: T("new_account_placeholder"), maxlength: 30, "aria-label": T("new_account_name") });
      root.replaceChildren(...[
        h("button", { class: "link back", onclick: () => go("settings") }, `‹ ${T("settings")}`),
        h("h1", {}, T("accounts")),
        h("p", { class: "hint" }, T("accounts_hint")),
        h("div", { class: "list" }, active.map(accountRow)),
        active.length > 1 ? h("button", { class: "btn secondary wide", onclick: () => go("add", { type: "transfer", back: "accounts" }) },
          T("transfer_between")) : null,
        h("form", { class: "quick", onsubmit: (e) => { e.preventDefault(); if (newName.value.trim()) change(() => api("/api/accounts", { method: "POST", body: { name: newName.value } }), T("account_added")); } },
          newName, h("button", { class: "btn", type: "submit" }, T("add"))),
        archived.length ? h("h2", {}, T("archived")) : null,
        archived.length ? h("div", { class: "list" }, archived.map(accountRow)) : null,
      ].filter(Boolean));   // replaceChildren would print a null as the text "null"
    }
    draw();
    return root;
  }

  // ---------------------------------------------------------------- Settings
  // Every IANA zone the phone knows, for the timezone picker (older webviews: a short list).
  function allZones(current) {
    let zones = [];
    try { zones = Intl.supportedValuesOf("timeZone"); } catch (_) { zones = []; }
    if (!zones.length) zones = ["UTC", "Europe/London", "Europe/Berlin", "Africa/Lagos", "Africa/Nairobi", "Asia/Dubai",
      "Asia/Kolkata", "Asia/Shanghai", "Asia/Tokyo", "Australia/Sydney", "America/New_York", "America/Chicago",
      "America/Los_Angeles", "America/Sao_Paulo"];
    if (!zones.includes("UTC")) zones = ["UTC", ...zones];
    return current && !zones.includes(current) ? [current, ...zones] : zones;
  }

  function phoneZone() {
    try { return Intl.DateTimeFormat().resolvedOptions().timeZone || ""; } catch (_) { return ""; }
  }

  async function viewSettings() {
    const s = state.me.settings;
    const recurringList = h("div", { class: "list" });
    const loadRecurring = async () => {
      const { recurring } = await api("/api/recurring");
      recurringList.replaceChildren(...(recurring.length ? recurring.map((r) => h("div", { class: "row" },
        h("span", { class: "main" },
          h("div", { class: "title" }, `${r.category_label} · ${money(r.type === "income" ? r.amount_minor : -r.amount_minor, { sign: true })}`),
          h("div", { class: "sub" }, `${T(r.frequency === "weekly" ? "every_week" : "every_month")} · ${T("next_on", { day: localDay(r.next_date) })}`,
          r.note ? [" · ", h("bdi", {}, r.note)] : null)),
        h("button", { class: "btn secondary", "aria-label": T("stop_repeating"), onclick: async () => {
          if (!(await confirmDialog(T("stop_confirm")))) return;
          try { await api(`/api/recurring/${r.id}`, { method: "DELETE" }); toast(T("stopped")); loadRecurring(); }
          catch (err) { toast(err.message); }
        } }, T("stop")))) : [h("div", { class: "empty" }, T("nothing_repeats"))]));
    };
    loadRecurring().catch((err) => recurringList.replaceChildren(h("div", { class: "empty" }, err.message)));

    // Categories: add, rename, hide / show, per type. Hidden ones keep their past entries in summaries.
    const categoryBox = h("div");
    let catType = "expense", renaming = null;
    const saveCats = async (request, done) => {
      try {
        const res = await request();
        state.me.categories = res.categories;
        renaming = null;
        haptic("success");
        toast(done);
        drawCategories();
      } catch (err) { haptic("error"); toast(err.message); }
    };
    function drawCategories() {
      const list = state.me.categories[catType];
      const rows = list.map((c) => {
        if (renaming === c.key) {
          const input = h("input", { class: "input", value: c.label, maxlength: 30, "aria-label": T("category_name") });
          setTimeout(() => input.focus(), 30);
          return h("div", { class: "row" }, h("div", { class: "inline-edit", style: "padding:0;flex:1" }, input,
            h("button", { class: "btn", onclick: () => saveCats(() => api(`/api/categories/${catType}/${c.key}`, { method: "PATCH", body: { name: input.value } }), T("renamed")) }, T("save")),
            h("button", { class: "btn secondary", onclick: () => { renaming = null; drawCategories(); } }, "✕")));
        }
        return h("div", { class: "row" },
          h("span", { class: "main title" + (c.hidden ? " hint" : "") }, c.label, c.hidden ? ` ${T("hidden_mark")}` : ""),
          c.hidden ? null : h("button", { class: "chip", "aria-label": T("rename_of", { label: c.label }), onclick: () => { renaming = c.key; drawCategories(); } }, "✏️"),
          h("button", { class: "chip", "aria-label": T(c.hidden ? "show_of" : "hide_of", { label: c.label }),
            onclick: () => saveCats(() => api(`/api/categories/${catType}/${c.key}`, { method: "PATCH", body: { hidden: !c.hidden } }), T(c.hidden ? "visible_again" : "hidden_toast")) },
            c.hidden ? "👁️" : "🙈"));
      });
      const newName = h("input", { class: "input", placeholder: T(catType === "expense" ? "new_category_expense" : "new_category_income"), maxlength: 30, "aria-label": T("new_category_name") });
      categoryBox.replaceChildren(
        h("div", { class: "seg", role: "group", "aria-label": T("category_type"), style: "margin-bottom:8px" },
          [["expense", T("expenses")], ["income", T("income")]].map(([v, label]) => h("button", {
            "aria-pressed": String(catType === v), onclick: () => { catType = v; renaming = null; drawCategories(); } }, label))),
        h("div", { class: "list" }, rows),
        h("form", { class: "quick", onsubmit: (e) => { e.preventDefault(); if (newName.value.trim()) saveCats(() => api("/api/categories", { method: "POST", body: { type: catType, name: newName.value } }), T("category_added")); } },
          newName, h("button", { class: "btn", type: "submit" }, T("add"))));
    }
    drawCategories();
    const common = state.me.currencies || [];
    const options = !s.currency ? ["", ...common] : common.includes(s.currency) ? common : [s.currency, ...common];
    const currency = h("select", { class: "input", "aria-label": T("currency"), onchange: (e) => e.target.value && update({ currency: e.target.value }) },
      options.map((c) => h("option", { value: c, selected: c === (s.currency || "") }, c || T("pick"))));
    const zone = h("select", { class: "input", "aria-label": T("timezone"), onchange: (e) => update({ timezone: e.target.value }) },
      allZones(s.timezone).map((z) => h("option", { value: z, selected: z === s.timezone }, z.replace(/_/g, " "))));
    const recap = h("input", { type: "checkbox", checked: s.recap_enabled, onchange: (e) => update({ recap_enabled: e.target.checked }) });
    const monthly = h("input", { type: "checkbox", checked: s.monthly_recap_enabled, onchange: (e) => update({ monthly_recap_enabled: e.target.checked }) });
    const news = h("input", { type: "checkbox", checked: s.news_enabled, onchange: (e) => update({ news_enabled: e.target.checked }) });

    const language = h("select", { class: "input", "aria-label": T("language"), onchange: async (e) => {
      try {
        await api("/api/settings", { method: "PUT", body: { language: e.target.value } });
        state.me = await api("/api/me");   // labels, category and account names, direction
        setLanguage(state.me);
        haptic("success");
        toast(T("saved"));
      } catch (err) { toast(err.message); }
      go("settings");
    } }, L.languages.map((l) => h("option", { value: l.code, selected: l.code === L.lang }, l.name)));

    async function update(change) {
      try {
        const res = await api("/api/settings", { method: "PUT", body: change });
        state.me.settings = res.settings;
        state.currency = res.settings.currency || "";
        haptic("success");
        toast(T("saved"));
      } catch (err) { toast(err.message); go("settings"); }
    }

    const accountsRow = h("button", { class: "row", onclick: () => go("accounts") },
      h("span", { class: "main" }, h("div", { class: "title" }, `🏦 ${T("accounts")}`),
        h("div", { class: "sub" }, T("accounts_sub"))),
      h("span", { class: "hint" }, "›"));

    return h("div", {}, h("h1", {}, T("settings")),
      h("div", { class: "list" }, accountsRow),
      h("h2", {}, T("preferences")),
      h("div", { class: "list" },
        h("label", { class: "row" }, h("span", { class: "main" }, `🌐 ${T("language")}`), h("span", { style: "width:140px" }, language)),
        h("label", { class: "row" }, h("span", { class: "main" }, T("currency")), h("span", { style: "width:120px" }, currency)),
        h("label", { class: "row" }, h("span", { class: "main" }, h("div", {}, T("timezone")),
          h("div", { class: "sub" }, T("timezone_sub"))),
          h("span", { style: "width:170px" }, zone)),
        h("label", { class: "row" }, h("span", { class: "main" }, h("div", {}, T("weekly_recap")),
          h("div", { class: "sub" }, T("weekly_recap_sub"))),
          h("span", { class: "switch" }, recap, h("span", {}))),
        h("label", { class: "row" }, h("span", { class: "main" }, h("div", {}, T("monthly_recap")),
          h("div", { class: "sub" }, T("monthly_recap_sub"))),
          h("span", { class: "switch" }, monthly, h("span", {}))),
        h("label", { class: "row" }, h("span", { class: "main" }, h("div", {}, `📢 ${T("news")}`),
          h("div", { class: "sub" }, T("news_sub"))),
          h("span", { class: "switch" }, news, h("span", {})))),
      h("h2", {}, T("categories")),
      categoryBox,
      h("h2", {}, T("recurring")),
      recurringList,
      h("h2", {}, T("data")),
      h("div", { class: "list" }, h("div", { class: "row" }, h("span", { class: "main" }, h("div", {}, T("export_csv")),
        h("div", { class: "sub" }, T("export_sub"))),
        h("button", { class: "btn secondary", onclick: async (e) => {
          e.target.disabled = true;
          try { await api("/api/export", { method: "POST" }); haptic("success"); toast(T("sent_to_chat")); }
          catch (err) { toast(err.message); }
          finally { e.target.disabled = false; }
        } }, T("export")))),
      h("p", { class: "hint center", style: "margin-top:24px" }, T("signed_in", { name: state.me.user.first_name || T("you") })));
  }

  // ---------------------------------------------------------------- first-time setup
  // The same order as in the chat: language, currency, timezone, then (from the
  // server) the join screen if needed, then the welcome.
  function showSetup(setup) {
    tabs.hidden = true;
    document.body.classList.add("no-tabs");
    setMainButton(null);
    setBackButton(null);
    const save = async (body) => {
      try { await api("/api/settings", { method: "PUT", body }); haptic("success"); await boot(); }
      catch (err) { haptic("error"); toast(err.message); }
    };
    const page = (title, ...rest) => screen.replaceChildren(h("div", { class: "state setup" }, h("h1", {}, title), ...rest));
    if (setup.step === "language") {
      page(setup.prompt, setup.languages.map((l) => h("p", {},
        h("button", { class: "btn secondary wide", "data-lang": l.code, onclick: () => save({ language: l.code }) }, l.label))));
    } else if (setup.step === "currency") {
      const other = h("input", { class: "input", maxlength: 3, "aria-label": T("currency"), placeholder: "USD" });
      page(T("currency"), h("p", {}, T("pick_currency_start")),
        h("div", { class: "setup-grid" }, (state.me.currencies || []).map((c) =>
          h("button", { class: "btn secondary", "data-currency": c, onclick: () => save({ currency: c }) }, c))),
        h("form", { class: "quick", onsubmit: (e) => { e.preventDefault(); if (other.value.trim()) save({ currency: other.value.trim().toUpperCase() }); } },
          other, h("button", { class: "btn", type: "submit" }, T("save"))));
    } else {
      const current = phoneZone() || "UTC";
      const zone = h("select", { class: "input", "aria-label": T("timezone") },
        allZones(current).map((z) => h("option", { value: z, selected: z === current }, z.replace(/_/g, " "))));
      page(T("timezone"), h("p", {}, T("timezone_sub")), h("p", {}, zone),
        h("button", { class: "btn wide", "data-save": "timezone", onclick: () => save({ timezone: zone.value }) }, T("save")));
    }
  }

  function showWelcome(welcome) {
    tabs.hidden = true;
    setMainButton(null);
    screen.replaceChildren(h("div", { class: "state welcome" },
      h("p", { style: "white-space:pre-line" }, welcome.text),
      h("button", { class: "btn", onclick: async () => {
        try { await api("/api/welcomed", { method: "POST" }); } catch (err) { return showError(err); }
        tabs.hidden = false;
        document.body.classList.remove("no-tabs");
        go("home");
      } }, welcome.button)));
  }

  // ---------------------------------------------------------------- start
  // opts.recheck / opts.welcome: after "✅ I've joined", what to say if they still
  // aren't in the channel, or once they are (texts from the join screen).
  async function boot(opts = {}) {
    if (tg) { tg.ready(); tg.expand(); }
    screen.replaceChildren(h("div", { class: "spinner" }));
    state.recheckNote = opts.recheck || null;
    try {
      // The texts first, in Telegram's language, so even the join screen and errors are translated.
      if (!L.languages.length) {
        try { setLanguage(await api(`/api/strings?lang=${encodeURIComponent(telegramLanguage())}`)); } catch (_) {}
      }
      state.me = await api("/api/me");
      setLanguage(state.me);
      state.recheckNote = null;
      if (opts.welcome) toast(opts.welcome);
      state.currency = state.me.settings.currency || "";
      if (state.me.setup) return showSetup(state.me.setup);
      if (state.me.welcome) return showWelcome(state.me.welcome);
      go("home");
    } catch (err) {
      showError(err);
    }
  }
  boot();
})();
