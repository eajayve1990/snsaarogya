/* Snsaarogya shortlist: products a visitor saves, kept only in this browser's localStorage as "in:ASIN" / "au:ASIN"
   (the same ASIN can be sold in two countries' stores). Every link to Amazon is a plain link the visitor clicks:
   no redirects, pop-ups or automatic opening. Also puts the visitor's own country first on the home page. */
(function () {
  "use strict";
  var KEY = "snsaarogya-shortlist-v1";
  var ITEM = /^[a-z]{2}:[A-Z0-9]{10}$/;
  var STORE = "Amazon.com.au";

  function read() {
    try {
      var v = JSON.parse(localStorage.getItem(KEY) || "[]");
      return Array.isArray(v) ? v.filter(function (a) { return typeof a === "string" && ITEM.test(a); }) : [];
    } catch (e) { return []; }
  }

  function write(list) {
    try { localStorage.setItem(KEY, JSON.stringify(list)); } catch (e) { /* private mode or storage full */ }
    refresh();
  }

  function catalogue() {
    var el = document.getElementById("picks-data");
    if (!el) return null;
    try { return JSON.parse(el.textContent) || {}; } catch (e) { return {}; }
  }

  function el(tag, attrs, text) {
    var node = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { node.setAttribute(k, attrs[k]); });
    if (text) node.textContent = text;
    return node;
  }

  function announce(msg) {
    var live = document.getElementById("sl-status");
    if (!live) {
      live = el("div", { id: "sl-status", "class": "visually-hidden", role: "status", "aria-live": "polite" });
      document.body.appendChild(live);
    }
    live.textContent = msg;
  }

  function refresh() {
    var list = read();
    var data = catalogue();                         // only the shortlist page carries it
    if (data) {                                     // drop picks that were retired from the site
      var known = list.filter(function (a) { return Object.prototype.hasOwnProperty.call(data, a); });
      if (known.length !== list.length) {
        list = known;
        try { localStorage.setItem(KEY, JSON.stringify(list)); } catch (e) { /* ignore */ }
      }
    }
    document.querySelectorAll("[data-count]").forEach(function (c) {
      c.textContent = String(list.length);
      c.hidden = list.length === 0;
      c.setAttribute("aria-label", list.length + (list.length === 1 ? " item" : " items"));
    });
    document.querySelectorAll("[data-add]").forEach(function (b) {
      var on = list.indexOf(b.getAttribute("data-add")) !== -1;
      b.hidden = false;
      b.setAttribute("aria-pressed", on ? "true" : "false");
      b.textContent = on ? "✓ In your shortlist" : "Add to shortlist";
    });
    if (data) renderShortlist(list, data);
  }

  function renderShortlist(known, data) {
    var box = document.getElementById("shortlist");
    if (!box) return;
    box.textContent = "";
    if (!known.length) {
      var empty = el("div", { "class": "empty" });
      var p = el("p", {}, "Your shortlist is empty. ");
      p.appendChild(el("a", { href: "index.html" }, "See our products"));
      p.appendChild(document.createTextNode(" and tap “Add to shortlist” on anything you like."));
      empty.appendChild(p);
      box.appendChild(empty);
      return;
    }
    var ol = el("ol", { "class": "sl-list" });
    known.forEach(function (asin) {
      var item = data[asin];
      var li = el("li", { "class": "sl-item" });
      var text = el("div", { "class": "sl-text" });
      text.appendChild(el("span", { "class": "kicker" }, item.category));
      text.appendChild(el("h3", {}, item.name));
      var actions = el("div", { "class": "pick-actions" });
      var buy = el("a", { "class": "btn btn-amazon btn-sm", href: item.link, target: "_blank",
                          rel: "sponsored nofollow noopener" }, "Buy on " + (item.store || STORE) + " ");
      buy.appendChild(el("span", { "aria-hidden": "true" }, "↗"));
      var remove = el("button", { type: "button", "class": "btn btn-ghost btn-sm", "data-remove": asin }, "Remove");
      remove.setAttribute("aria-label", "Remove " + item.name + " from your shortlist");
      actions.appendChild(buy);
      actions.appendChild(remove);
      li.appendChild(text);
      li.appendChild(actions);
      ol.appendChild(li);
    });
    box.appendChild(ol);
    var foot = el("div", { "class": "sl-foot" });
    foot.appendChild(el("p", { "class": "note" }, known.length + (known.length === 1 ? " product" : " products") +
      ". Price, stock and delivery are shown on Amazon."));
    foot.appendChild(el("button", { type: "button", "class": "btn btn-ghost btn-sm", "data-clear": "" }, "Clear shortlist"));
    box.appendChild(foot);
  }

  document.addEventListener("click", function (ev) {
    var t = ev.target.closest ? ev.target.closest("[data-add],[data-remove],[data-clear]") : null;
    if (!t) return;
    var list = read();
    if (t.hasAttribute("data-add")) {
      var a = t.getAttribute("data-add");
      var i = list.indexOf(a);
      if (i === -1) { list.push(a); announce("Added to your shortlist"); }
      else { list.splice(i, 1); announce("Removed from your shortlist"); }
      write(list);
    } else if (t.hasAttribute("data-remove")) {
      write(list.filter(function (x) { return x !== t.getAttribute("data-remove"); }));
      announce("Removed from your shortlist");
      var next = document.querySelector("[data-remove]") || document.querySelector("#shortlist a");
      if (next) next.focus();
    } else {
      write([]);
      announce("Shortlist cleared");
    }
  });

  // The home page lists every country; show the visitor's own first. Only the browser's time zone is read, on this
  // device: nothing is sent anywhere, and every country stays one tap away.
  function localFirst() {
    var tz = "";
    try { tz = Intl.DateTimeFormat().resolvedOptions().timeZone || ""; } catch (e) { return; }
    var code = /^Australia\//.test(tz) ? "au" : /^Asia\/(Kolkata|Calcutta)$/.test(tz) ? "in" : "";
    if (!code) return;
    document.querySelectorAll("[data-countries]").forEach(function (box) {
      var mine = box.querySelector(':scope > [data-country="' + code + '"]');
      if (mine && mine !== box.firstElementChild) box.insertBefore(mine, box.firstElementChild);
    });
  }

  function start() { localFirst(); refresh(); }
  window.addEventListener("storage", function (ev) { if (ev.key === KEY) refresh(); });   // other open tabs
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
