/* 집노트 — app.js
   1) 다크/라이트 전환  2) 홈 검색·카테고리 필터
   3) 읽기 진행률  4) 체크리스트 상태 저장(localStorage) */
(function () {
  "use strict";

  var root = document.documentElement;
  var THEME_KEY = "home-note-theme";
  var CHECK_KEY_PREFIX = "home-note-check:";

  /* ---------- 1) 테마 ---------- */
  function currentTheme() {
    var attr = root.getAttribute("data-theme");
    if (attr === "dark" || attr === "light") return attr;
    return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches
      ? "dark"
      : "light";
  }

  function syncThemeButton() {
    var btn = document.getElementById("theme-toggle");
    if (!btn) return;
    var dark = currentTheme() === "dark";
    btn.setAttribute("aria-label", dark ? "라이트 모드로 전환" : "다크 모드로 전환");
    btn.setAttribute("title", dark ? "라이트 모드" : "다크 모드");
    btn.setAttribute("aria-pressed", dark ? "true" : "false");
  }

  var themeBtn = document.getElementById("theme-toggle");
  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      var next = currentTheme() === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      try {
        localStorage.setItem(THEME_KEY, next);
      } catch (e) {}
      syncThemeButton();
    });
  }
  if (window.matchMedia) {
    var mq = window.matchMedia("(prefers-color-scheme: dark)");
    var onMq = function () {
      if (!root.getAttribute("data-theme")) syncThemeButton();
    };
    if (mq.addEventListener) mq.addEventListener("change", onMq);
    else if (mq.addListener) mq.addListener(onMq);
  }
  syncThemeButton();

  /* ---------- 2) 홈: 검색 + 카테고리 필터 ---------- */
  var grid = document.getElementById("post-grid");
  if (grid) {
    var cards = Array.prototype.slice.call(grid.querySelectorAll(".card"));
    var chips = Array.prototype.slice.call(document.querySelectorAll(".chip[data-cat]"));
    var input = document.getElementById("search-input");
    var note = document.getElementById("result-note");
    var empty = document.getElementById("empty-state");
    var reset = document.getElementById("reset-filters");
    var activeCat = "all";

    var setActiveChip = function (cat) {
      activeCat = cat;
      chips.forEach(function (chip) {
        var on = chip.getAttribute("data-cat") === cat;
        chip.classList.toggle("is-active", on);
        chip.setAttribute("aria-pressed", on ? "true" : "false");
      });
    };

    var apply = function () {
      var raw = input ? input.value.trim() : "";
      var terms = raw.toLowerCase().split(/\s+/).filter(Boolean);
      var shown = 0;
      cards.forEach(function (card) {
        var catOk = activeCat === "all" || card.getAttribute("data-cat") === activeCat;
        var hay = card.getAttribute("data-search") || "";
        var qOk = terms.every(function (t) {
          return hay.indexOf(t) !== -1;
        });
        var show = catOk && qOk;
        card.hidden = !show;
        if (show) shown += 1;
      });
      if (note) {
        if (raw) note.textContent = "\u201C" + raw + "\u201D 검색 결과 " + shown + "편";
        else if (activeCat !== "all") note.textContent = activeCat + " · " + shown + "편";
        else note.textContent = "전체 " + cards.length + "편";
      }
      if (empty) empty.hidden = shown !== 0;
    };

    chips.forEach(function (chip) {
      chip.addEventListener("click", function () {
        setActiveChip(chip.getAttribute("data-cat"));
        apply();
      });
    });
    if (input) input.addEventListener("input", apply);
    if (reset) {
      reset.addEventListener("click", function () {
        if (input) input.value = "";
        setActiveChip("all");
        apply();
        if (input) input.focus();
      });
    }

    // URL 파라미터 (?q=검색어&cat=카테고리)
    try {
      var params = new URLSearchParams(window.location.search);
      var q = params.get("q");
      var cat = params.get("cat");
      if (q && input) input.value = q;
      if (cat && chips.some(function (c) { return c.getAttribute("data-cat") === cat; })) {
        setActiveChip(cat);
      }
    } catch (e) {}
    apply();
  }

  /* ---------- 3) 글: 읽기 진행률 ---------- */
  var bar = document.getElementById("read-progress");
  var article = document.querySelector("article.post");
  if (bar && article) {
    var updateBar = function () {
      var rect = article.getBoundingClientRect();
      var total = article.offsetHeight - window.innerHeight;
      var y = -rect.top;
      var pct = total > 0 ? Math.min(100, Math.max(0, (y / total) * 100)) : 100;
      bar.style.width = pct + "%";
    };
    window.addEventListener("scroll", updateBar, { passive: true });
    window.addEventListener("resize", updateBar);
    updateBar();
  }

  /* ---------- 4) 글: 체크리스트 상태 저장 ---------- */
  var tasks = Array.prototype.slice.call(document.querySelectorAll(".prose .task"));
  if (tasks.length) {
    var slug = (article && article.getAttribute("data-slug")) || "post";
    var key = CHECK_KEY_PREFIX + slug;
    var saved = [];
    try {
      saved = JSON.parse(localStorage.getItem(key) || "[]");
      if (!Array.isArray(saved)) saved = [];
    } catch (e) {
      saved = [];
    }
    var persist = function () {
      var state = [];
      tasks.forEach(function (li, i) {
        if (li.classList.contains("done")) state.push(i);
      });
      try {
        localStorage.setItem(key, JSON.stringify(state));
      } catch (e) {}
    };
    tasks.forEach(function (li, i) {
      var btn = li.querySelector(".tick");
      var done = saved.indexOf(i) !== -1;
      li.classList.toggle("done", done);
      if (btn) btn.setAttribute("aria-pressed", done ? "true" : "false");
      li.addEventListener("click", function () {
        var next = !li.classList.contains("done");
        li.classList.toggle("done", next);
        if (btn) btn.setAttribute("aria-pressed", next ? "true" : "false");
        persist();
      });
    });
  }
})();
