/* Vanilla JS engine for self-contained interactive Lernmaterial HTML */
(function () {
  "use strict";

  const state = {
    readSections: new Set(),
    taskScores: {},
    taskChecked: new Set(),
    activeClozeInput: null,
    orderState: {},
    tfSelections: {},
  };

  function norm(str) {
    return String(str || "")
      .trim()
      .toLowerCase()
      .replace(/\s+/g, " ");
  }

  function switchTab(tabId) {
    document.querySelectorAll(".tab-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.tab === tabId);
    });
    document.querySelectorAll(".tab-panel").forEach((p) => {
      p.classList.toggle("active", p.id === "panel-" + tabId);
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
    if (tabId === "auswertung") {
      renderSummaryScore();
    }
  }

  function updateGlobalProgress() {
    const totalSections = DATA.material.abschnitte.length;
    const coreTasks = DATA.assessment.aufgaben.filter((t) => !t.ist_zusatzaufgabe);
    const totalItems = totalSections + coreTasks.length;
    let done = state.readSections.size;
    coreTasks.forEach((t) => {
      if (state.taskChecked.has(t.id)) done += 1;
    });
    const pct = totalItems > 0 ? Math.min(100, Math.round((done / totalItems) * 100)) : 0;
    const fill = document.getElementById("progress-fill");
    const label = document.getElementById("progress-label");
    if (fill) fill.style.width = pct + "%";
    if (label) label.textContent = pct + "% bearbeitet";
  }

  function initTabsAndReadChecks() {
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });
    document.querySelectorAll("[data-goto-tab]").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.gotoTab));
    });

    document.querySelectorAll(".section-read-checkbox").forEach((cb) => {
      cb.addEventListener("change", () => {
        const nr = cb.dataset.section;
        const lbl = cb.closest(".read-check-label");
        if (cb.checked) {
          state.readSections.add(nr);
          if (lbl) lbl.classList.add("done");
        } else {
          state.readSections.delete(nr);
          if (lbl) lbl.classList.remove("done");
        }
        updateGlobalProgress();
      });
    });

    document.querySelectorAll(".mini-check-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const ans = btn.nextElementSibling;
        if (!ans) return;
        const hidden = ans.style.display === "none" || !ans.style.display;
        ans.style.display = hidden ? "block" : "none";
        btn.textContent = hidden ? "Antwort ausblenden" : "Kurze Antwort pruefen";
      });
    });
  }

  function initClozeChips() {
    document.querySelectorAll(".cloze-input").forEach((inp) => {
      inp.addEventListener("focus", () => {
        state.activeClozeInput = inp;
      });
    });

    document.querySelectorAll(".word-chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        const taskCard = chip.closest(".task-card");
        let target = state.activeClozeInput;
        if (!target || !taskCard.contains(target)) {
          target = Array.from(taskCard.querySelectorAll(".cloze-input")).find(
            (i) => !i.value.trim()
          );
        }
        if (target) {
          target.value = chip.dataset.word;
          target.focus();
        }
      });
    });
  }

  function initOrdering() {
    DATA.assessment.aufgaben
      .filter((t) => t.typ === "reihenfolge")
      .forEach((task) => {
        const container = document.getElementById("order-list-" + task.id);
        if (!container) return;
        const items = task.reihenfolge_elemente.map((txt, idx) => ({
          origIdx: idx,
          text: txt,
        }));
        for (let i = items.length - 1; i > 0; i--) {
          const j = (i * 7 + 3) % (i + 1);
          const tmp = items[i];
          items[i] = items[j];
          items[j] = tmp;
        }
        if (items.every((it, idx) => it.origIdx === idx) && items.length > 1) {
          const tmp = items[0];
          items[0] = items[1];
          items[1] = tmp;
        }
        state.orderState[task.id] = items;
        renderOrderList(task.id);
      });
  }

  function renderOrderList(taskId) {
    const container = document.getElementById("order-list-" + taskId);
    const items = state.orderState[taskId] || [];
    container.innerHTML = "";
    items.forEach((item, pos) => {
      const row = document.createElement("div");
      row.className = "order-row";
      row.innerHTML =
        '<div><strong style="margin-right:0.5rem;">' +
        (pos + 1) +
        ".</strong><span></span></div>" +
        '<div class="order-controls">' +
        '<button type="button" class="icon-btn" data-dir="-1" title="Nach oben">&uarr;</button>' +
        '<button type="button" class="icon-btn" data-dir="1" title="Nach unten">&darr;</button>' +
        "</div>";
      row.querySelector("span").textContent = item.text;
      row.querySelectorAll(".icon-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          const dir = parseInt(btn.dataset.dir, 10);
          const next = pos + dir;
          if (next < 0 || next >= items.length) return;
          const tmp = items[pos];
          items[pos] = items[next];
          items[next] = tmp;
          renderOrderList(taskId);
        });
      });
      container.appendChild(row);
    });
  }

  function initTrueFalse() {
    document.querySelectorAll(".tf-choice").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.dataset.task + ":" + btn.dataset.idx;
        state.tfSelections[key] = btn.dataset.val === "true";
        const parent = btn.closest(".tf-btns");
        parent.querySelectorAll(".tf-choice").forEach((b) => b.classList.remove("selected"));
        btn.classList.add("selected");
      });
    });
  }

  function initHints() {
    document.querySelectorAll(".btn-hint").forEach((btn) => {
      btn.addEventListener("click", () => {
        const targetId = btn.dataset.hintTarget;
        const panel = document.getElementById(targetId);
        if (panel) panel.style.display = "block";
        const nextBtnId = btn.dataset.unlockNext;
        if (nextBtnId) {
          const nextBtn = document.getElementById(nextBtnId);
          if (nextBtn) nextBtn.style.display = "inline-block";
        }
      });
    });
  }

  function showTaskResult(taskId, earned, maxPts, statusClass, htmlMsg) {
    state.taskScores[taskId] = earned;
    state.taskChecked.add(taskId);
    const box = document.getElementById("result-" + taskId);
    if (box) {
      box.className = "task-result " + statusClass;
      box.style.display = "block";
      box.innerHTML =
        "<strong>Ergebnis: " +
        earned +
        " / " +
        maxPts +
        " Punkte</strong><div style='margin-top:0.35rem;'>" +
        htmlMsg +
        "</div>";
    }
    updateGlobalProgress();
  }

  function evaluateTask(task) {
    const maxPts = task.punkte;

    if (task.typ === "multiple_choice") {
      const card = document.getElementById("task-" + task.id);
      const inputs = Array.from(card.querySelectorAll("input.mc-input"));
      const selected = inputs.filter((i) => i.checked);
      if (selected.length === 0) {
        showTaskResult(task.id, 0, maxPts, "err", "Bitte waehle zuerst eine Antwortoption aus.");
        return;
      }
      let allMatch = true;
      inputs.forEach((inp, idx) => {
        const opt = task.mc_optionen[idx];
        const row = inp.closest(".mc-option");
        row.classList.remove("correct", "wrong", "show-fb");
        if (inp.checked || opt.ist_korrekt) {
          row.classList.add("show-fb");
        }
        if (inp.checked && opt.ist_korrekt) {
          row.classList.add("correct");
        } else if (inp.checked && !opt.ist_korrekt) {
          row.classList.add("wrong");
          allMatch = false;
        } else if (!inp.checked && opt.ist_korrekt) {
          row.classList.add("correct");
          allMatch = false;
        }
      });
      showTaskResult(
        task.id,
        allMatch ? maxPts : 0,
        maxPts,
        allMatch ? "ok" : "err",
        allMatch
          ? "Super! Das ist vollkommen richtig."
          : "Schau dir die Erklaerungen unter den Optionen in Ruhe an."
      );
    } else if (task.typ === "lueckentext") {
      const blanks = task.lueckentext_daten.luecken;
      let right = 0;
      blanks.forEach((b) => {
        const inp = document.getElementById("cloze-" + task.id + "-" + b.nr);
        if (!inp) return;
        const val = norm(inp.value);
        const accepted = [b.korrekte_antwort].concat(b.akzeptierte_synonyme || []).map(norm);
        const ok = val.length > 0 && accepted.includes(val);
        inp.classList.remove("correct", "wrong");
        inp.classList.add(ok ? "correct" : "wrong");
        if (ok) right += 1;
      });
      const ratio = blanks.length > 0 ? right / blanks.length : 0;
      const earned = Math.round(ratio * maxPts);
      const cls = right === blanks.length ? "ok" : right > 0 ? "partial" : "err";
      const sol = blanks.map((b) => "(" + b.nr + ") " + b.korrekte_antwort).join(", ");
      showTaskResult(
        task.id,
        earned,
        maxPts,
        cls,
        right === blanks.length
          ? "Alle Luecken richtig ausgefuellt!"
          : right + " von " + blanks.length + " Luecken richtig. Musterloesung: " + sol
      );
    } else if (task.typ === "zuordnung") {
      const pairs = task.zuordnung_paare;
      let right = 0;
      pairs.forEach((p, idx) => {
        const sel = document.getElementById("match-" + task.id + "-" + idx);
        if (!sel) return;
        const ok = sel.value === p.rechts;
        sel.style.borderColor = ok ? "#15803d" : "#b91c1c";
        sel.style.background = ok ? "#dcfce7" : "#fee2e2";
        if (ok) right += 1;
      });
      const earned = Math.round((right / pairs.length) * maxPts);
      const cls = right === pairs.length ? "ok" : right > 0 ? "partial" : "err";
      showTaskResult(
        task.id,
        earned,
        maxPts,
        cls,
        right === pairs.length
          ? "Perfekt zugeordnet!"
          : right +
              " von " +
              pairs.length +
              " Paaren stimmen. Richtige Zuordnung: " +
              task.loesung.kurzloesung_schueler
      );
    } else if (task.typ === "reihenfolge") {
      const current = state.orderState[task.id] || [];
      let right = 0;
      current.forEach((item, pos) => {
        if (item.origIdx === pos) right += 1;
      });
      const total = current.length || 1;
      const allOk = right === total;
      const earned = allOk ? maxPts : right >= total - 1 ? Math.floor(maxPts / 2) : 0;
      showTaskResult(
        task.id,
        earned,
        maxPts,
        allOk ? "ok" : earned > 0 ? "partial" : "err",
        allOk
          ? "Genau die richtige Reihenfolge!"
          : "Noch nicht ganz in der richtigen Reihenfolge. Richtige Abfolge: " +
              task.loesung.kurzloesung_schueler
      );
    } else if (task.typ === "richtig_falsch") {
      const stmts = task.richtig_falsch_aussagen;
      let right = 0;
      const details = [];
      stmts.forEach((s, idx) => {
        const key = task.id + ":" + idx;
        const chosen = state.tfSelections[key];
        const ok = chosen === s.ist_richtig;
        if (ok) right += 1;
        details.push(
          "<li><strong>" +
            (ok ? "✓ " : "✗ ") +
            "Aussage " +
            (idx + 1) +
            " (" +
            (s.ist_richtig ? "Richtig" : "Falsch") +
            "):</strong> " +
            s.erklaerung +
            "</li>"
        );
      });
      const earned = Math.round((right / stmts.length) * maxPts);
      const cls = right === stmts.length ? "ok" : right > 0 ? "partial" : "err";
      showTaskResult(
        task.id,
        earned,
        maxPts,
        cls,
        "<ul style='margin:0.3rem 0 0;padding-left:1.2rem;'>" + details.join("") + "</ul>"
      );
    } else if (task.typ === "freitext") {
      const ta = document.getElementById("freitext-" + task.id);
      if (!ta || ta.value.trim().length < 5) {
        showTaskResult(
          task.id,
          0,
          maxPts,
          "err",
          "Schreibe zuerst deine eigene Antwort in das Textfeld, bevor du mit der Musterloesung vergleichst."
        );
        return;
      }
      const scBox = document.getElementById("selfcheck-" + task.id);
      if (scBox) scBox.style.display = "block";
      const checks = Array.from(document.querySelectorAll(".sc-cb-" + task.id));
      const checkedCount = checks.filter((c) => c.checked).length;
      const totalC = checks.length || 1;
      const earned = Math.round((checkedCount / totalC) * maxPts);
      showTaskResult(
        task.id,
        earned,
        maxPts,
        earned === maxPts ? "ok" : "partial",
        "<strong>Musterloesung zum Abgleich:</strong> " +
          task.loesung.kurzloesung_schueler +
          "<br><em>Hake oben ehrlich die Kriterien an, die deine Antwort erfuellt – deine Punktzahl aktualisiert sich sofort!</em>"
      );
    }
  }

  function initTaskButtons() {
    DATA.assessment.aufgaben.forEach((task) => {
      const btn = document.getElementById("check-btn-" + task.id);
      if (btn) {
        btn.addEventListener("click", () => evaluateTask(task));
      }
      if (task.typ === "freitext") {
        document.querySelectorAll(".sc-cb-" + task.id).forEach((cb) => {
          cb.addEventListener("change", () => evaluateTask(task));
        });
      }
    });

    document.querySelectorAll(".refl-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const group = btn.closest(".refl-faces");
        group.querySelectorAll("button").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
      });
    });
  }

  function renderSummaryScore() {
    const coreTasks = DATA.assessment.aufgaben.filter((t) => !t.ist_zusatzaufgabe);
    const bonusTasks = DATA.assessment.aufgaben.filter((t) => t.ist_zusatzaufgabe);

    let coreMax = 0;
    let coreEarned = 0;
    coreTasks.forEach((t) => {
      coreMax += t.punkte;
      coreEarned += state.taskScores[t.id] || 0;
    });

    let bonusEarned = 0;
    let bonusMax = 0;
    bonusTasks.forEach((t) => {
      bonusMax += t.punkte;
      bonusEarned += state.taskScores[t.id] || 0;
    });

    const pct = coreMax > 0 ? Math.min(100, Math.round(((coreEarned + bonusEarned) / coreMax) * 100)) : 0;
    const scoreEl = document.getElementById("final-score-num");
    const msgEl = document.getElementById("final-score-msg");
    if (scoreEl) {
      scoreEl.textContent =
        coreEarned +
        " / " +
        coreMax +
        " P." +
        (bonusMax > 0 ? " (+" + bonusEarned + " Bonus)" : "");
    }

    const sortedKeys = (DATA.assessment.bewertungsschluessel || [])
      .slice()
      .sort((a, b) => b.ab_prozent - a.ab_prozent);
    let chosen = sortedKeys[sortedKeys.length - 1] || {
      stufe: "Auswertung",
      rueckmeldung: "Bearbeite alle Aufgaben im Tab 'Ueben & Testen', um deine Gesamtauswertung zu sehen.",
    };
    for (const k of sortedKeys) {
      if (pct >= k.ab_prozent) {
        chosen = k;
        break;
      }
    }
    if (msgEl) {
      msgEl.innerHTML =
        "<strong>" + chosen.stufe + " (" + pct + "%):</strong> " + chosen.rueckmeldung;
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    initTabsAndReadChecks();
    initClozeChips();
    initOrdering();
    initTrueFalse();
    initHints();
    initTaskButtons();
    updateGlobalProgress();
  });
})();
