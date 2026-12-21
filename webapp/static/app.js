(function () {
  "use strict";

  let pollTimer = null;
  let allPackages = [];
  let referenceFiles = []; // { name, mime, size, data_base64 }

  function $(id) { return document.getElementById(id); }

  function applyTheme(theme) {
    const t = theme === "light" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", t);
    try { localStorage.setItem("lernapp_theme", t); } catch (_) {}
    const btn = $("btn-theme");
    if (btn) btn.textContent = t === "dark" ? "Hell-Modus" : "Dark Mode";
  }

  function switchTab(name) {
    document.querySelectorAll(".tab").forEach((t) => {
      t.classList.toggle("active", t.dataset.tab === name);
    });
    document.querySelectorAll(".panel").forEach((p) => {
      p.classList.toggle("active", p.id === "tab-" + name);
    });
    if (name === "library") loadLibrary();
    if (name === "settings") loadSettings();
  }

  async function api(path, options) {
    const resp = await fetch(path, options);
    const data = await resp.json();
    if (!resp.ok) {
      throw new Error(data.error || ("HTTP " + resp.status));
    }
    return data;
  }

  function formatSize(bytes) {
    if (bytes < 1024) return bytes + " B";
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
    return (bytes / (1024 * 1024)).toFixed(1) + " MB";
  }

  function renderRefChips() {
    const box = $("ref-chips");
    if (!box) return;
    box.innerHTML = "";
    referenceFiles.forEach((f, idx) => {
      const chip = document.createElement("span");
      chip.className = "ref-chip";
      const label = document.createElement("span");
      label.textContent = f.name + " (" + formatSize(f.size) + ")";
      const rm = document.createElement("button");
      rm.type = "button";
      rm.title = "Entfernen";
      rm.textContent = "×";
      rm.addEventListener("click", () => {
        referenceFiles.splice(idx, 1);
        renderRefChips();
      });
      chip.appendChild(label);
      chip.appendChild(rm);
      box.appendChild(chip);
    });
  }

  function addFiles(fileList) {
    const MAX_BYTES = 8 * 1024 * 1024;
    Array.from(fileList || []).forEach((file) => {
      if (file.size > MAX_BYTES) {
        $("create-error").textContent = "Datei '" + file.name + "' ist groesser als 8 MB und wurde uebersprungen.";
        $("create-error").style.display = "block";
        return;
      }
      const reader = new FileReader();
      reader.onload = () => {
        const dataUrl = String(reader.result || "");
        const b64 = dataUrl.includes(",") ? dataUrl.split(",", 2)[1] : dataUrl;
        referenceFiles.push({
          name: file.name,
          mime: file.type || "",
          size: file.size,
          data_base64: b64,
        });
        renderRefChips();
      };
      reader.readAsDataURL(file);
    });
  }

  function initDropzone() {
    const dz = $("ref-dropzone");
    const inp = $("f-ref-files");
    if (!dz || !inp) return;

    dz.addEventListener("click", () => inp.click());
    dz.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        inp.click();
      }
    });
    inp.addEventListener("change", () => {
      addFiles(inp.files);
      inp.value = "";
    });
    dz.addEventListener("dragover", (e) => {
      e.preventDefault();
      dz.classList.add("dragover");
    });
    dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
    dz.addEventListener("drop", (e) => {
      e.preventDefault();
      dz.classList.remove("dragover");
      addFiles(e.dataTransfer.files);
    });
  }

  async function checkLlmStatus() {
    const pill = $("llm-pill");
    const txt = $("llm-pill-text");
    try {
      const res = await api("/api/llm/test");
      pill.classList.remove("status-unknown", "status-ok", "status-err");
      if (res.ok) {
        pill.classList.add("status-ok");
        txt.textContent = "llama.cpp aktiv (" + res.active_model + ")";
      } else {
        pill.classList.add("status-err");
        txt.textContent = "llama.cpp nicht erreichbar";
      }
      return res;
    } catch (e) {
      pill.classList.remove("status-unknown", "status-ok");
      pill.classList.add("status-err");
      txt.textContent = "Verbindungsfehler";
      return { ok: false, error: e.message };
    }
  }

  function fileLabel(name) {
    const map = {
      "index.html": "Uebersicht",
      "interaktiv_schueler.html": "Interaktive Schueler-App",
      "interaktiv_lehrer_uebersicht.html": "Lehrer-Begleitblatt",
      "druck_arbeitsblatt_schueler.pdf": "Arbeitsblatt (PDF)",
      "druck_hilfekarten.pdf": "Hilfekarten (PDF)",
      "druck_lehrer_loesungsheft.pdf": "Loesungsheft (PDF)",
      "druck_arbeitsblatt_schueler.html": "Arbeitsblatt (HTML)",
      "druck_hilfekarten.html": "Hilfekarten (HTML)",
      "druck_lehrer_loesungsheft.html": "Loesungsheft (HTML)",
    };
    return map[name] || name;
  }

  function renderFileLinks(pkgName, files) {
    const preferred = files.filter((f) => f.endsWith(".pdf") || f.startsWith("interaktiv_") || f === "index.html");
    const list = preferred.length ? preferred : files;
    const encPkg = encodeURIComponent(pkgName);
    let html = list
      .map(
        (f) =>
          '<a class="btn btn-secondary btn-sm" target="_blank" href="/files/' +
          encPkg +
          "/" +
          encodeURIComponent(f) +
          '">' +
          fileLabel(f) +
          "</a>"
      )
      .join("");
    html +=
      '<a class="btn btn-primary btn-sm" href="/api/packages/' +
      encPkg +
      '/zip">Alles als ZIP</a>';
    return '<div class="file-links">' + html + "</div>";
  }

  function renderJob(job) {
    if (!job || job.status === "idle") return;
    $("job-title").textContent = job.params ? job.params.thema : "Auftrag " + job.job_id;
    $("job-meta").textContent =
      (job.params ? job.params.fach + " · Kl. " + job.params.schuljahr + " " + job.params.schultyp + " · Modus: " + job.params.ausgabe_modus : "") +
      " · Status: " + job.status;
    $("job-bar").style.width = (job.progress || 0) + "%";
    $("job-phase").textContent = job.phase || "";
    $("job-pct").textContent = (job.progress || 0) + " %";
    $("job-logs").textContent = (job.logs || []).join("\n") || "Starte...";
    $("job-logs").scrollTop = $("job-logs").scrollHeight;

    const cancelBtn = $("btn-cancel");
    cancelBtn.style.display = job.status === "running" ? "inline-flex" : "none";
    cancelBtn.dataset.jobId = job.job_id;

    const errBox = $("job-error");
    if (job.error) {
      errBox.style.display = "block";
      errBox.textContent = job.error;
    } else {
      errBox.style.display = "none";
    }

    const resBox = $("job-result");
    if (job.status === "completed" && job.result) {
      const r = job.result;
      resBox.style.display = "block";
      resBox.innerHTML =
        "<strong>Fertig: " +
        r.titel +
        "</strong><div class='muted'>Quality Gate: " +
        (r.quality_score ?? "-") +
        "/100 · Woerter: " +
        r.words +
        " · Geschaetzte Dauer: ca. " +
        (r.student_minutes ?? "-") +
        " Min.</div>" +
        renderFileLinks(r.package_name, r.generated_files || []);
    } else {
      resBox.style.display = "none";
    }

    if (job.status !== "running" && pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
      $("btn-start").disabled = false;
      loadLibrary();
    }
  }

  function startPolling() {
    if (pollTimer) clearInterval(pollTimer);
    pollTimer = setInterval(async () => {
      try {
        const job = await api("/api/jobs/current");
        renderJob(job);
      } catch (_) {}
    }, 1200);
  }

  async function loadLibrary() {
    const container = $("lib-list");
    try {
      const data = await api("/api/packages");
      allPackages = data.packages || [];
      filterAndRenderLibrary();
    } catch (e) {
      container.innerHTML = '<div class="alert alert-err">' + e.message + "</div>";
    }
  }

  function loadTemplateToForm(pkg) {
    const p = pkg.params || {};
    $("f-thema").value = p.thema || pkg.titel || "";
    $("f-fach").value = p.fach || pkg.fach || "";
    $("f-schuljahr").value = p.schuljahr || pkg.schuljahr || 5;
    $("f-schultyp").value = p.schultyp || pkg.schultyp || "Gymnasium";
    $("f-dauer").value = p.lerndauer_minuten || pkg.lerndauer_minuten || 45;
    $("f-modus").value = p.ausgabe_modus || pkg.ausgabe_modus || "druckfaehig";
    $("f-szenario").value = p.einsatzszenario || "selbstlernen";
    $("f-diff").value = p.differenzierung || "dreistufig";
    $("f-sprache").value = p.sprachniveau || "regulaer";
    $("f-bundesland").value = p.bundesland || "Allgemein (DACH)";
    $("f-web").value = p.web_recherche || "aus";
    $("f-kontext").value = p.kontext || "";
    $("f-vorwissen").value = p.vorwissen || "";
    $("f-ausschluesse").value = p.ausschluesse || "";
    $("f-ref-text").value = p.referenz_text || "";
    $("f-neu").checked = true;

    referenceFiles = [];
    renderRefChips();

    const errBox = $("create-error");
    errBox.className = "alert alert-ok";
    errBox.textContent =
      "Vorlage '" + (pkg.titel || pkg.package_name) + "' wurde geladen. Du kannst jetzt alle Felder anpassen und einen neuen Lauf starten.";
    errBox.style.display = "block";

    switchTab("create");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function deletePackage(pkg) {
    if (!confirm("Lernpaket '" + (pkg.titel || pkg.package_name) + "' wirklich dauerhaft loeschen?")) {
      return;
    }
    try {
      await api("/api/packages/" + encodeURIComponent(pkg.package_name), { method: "DELETE" });
      await loadLibrary();
    } catch (err) {
      alert("Loeschen fehlgeschlagen: " + err.message);
    }
  }

  function filterAndRenderLibrary() {
    const q = ($("lib-search").value || "").trim().toLowerCase();
    const list = allPackages.filter(
      (p) =>
        !q ||
        (p.titel || "").toLowerCase().includes(q) ||
        (p.fach || "").toLowerCase().includes(q) ||
        (p.package_name || "").toLowerCase().includes(q)
    );
    const container = $("lib-list");
    if (!list.length) {
      container.innerHTML = '<div class="muted">Keine Lernpakete gefunden.</div>';
      return;
    }
    container.innerHTML = "";
    list.forEach((p) => {
      const card = document.createElement("div");
      card.className = "pkg-card";
      card.innerHTML =
        '<div class="row-between">' +
        "<strong>" + (p.titel || p.package_name) + "</strong>" +
        '<div style="display:flex;align-items:center;gap:0.45rem;flex-wrap:wrap;">' +
        "<span class='muted'>" + (p.quality_score != null ? "Score: " + p.quality_score + "/100" : "") + "</span>" +
        '<button type="button" class="btn btn-secondary btn-sm btn-rerun" title="Alle Felder auf Tab 1 wiederherstellen">Als Vorlage / Neu starten</button>' +
        '<button type="button" class="btn btn-danger btn-sm btn-delete" title="Paket dauerhaft loeschen">Loeschen</button>' +
        "</div></div>" +
        '<div class="muted">' +
        p.fach +
        " · Kl. " +
        p.schuljahr +
        " (" +
        p.schultyp +
        ") · " +
        p.lerndauer_minuten +
        " Min. · Modus: " +
        p.ausgabe_modus +
        "</div>" +
        renderFileLinks(p.package_name, p.files || []);

      card.querySelector(".btn-rerun").addEventListener("click", () => loadTemplateToForm(p));
      card.querySelector(".btn-delete").addEventListener("click", () => deletePackage(p));
      container.appendChild(card);
    });
  }

  async function loadSettings() {
    try {
      const cfg = await api("/api/config");
      $("s-url").value = cfg.llm_base_url || "http://localhost:8080/v1";
      $("s-model").value = cfg.llm_model || "";
      $("s-key").value = cfg.llm_api_key || "";
      $("s-temp").value = cfg.temperature ?? 0.35;
      $("s-timeout").value = cfg.timeout_seconds ?? 300;
      $("s-rev").value = cfg.max_revisions ?? 2;
      $("s-web-default").value = cfg.web_search_mode || "aus";
      $("s-port").value = cfg.server_port ?? 8766;
      $("s-domains").value = (cfg.allowed_domains || []).join("\n");
      $("f-web").value = cfg.web_search_mode || "aus";
    } catch (_) {}
  }

  document.addEventListener("DOMContentLoaded", async () => {
    let savedTheme = "dark";
    try { savedTheme = localStorage.getItem("lernapp_theme") || "dark"; } catch (_) {}
    applyTheme(savedTheme);

    $("btn-theme").addEventListener("click", () => {
      const cur = document.documentElement.getAttribute("data-theme") || "dark";
      applyTheme(cur === "dark" ? "light" : "dark");
    });

    $("btn-shutdown").addEventListener("click", async () => {
      if (!confirm("LernApp-Hintergrundserver jetzt beenden?")) return;
      try {
        await api("/api/server/shutdown", { method: "POST" });
        document.body.innerHTML =
          '<div style="max-width:520px;margin:4rem auto;text-align:center;font-family:Segoe UI,sans-serif;color:#e2e8f0;">' +
          "<h2>LernApp wurde beendet</h2>" +
          "<p>Du kannst dieses Browser-Tab jetzt schliessen und die App jederzeit wieder ueber <code>start.bat</code> starten.</p>" +
          "</div>";
      } catch (_) {}
    });

    document.querySelectorAll(".tab").forEach((t) => {
      t.addEventListener("click", () => switchTab(t.dataset.tab));
    });

    initDropzone();

    $("create-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      $("create-error").className = "alert alert-err";
      $("create-error").style.display = "none";
      const payload = {
        thema: $("f-thema").value.trim(),
        fach: $("f-fach").value.trim(),
        schuljahr: parseInt($("f-schuljahr").value, 10),
        schultyp: $("f-schultyp").value,
        lerndauer_minuten: parseInt($("f-dauer").value, 10),
        ausgabe_modus: $("f-modus").value,
        einsatzszenario: $("f-szenario").value,
        differenzierung: $("f-diff").value,
        sprachniveau: $("f-sprache").value,
        bundesland: $("f-bundesland").value.trim() || "Allgemein (DACH)",
        web_recherche: $("f-web").value,
        kontext: $("f-kontext").value.trim() || "Alltagsnah und altersgerecht",
        vorwissen: $("f-vorwissen").value.trim() || "Lehrplanuebliches Vorwissen der vorherigen Klassenstufe",
        ausschluesse: $("f-ausschluesse").value.trim(),
        referenz_text: $("f-ref-text").value.trim(),
        referenz_dateien: referenceFiles.map((f) => ({
          name: f.name,
          mime: f.mime,
          data_base64: f.data_base64,
        })),
        neu_generieren: $("f-neu").checked,
      };
      try {
        $("btn-start").disabled = true;
        const job = await api("/api/jobs", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        renderJob(job);
        switchTab("progress");
        startPolling();
      } catch (err) {
        $("btn-start").disabled = false;
        $("create-error").textContent = err.message;
        $("create-error").style.display = "block";
      }
    });

    $("btn-cancel").addEventListener("click", async () => {
      const jid = $("btn-cancel").dataset.jobId;
      if (!jid) return;
      await api("/api/jobs/" + encodeURIComponent(jid) + "/cancel", { method: "POST" });
    });

    $("lib-search").addEventListener("input", filterAndRenderLibrary);
    $("btn-refresh-lib").addEventListener("click", loadLibrary);

    $("settings-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const msg = $("settings-msg");
      try {
        const domains = $("s-domains")
          .value.split(/\r?\n/)
          .map((d) => d.trim())
          .filter(Boolean);
        await api("/api/config", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            llm_base_url: $("s-url").value.trim(),
            llm_model: $("s-model").value.trim(),
            llm_api_key: $("s-key").value.trim(),
            temperature: parseFloat($("s-temp").value),
            timeout_seconds: parseInt($("s-timeout").value, 10),
            max_revisions: parseInt($("s-rev").value, 10),
            web_search_mode: $("s-web-default").value,
            server_port: parseInt($("s-port").value, 10) || 8766,
            allowed_domains: domains,
          }),
        });
        msg.className = "alert alert-ok";
        msg.textContent = "Einstellungen gespeichert.";
        msg.style.display = "block";
        checkLlmStatus();
      } catch (err) {
        msg.className = "alert alert-err";
        msg.textContent = err.message;
        msg.style.display = "block";
      }
    });

    $("btn-test-llm").addEventListener("click", async () => {
      const msg = $("settings-msg");
      const res = await checkLlmStatus();
      msg.style.display = "block";
      if (res.ok) {
        msg.className = "alert alert-ok";
        msg.textContent = "Verbindung erfolgreich! Aktives Modell: " + res.active_model;
      } else {
        msg.className = "alert alert-err";
        msg.textContent = "Keine Verbindung zu " + (res.base_url || "llama.cpp") + ": " + res.error;
      }
    });

    await loadSettings();
    await checkLlmStatus();
    const cur = await api("/api/jobs/current");
    if (cur && cur.status === "running") {
      renderJob(cur);
      startPolling();
    }
  });
})();
