/* ═══════════════════════════════════════════════════════════════════
   bodychecknote.com — 공통 도구 엔진 1개 (SSOT / C안 1단계)
   페이지에 심은 <script type="application/json" id="tool-data"> 를 읽어 동작한다.
     · 안전 신호 체크 → 1~5번(적신호) 적신호 알림 표시 · 결과/판매/Sticky 숨김
                       6번(재평가 권고) 노란 배너만 표시 · 퀴즈·판매는 계속 (P0-4)
     · 자가 점검 판정 (answer_scores + type_rule → A/B/C)
     · 결과 카드 렌더(+B·C형 인라인 구매 CTA P0-1) · 다시 점검하기
     · 판매 카드 숨김 (shouldHideSales: 적신호(1~5) 또는 A형)
     · Sticky 하단 맞춤 CTA (결과 B·C · 결과 카드가 화면에 들어올 때 · 닫기 가능)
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
  var reassessBox = $("reassessBox");
  var salesArea = $("salesArea");
  var coupangArea = $("coupangArea");
  var resultCard = $("resultCard");
  var resultCta = $("resultCta");
  var rcLead = $("rcLead");
  var rcSub = $("rcSub");
  var resultCtaBtn = $("resultCtaBtn");
  var hint = $("hint");
  var quiz = $("quiz");
  var sticky = $("stickyCta");
  var stickyClose = $("stickyClose");
  var stickyKicker = $("stickyKicker");
  var stickyTitle = $("stickyTitle");

  var resultType = null;
  var stickyClosed = false;

  /* 안전 신호 상태: red = 1~5번(응급·질환 등 적신호), reassess = 6번(재평가 권고) */
  function flagState() {
    var red = false, reassess = false;
    for (var i = 0; i < flagBoxes.length; i++) {
      if (!flagBoxes[i].checked) continue;
      if ((flagBoxes[i].getAttribute("data-flag-kind") || "red") === "reassess") reassess = true;
      else red = true;
    }
    return { red: red, reassess: reassess };
  }

  function anyRedFlag() {
    return flagState().red;
  }

  /* 적신호(1~5) 또는 A형이면 판매 카드 + Sticky CTA를 함께 숨긴다 (라이브 sijd shouldHideSales와 동일 규칙).
     6번(재평가 권고)은 차단하지 않는다(P0-4). */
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
    if (shouldHideSales(anyRedFlag(), resultType) || !resultType || stickyClosed) { hideSticky(); return; }
    var past = false;
    /* P0-1: 결과 카드가 화면에 들어오면(상단이 뷰포트 55% 위로) 바로 노출 */
    if (resultCard) past = resultCard.getBoundingClientRect().top < window.innerHeight * 0.55;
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

  /* P0-1: 결과 카드 안 인라인 구매 CTA — B·C형만 표시, A형·적신호(1~5) 시 숨김 */
  function updateResultCta() {
    if (!resultCta) return;
    var info = resultType && DATA.results ? DATA.results[resultType] : null;
    var rc = info ? info.result_cta : null;
    var show = !!rc && !shouldHideSales(anyRedFlag(), resultType);
    resultCta.classList.toggle("show", show);
    if (show) {
      if (rcLead) rcLead.innerHTML = rc.lead || "";
      if (rcSub) rcSub.innerHTML = rc.sub || "";
      if (resultCtaBtn) resultCtaBtn.textContent = rc.btn || "";
    }
  }

  function refreshSales() {
    var hide = shouldHideSales(anyRedFlag(), resultType);
    if (salesArea) salesArea.classList.toggle("hide", hide);
    if (coupangArea) coupangArea.classList.toggle("hide", hide);
    updateResultCta();
    if (hide) hideSticky(); else updateSticky();
  }

  function refreshFlags() {
    for (var i = 0; i < flagBoxes.length; i++) {
      var box = flagBoxes[i];
      var label = box.closest ? box.closest(".flag") : null;
      if (label) label.classList.toggle("on", box.checked);
    }
    var st = flagState();
    var wasOn = alertBox ? alertBox.classList.contains("show") : false;
    if (alertBox) alertBox.classList.toggle("show", st.red);
    if (reassessBox) reassessBox.classList.toggle("show", st.reassess);
    if (st.red) {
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
      /* 전체 답변(q1~q5)을 그대로 넘긴다 — note_rules가 모든 문항을 참조할 수 있게(기존 q4·q5 접근 동일) */
      ans: answers,
      loc: s.loc, when: s.when, dur: s.dur, other: s.other, sign: s.sign,
      signNote: answers.q5 === "b",
      otherNote: answers.q4 === "b" || answers.q4 === "c",
      spreadNote: answers.q1 === "b"
    };
  }

  if (quiz) {
    quiz.addEventListener("submit", function (e) {
      e.preventDefault();
      if (anyRedFlag()) { scrollTo(alertBox); return; }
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
    $("resultSub").textContent = DATA.sub[res.type] || DATA.sub["default"] || "";

    var L = DATA.labels;
    /* 점수 칩 앞말: 도구별 labels.prefix(없으면 기존 기본값 — 기존 도구 출력 불변) */
    var PF = L.prefix || { loc: "아픈 곳 ", when: "유발 ", dur: "기간·심도 " };
    /* 칩 값은 quiz.fields 순서(앞 3개)를 따른다 — 기존 도구는 [loc, when, dur]라 출력 동일 */
    var FF = DATA.fields || ["loc", "when", "dur", "other", "sign"];
    var locLab = L.loc[res.scores[FF[0]]];
    var whenLab = L.when[res.scores[FF[1]]];
    var durLab = L.dur[res.scores[FF[2]]];
    var otherLab = L.other[res.ans.q4] || "";
    var signLab = L.sign[res.ans.q5] || "";
    $("rScores").innerHTML =
      '<span class="score">' + PF.loc + locLab + '</span>' +
      '<span class="score">' + PF.when + whenLab + '</span>' +
      '<span class="score">' + PF.dur + durLab + '</span>' +
      '<span class="score">' + L.other_field + ' ' + otherLab + '</span>' +
      '<span class="score">' + signLab + '</span>';

    var items = [];
    for (var i = 0; i < info.lines.length; i++) items.push("<li>" + info.lines[i] + "</li>");
    $("rDo").innerHTML = items.join("");
    $("rWarn").innerHTML = "<b>이럴 때는 멈추세요</b> · " + info.warn;

    var nerveEl = $("rNerve");
    var noteParts = [];
    if (res.type === "A" && DATA.notes && DATA.notes.A) noteParts.push(DATA.notes.A);
    if (res.type !== "A") {
      if (DATA.note_rules && DATA.note_rules.length) {
        /* 도구별 메모 규칙(quiz.note_rules: {when, key}) — 없으면 기존 sign/other/spread 선택 유지 */
        for (var nr = 0; nr < DATA.note_rules.length; nr++) {
          var ruleN = DATA.note_rules[nr], hitN = false;
          try { hitN = !!new Function("s", "a", "return (" + ruleN.when + ");")(res.scores, res.ans); }
          catch (e) { hitN = false; }
          if (hitN && DATA.notes[ruleN.key]) noteParts.push(DATA.notes[ruleN.key]);
        }
      } else if (res.signNote) {
        noteParts.push(DATA.notes.sign);
      } else if (res.otherNote) {
        noteParts.push(DATA.notes.other);
      } else if (res.spreadNote) {
        noteParts.push(DATA.notes.spread);
      }
    }
    nerveEl.innerHTML = noteParts.filter(function (x) { return x; }).join(" ");

    var fn = $("rFunc");
    if (res.type === "B" || res.type === "C") {
      fn.innerHTML = DATA.func_note[res.type] || "";
      fn.classList.add("show");
    } else {
      fn.classList.remove("show");
      fn.innerHTML = "";
    }

    resultCard.classList.add("show");
    refreshSales();   /* 판매·쿠팡 숨김 + 결과 카드 CTA 갱신 */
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
