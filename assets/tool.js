/* ═══════════════════════════════════════════════════════════════════
   bodychecknote.com — 공통 도구 엔진 1개 (SSOT / C안 1단계)
   페이지에 심은 <script type="application/json" id="tool-data"> 를 읽어 동작한다.
     · 안전 신호 체크 → 적신호 알림 표시 · 결과/판매/Sticky 숨김
     · 자가 점검 판정 (answer_scores + type_rule → A/B/C)
     · 결과 카드 렌더 · 다시 점검하기
     · 판매 카드 숨김 (shouldHideSales: 적신호 또는 A형)
     · P0-3 Sticky 하단 맞춤 CTA (결과 B·C · 결과 카드 아래로 스크롤 시 · 닫기 가능)
     · P1 FAQ 아코디언 · 근거 모달
   ═══════════════════════════════════════════════════════════════════ */
(function () {
  "use strict";

  var dataEl = document.getElementById("tool-data");
  if (!dataEl) return;
  var DATA = {};
  try { DATA = JSON.parse(dataEl.textContent); } catch (e) { return; }

  var reduceMotion = false;
  try {
    reduceMotion = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  } catch (e) { reduceMotion = false; }

  function $(id) { return document.getElementById(id); }
  function toArray(list) { return Array.prototype.slice.call(list); }
  function scrollTo(el) {
    if (!el || !el.scrollIntoView) return;
    try { el.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "start" }); }
    catch (e) { el.scrollIntoView(); }
  }

  var flagBoxes = toArray(document.querySelectorAll("#flags input[data-flag]"));
  var alertBox = $("redAlert");
  var salesArea = $("salesArea");
  var resultCard = $("resultCard");
  var hint = $("hint");
  var quiz = $("quiz");
  var sticky = $("stickyCta");
  var stickyClose = $("stickyClose");
  var stickyKicker = $("stickyKicker");
  var stickyTitle = $("stickyTitle");

  var resultType = null;
  var stickyClosed = false;

  function anyFlag() {
    for (var i = 0; i < flagBoxes.length; i++) { if (flagBoxes[i].checked) return true; }
    return false;
  }

  /* 적신호 또는 A형이면 판매 카드 + Sticky CTA를 함께 숨긴다 (라이브 sijd shouldHideSales와 동일 규칙) */
  function shouldHideSales(isRedFlag, type) {
    return isRedFlag === true || type === "A";
  }

  function hideSticky() {
    if (!sticky) return;
    sticky.classList.remove("on");
    sticky.setAttribute("aria-hidden", "true");
  }

  function updateSticky() {
    if (!sticky) return;
    if (shouldHideSales(anyFlag(), resultType) || !resultType || stickyClosed) { hideSticky(); return; }
    var past = false;
    if (resultCard) past = resultCard.getBoundingClientRect().bottom < 96;
    if (past) {
      var info = DATA.results && DATA.results[resultType];
      if (info) {
        if (stickyKicker && DATA.sticky && DATA.sticky.kicker_tpl) {
          stickyKicker.textContent = DATA.sticky.kicker_tpl
            .replace("{badge}", info.badge).replace("{name}", info.name);
        }
        if (stickyTitle && DATA.sticky && DATA.sticky.title) stickyTitle.textContent = DATA.sticky.title;
        sticky.setAttribute("aria-label", info.cta_line || stickyKicker.textContent || "");
      }
      sticky.classList.add("on");
      sticky.setAttribute("aria-hidden", "false");
    } else {
      hideSticky();
    }
  }

  var ticking = false;
  function onScroll() {
    if (ticking) return;
    ticking = true;
    var run = function () { ticking = false; updateSticky(); };
    if (window.requestAnimationFrame) window.requestAnimationFrame(run); else run();
  }
  window.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("resize", onScroll);
  if (stickyClose) stickyClose.addEventListener("click", function () { stickyClosed = true; hideSticky(); });

  function refreshSales() {
    var hide = shouldHideSales(anyFlag(), resultType);
    if (salesArea) salesArea.classList.toggle("hide", hide);
    if (hide) hideSticky(); else updateSticky();
  }

  function refreshFlags() {
    for (var i = 0; i < flagBoxes.length; i++) {
      var box = flagBoxes[i];
      var label = box.closest ? box.closest(".flag") : null;
      if (label) label.classList.toggle("on", box.checked);
    }
    var on = anyFlag();
    var wasOn = alertBox ? alertBox.classList.contains("show") : false;
    if (alertBox) alertBox.classList.toggle("show", on);
    if (on) {
      if (resultCard) resultCard.classList.remove("show");
      resultType = null;
      if (!wasOn) scrollTo(alertBox);
    }
    refreshSales();
  }

  for (var f = 0; f < flagBoxes.length; f++) flagBoxes[f].addEventListener("change", refreshFlags);

  var allRadios = document.querySelectorAll(".opt input");
  for (var r = 0; r < allRadios.length; r++) {
    allRadios[r].addEventListener("change", function () {
      var group = quiz.querySelectorAll('input[name="' + this.name + '"]');
      for (var g = 0; g < group.length; g++) {
        var box = group[g].closest ? group[g].closest(".opt") : null;
        if (box) box.classList.toggle("on", group[g].checked);
      }
    });
  }

  function readAnswers() {
    var answers = {};
    var qids = DATA.qids || [];
    for (var k = 0; k < qids.length; k++) {
      var el = quiz.querySelector('input[name="' + qids[k] + '"]:checked');
      if (el) answers[qids[k]] = el.value;
    }
    return answers;
  }

  /* 라이브 computeResult와 1:1 동치 (tests/test_quiz_parity.py 전 조합 검증) */
  function computeResult(answers) {
    var s = {};
    var fields = DATA.fields || [];
    var qids = DATA.qids || [];
    for (var i = 0; i < fields.length; i++) s[fields[i]] = 0;
    for (var j = 0; j < qids.length; j++) {
      var add = DATA.answer_scores[qids[j]] || {};
      var pick = answers[qids[j]];
      s[fields[j]] = (pick && typeof add[pick] === "number") ? add[pick] : 0;
    }
    var total = 0;
    for (var t = 0; t < fields.length; t++) total += s[fields[t]];
    s.total = total;

    var type = null;
    var rule, ok;
    for (var n = 0; n < DATA.type_rule.length; n++) {
      rule = DATA.type_rule[n];
      ok = false;
      try { ok = !!new Function("s", "a", "return (" + rule.when + ");")(s, answers); }
      catch (e) { ok = false; }
      if (ok) { type = rule.type; break; }
    }
    return {
      type: type,
      scores: s,
      ans: { q1: answers.q1 || "", q4: answers.q4 || "", q5: answers.q5 || "" },
      loc: s.loc, when: s.when, dur: s.dur, other: s.other, sign: s.sign,
      signNote: answers.q5 === "b",
      otherNote: answers.q4 === "b" || answers.q4 === "c",
      spreadNote: answers.q1 === "b"
    };
  }

  if (quiz) {
    quiz.addEventListener("submit", function (e) {
      e.preventDefault();
      if (anyFlag()) { scrollTo(alertBox); return; }
      var answers = readAnswers();
      var qids = DATA.qids || [];
      for (var i = 0; i < qids.length; i++) {
        if (!answers[qids[i]]) { if (hint) hint.classList.add("show"); return; }
      }
      if (hint) hint.classList.remove("show");
      renderResult(computeResult(answers));
    });
  }

  function renderResult(res) {
    var info = DATA.results && DATA.results[res.type];
    if (!info) return;
    resultType = res.type;
    var badge = $("rTypeBadge");
    badge.textContent = info.badge;
    badge.style.background = info.color;
    $("rTypeName").textContent = info.name;
    $("rTypeDesc").textContent = info.desc;
    $("resultSub").textContent = res.type === "A"
      ? (DATA.sub.A || "") : (DATA.sub["default"] || "");

    var L = DATA.labels;
    var locLab = L.loc[res.scores.loc];
    var whenLab = L.when[res.scores.when];
    var durLab = L.dur[res.scores.dur];
    var otherLab = L.other[res.ans.q4] || "";
    var signLab = L.sign[res.ans.q5] || "";
    $("rScores").innerHTML =
      '<span class="score">아픈 곳 ' + locLab + '</span>' +
      '<span class="score">유발 ' + whenLab + '</span>' +
      '<span class="score">기간·심도 ' + durLab + '</span>' +
      '<span class="score">' + L.other_field + ' ' + otherLab + '</span>' +
      '<span class="score">' + signLab + '</span>';

    var items = [];
    for (var i = 0; i < info.lines.length; i++) items.push("<li>" + info.lines[i] + "</li>");
    $("rDo").innerHTML = items.join("");
    $("rWarn").innerHTML = "<b>이럴 때는 멈추세요</b> · " + info.warn;

    var nerveEl = $("rNerve");
    if (res.type !== "A" && res.signNote) {
      nerveEl.innerHTML = DATA.notes.sign;
    } else if (res.type !== "A" && res.otherNote) {
      nerveEl.innerHTML = DATA.notes.other;
    } else if (res.type !== "A" && res.spreadNote) {
      nerveEl.innerHTML = DATA.notes.spread;
    } else {
      nerveEl.innerHTML = "";
    }

    var fn = $("rFunc");
    if (res.type === "B" || res.type === "C") {
      fn.innerHTML = DATA.func_note[res.type] || "";
      fn.classList.add("show");
    } else {
      fn.classList.remove("show");
      fn.innerHTML = "";
    }

    resultCard.classList.add("show");
    refreshSales();
    scrollTo(resultCard);
    updateSticky();
  }

  var againBtn = $("againBtn");
  if (againBtn) {
    againBtn.addEventListener("click", function () {
      if (quiz) quiz.reset();
      var opts = document.querySelectorAll(".opt");
      for (var i = 0; i < opts.length; i++) opts[i].classList.remove("on");
      if (resultCard) resultCard.classList.remove("show");
      resultType = null;
      refreshSales();
      scrollTo($("checkCard"));
    });
  }

  /* P1 FAQ — 한 번에 하나만 열리는 아코디언 */
  var faqDetails = toArray(document.querySelectorAll(".faq-list details"));
  faqDetails.forEach(function (d) {
    d.addEventListener("toggle", function () {
      if (!d.open) return;
      faqDetails.forEach(function (other) { if (other !== d && other.open) other.open = false; });
    });
  });

  /* 근거 모달 */
  var modal = $("evidenceModal");
  var openBtn = $("openEvidence");
  var closeBtn = $("closeEvidence");
  var lastFocus = null;
  function openModal() {
    if (!modal) return;
    lastFocus = openBtn;
    modal.classList.add("open");
    document.body.style.overflow = "hidden";
  }
  function closeModal() {
    if (!modal) return;
    modal.classList.remove("open");
    document.body.style.overflow = "";
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }
  if (openBtn) openBtn.addEventListener("click", openModal);
  if (closeBtn) closeBtn.addEventListener("click", closeModal);
  if (modal) {
    modal.addEventListener("click", function (e) { if (e.target === modal) closeModal(); });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && modal.classList.contains("open")) closeModal();
    });
  }
})();
