(() => {
  "use strict";

  const authBannerEl = document.getElementById("auth-banner");
  const versionBadgeEl = document.getElementById("app-version");
  const shutdownBtn = document.getElementById("shutdown-btn");
  const workspaceGridEl = document.getElementById("workspace-grid");
  const shutdownScreenEl = document.getElementById("shutdown-screen");
  const shutdownModalEl = document.getElementById("shutdown-modal");
  const shutdownCancelBtn = document.getElementById("shutdown-cancel-btn");
  const shutdownConfirmBtn = document.getElementById("shutdown-confirm-btn");

  const modelCardEl = document.getElementById("model-card");
  const modelStatusPillEl = document.getElementById("model-status-pill");
  const voiceInputEl = document.getElementById("voice");
  const voiceDropdownEl = document.getElementById("voice-dropdown");
  const voiceTriggerBtn = document.getElementById("voice-trigger");
  const voiceTriggerTextEl = document.getElementById("voice-trigger-text");
  const voiceListboxEl = document.getElementById("voice-listbox");
  const voiceOptions = Array.from(document.querySelectorAll(".voice-option"));
  const weightsNoteEl = document.getElementById("weights-note");
  const modelErrorEl = document.getElementById("model-error");
  const loadBtn = document.getElementById("load-model-btn");
  const unloadBtn = document.getElementById("unload-model-btn");

  const themeToggleBtn = document.getElementById("theme-toggle-btn");
  const themeIconMoonEl = document.getElementById("theme-icon-moon");
  const themeIconSunEl = document.getElementById("theme-icon-sun");
  const themeToggleLabelEl = document.getElementById("theme-toggle-label");

  const tabUploadBtn = document.getElementById("tab-upload");
  const tabPathBtn = document.getElementById("tab-path");
  const panelUploadEl = document.getElementById("panel-upload");
  const panelPathEl = document.getElementById("panel-path");
  const dropzoneEl = document.getElementById("dropzone");
  const pdfFileInput = document.getElementById("pdf-file");
  const dropzoneTitleEl = document.getElementById("dropzone-title");
  const dropzoneSubEl = document.getElementById("dropzone-sub");
  const pdfPathInput = document.getElementById("pdf-path");
  const inspectPathBtn = document.getElementById("inspect-path-btn");
  const inspectBoxEl = document.getElementById("inspect-box");
  const inspectTitleEl = document.getElementById("inspect-title");
  const inspectMetaEl = document.getElementById("inspect-meta");
  const inspectChaptersListEl = document.getElementById("inspect-chapters-list");
  const sourceErrorEl = document.getElementById("source-error");

  const formatPills = Array.from(document.querySelectorAll(".format-pill"));
  const mergeMasterCheckbox = document.getElementById("merge-master");
  const generateBtn = document.getElementById("generate-btn");

  const progressCardEl = document.getElementById("progress-card");
  const progressTitleEl = document.getElementById("progress-book");
  const progressChapterEl = document.getElementById("progress-chapter");
  const progressFillEl = document.getElementById("progress-fill");
  const progressLeafEl = document.getElementById("progress-leaf");
  const progressPercentEl = document.getElementById("progress-percent");
  const progressStatusEl = document.getElementById("progress-status-label");
  const progressSnippetEl = document.getElementById("progress-snippet");
  const waveformEl = document.getElementById("waveform");
  const cancelBtn = document.getElementById("cancel-btn");

  const outputCardEl = document.getElementById("output-card");
  const outputNoteEl = document.getElementById("output-note");
  const downloadLinkEl = document.getElementById("download-link");
  const downloadZipLinkEl = document.getElementById("download-zip-link");
  const convertAnotherBtn = document.getElementById("convert-another-btn");

  const sceneContainerEl = document.getElementById("scene-container");
  const leafStageEl = document.getElementById("leaf-stage");

  let activeMode = "upload"; // "upload" | "path"
  let selectedFormat = "mp3";
  let modelState = "unloaded";
  let jobActive = false;
  let currentJobId = null;
  let inspectedBookTitle = "";
  let activeEventSource = null;
  let pollTimer = null;
  let modelLoadPollTimer = null;
  let voiceMenuOpen = false;
  let activeVoiceIndex = 0;

  // ------------------------------------------------------------------ Theme & Particle Layer
  function getCurrentTheme() {
    return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
  }

  function syncThemeControls(theme) {
    const isDark = theme === "dark";
    if (themeToggleBtn) {
      themeToggleBtn.setAttribute("aria-pressed", isDark ? "true" : "false");
      themeToggleBtn.setAttribute("aria-label", isDark ? "Switch to light mode" : "Switch to dark mode");
    }
    if (themeIconMoonEl) themeIconMoonEl.hidden = isDark;
    if (themeIconSunEl) themeIconSunEl.hidden = !isDark;
    if (themeToggleLabelEl) themeToggleLabelEl.textContent = isDark ? "Light Mode" : "Dark Mode";
    const sceneSvgEl = sceneContainerEl && sceneContainerEl.querySelector("svg");
    if (sceneSvgEl) {
      sceneSvgEl.setAttribute(
        "aria-label",
        isDark
          ? "Dog wearing headphones beside an open book under a sky-blue moonlit tree"
          : "Golden dog wearing headphones beside an open book under an autumn oak tree"
      );
    }
  }

  function applyTheme(theme, persist = true) {
    const normalized = theme === "dark" ? "dark" : "light";
    if (normalized === "dark") {
      document.documentElement.setAttribute("data-theme", "dark");
    } else {
      document.documentElement.removeAttribute("data-theme");
    }
    if (persist) {
      try {
        localStorage.setItem("woofbook_theme", normalized);
      } catch (_err) {
        // Ignore storage restriction errors
      }
    }
    syncThemeControls(normalized);
    rebuildParticles(normalized);
  }

  // ------------------------------------------------------------------ Page Visibility CPU Guard
  function syncAnimationVisibility() {
    document.body.setAttribute("data-paused", document.hidden ? "true" : "false");
  }
  document.addEventListener("visibilitychange", syncAnimationVisibility);
  syncAnimationVisibility();

  // ------------------------------------------------------------------ Full-Viewport Particle Pool
  function rebuildParticles(theme = getCurrentTheme()) {
    if (!leafStageEl) return;
    leafStageEl.innerHTML = "";
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      return;
    }

    const frag = document.createDocumentFragment();
    if (theme === "dark") {
      const orbColors = ["#E0F2FE", "#BAE6FD", "#7DD3FC", "#38BDF8"];
      const orbCount = 52;
      for (let i = 0; i < orbCount; i++) {
        const orb = document.createElement("div");
        orb.className = "night-particle";
        const leftPct = 1.5 + ((i * 7.3 + (i % 5) * 4.1) % 96.5);
        const dur = 9.5 + (i % 7) * 1.8;
        const delay = -((i * 1.17) % dur);
        const sway = (i % 2 === 0 ? -1 : 1) * (10 + (i % 4) * 7);
        const driftEnd = sway * 1.5;
        const size = 2 + (i % 5);
        const color = orbColors[i % orbColors.length];
        orb.style.left = `${leftPct.toFixed(1)}%`;
        orb.style.width = `${size}px`;
        orb.style.height = `${size}px`;
        orb.style.background = color;
        orb.style.boxShadow = `0 0 ${6 + size * 2}px ${color}`;
        orb.style.setProperty("--dur", `${dur.toFixed(1)}s`);
        orb.style.setProperty("--delay", `${delay.toFixed(2)}s`);
        orb.style.setProperty("--sway", `${sway}px`);
        orb.style.setProperty("--drift-end", `${driftEnd}px`);
        frag.appendChild(orb);
      }
    } else {
      const leafColors = ["#D95314", "#E07016", "#EE9B1B", "#B83E10", "#C85A17"];
      const leafCount = 32;
      const leafPaths = [
        (c) => `<path d="M12 2L9.8 6.4 5.2 5.4 6.8 9.8 3 12.2 6.6 15.2 5.6 18.6 11.2 17.6 11.4 22h1.2l.2-4.4 5.6 1-1-3.4 3.6-3-3.8-2.4 1.6-4.4-4.6 1L12 2z" fill="${c}"/><path d="M12 6.5v11.5" stroke="#5B3018" stroke-width="1" stroke-linecap="round" opacity="0.45"/>`,
        (c) => `<path d="M12 2.5C9.6 4.4 8.5 7 9.2 8.7 7.1 7.9 5.1 9 5.3 11.3c.1 1.4 1.3 2.2.7 3.5-.6 1.2-1.9 2.3-1 3.7.9 1.3 2.8.8 4.4.4 1.2-.3 2-.4 2.6 2.8.6-3.2 1.4-3.1 2.6-2.8 1.6.4 3.5.9 4.4-.4.9-1.4-.4-2.5-1-3.7-.6-1.3.6-2.1.7-3.5.2-2.3-1.8-3.4-3.9-2.6.7-1.7-.4-4.3-2.8-6.2Z" fill="${c}"/><path d="M12 6v14" stroke="#5B3018" stroke-width="1" stroke-linecap="round" opacity="0.45"/>`,
      ];
      for (let i = 0; i < leafCount; i++) {
        const wrap = document.createElement("div");
        wrap.className = "falling-leaf";
        const leftPct = 2 + ((i * 6.9 + (i % 4) * 5.2) % 94.5);
        const dur = 11.5 + (i % 6) * 1.9;
        const delay = -((i * 1.37) % dur);
        const sway = (i % 2 === 0 ? -1 : 1) * (28 + (i % 4) * 14);
        const driftEnd = sway * 1.8;
        const size = 22 + (i % 3) * 5;
        wrap.style.left = `${leftPct.toFixed(1)}%`;
        wrap.style.width = `${size}px`;
        wrap.style.height = `${size}px`;
        wrap.style.setProperty("--dur", `${dur.toFixed(1)}s`);
        wrap.style.setProperty("--delay", `${delay.toFixed(2)}s`);
        wrap.style.setProperty("--sway", `${sway}px`);
        wrap.style.setProperty("--drift-end", `${driftEnd}px`);

        const color = leafColors[i % leafColors.length];
        wrap.innerHTML = `<svg viewBox="0 0 24 24" width="${size}" height="${size}" aria-hidden="true">${leafPaths[i % leafPaths.length](color)}</svg>`;
        frag.appendChild(wrap);
      }
    }
    leafStageEl.appendChild(frag);
  }

  // Inline scene.svg so canopy sway & theme CSS variables apply seamlessly
  async function loadSceneIllustration() {
    if (!sceneContainerEl) return;
    try {
      const res = await fetch("/static/scene.svg", { credentials: "same-origin" });
      if (!res.ok) return;
      const svgText = await res.text();
      sceneContainerEl.innerHTML = svgText;
      const svgEl = sceneContainerEl.querySelector("svg");
      if (svgEl) {
        svgEl.classList.add("scene-svg");
        syncThemeControls(getCurrentTheme());
      }
    } catch (_err) {
      // Non-fatal decorative asset fallback
    }
  }

  // ------------------------------------------------------------------ Custom Voice Dropdown
  function getSelectedVoice() {
    return voiceInputEl ? voiceInputEl.value : "juno";
  }

  function highlightVoiceOption(index) {
    if (!voiceOptions.length) return;
    activeVoiceIndex = ((index % voiceOptions.length) + voiceOptions.length) % voiceOptions.length;
    voiceOptions.forEach((opt, idx) => {
      opt.classList.toggle("is-active", idx === activeVoiceIndex);
    });
    const activeOpt = voiceOptions[activeVoiceIndex];
    if (voiceTriggerBtn && activeOpt && activeOpt.id) {
      voiceTriggerBtn.setAttribute("aria-activedescendant", activeOpt.id);
    }
  }

  function setVoiceValue(value) {
    const matchIdx = voiceOptions.findIndex((opt) => opt.dataset.value === value);
    const chosen = matchIdx >= 0 ? voiceOptions[matchIdx] : voiceOptions[0];
    if (!chosen) return;
    if (voiceInputEl) voiceInputEl.value = chosen.dataset.value;
    if (voiceTriggerTextEl) voiceTriggerTextEl.textContent = chosen.dataset.label || chosen.dataset.value;
    voiceOptions.forEach((opt) => {
      opt.setAttribute("aria-selected", opt === chosen ? "true" : "false");
    });
    highlightVoiceOption(matchIdx >= 0 ? matchIdx : 0);
  }

  function openVoiceMenu() {
    if (!voiceTriggerBtn || !voiceListboxEl || voiceTriggerBtn.disabled || voiceMenuOpen) return;
    voiceMenuOpen = true;
    voiceListboxEl.hidden = false;
    voiceTriggerBtn.setAttribute("aria-expanded", "true");
    if (modelCardEl) modelCardEl.classList.add("is-dropdown-open");
    const selectedIdx = voiceOptions.findIndex((opt) => opt.getAttribute("aria-selected") === "true");
    highlightVoiceOption(selectedIdx >= 0 ? selectedIdx : 0);
  }

  function closeVoiceMenu(restoreFocus = false) {
    if (!voiceMenuOpen) return;
    voiceMenuOpen = false;
    if (voiceListboxEl) voiceListboxEl.hidden = true;
    if (voiceTriggerBtn) {
      voiceTriggerBtn.setAttribute("aria-expanded", "false");
      voiceTriggerBtn.removeAttribute("aria-activedescendant");
    }
    if (modelCardEl) modelCardEl.classList.remove("is-dropdown-open");
    if (restoreFocus && voiceTriggerBtn && !voiceTriggerBtn.disabled) {
      voiceTriggerBtn.focus();
    }
  }

  function setVoiceDisabled(disabled) {
    if (!voiceTriggerBtn) return;
    if (disabled) {
      closeVoiceMenu(false);
    }
    voiceTriggerBtn.disabled = disabled;
    voiceTriggerBtn.setAttribute("aria-disabled", disabled ? "true" : "false");
  }

  if (voiceTriggerBtn && voiceListboxEl) {
    voiceTriggerBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      if (voiceMenuOpen) {
        closeVoiceMenu(false);
      } else {
        openVoiceMenu();
      }
    });

    voiceTriggerBtn.addEventListener("keydown", (e) => {
      if (voiceTriggerBtn.disabled) return;
      if (e.key === "ArrowDown") {
        e.preventDefault();
        if (!voiceMenuOpen) {
          openVoiceMenu();
        } else {
          highlightVoiceOption(activeVoiceIndex + 1);
        }
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        if (!voiceMenuOpen) {
          openVoiceMenu();
        } else {
          highlightVoiceOption(activeVoiceIndex - 1);
        }
      } else if (e.key === "Home" && voiceMenuOpen) {
        e.preventDefault();
        highlightVoiceOption(0);
      } else if (e.key === "End" && voiceMenuOpen) {
        e.preventDefault();
        highlightVoiceOption(voiceOptions.length - 1);
      } else if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        if (!voiceMenuOpen) {
          openVoiceMenu();
        } else {
          const chosen = voiceOptions[activeVoiceIndex];
          if (chosen) setVoiceValue(chosen.dataset.value);
          closeVoiceMenu(true);
        }
      } else if (e.key === "Escape" && voiceMenuOpen) {
        e.preventDefault();
        e.stopPropagation();
        closeVoiceMenu(true);
      } else if (e.key === "Tab" && voiceMenuOpen) {
        closeVoiceMenu(false);
      }
    });

    voiceOptions.forEach((opt, idx) => {
      opt.addEventListener("mouseenter", () => highlightVoiceOption(idx));
      opt.addEventListener("click", (e) => {
        e.stopPropagation();
        setVoiceValue(opt.dataset.value);
        closeVoiceMenu(true);
      });
    });

    document.addEventListener("click", (e) => {
      if (voiceMenuOpen && voiceDropdownEl && !voiceDropdownEl.contains(e.target)) {
        closeVoiceMenu(false);
      }
    });
  }

  if (themeToggleBtn) {
    themeToggleBtn.addEventListener("click", () => {
      applyTheme(getCurrentTheme() === "dark" ? "light" : "dark", true);
    });
  }

  // ------------------------------------------------------------------ Helpers
  function showAuthRequiredBanner() {
    authBannerEl.hidden = false;
  }

  function hideAuthBanner() {
    authBannerEl.hidden = true;
  }

  async function apiFetch(url, options = {}) {
    const res = await fetch(url, {
      credentials: "same-origin",
      ...options,
    });
    if (res.status === 401) {
      showAuthRequiredBanner();
      const err = new Error("Session expired or unauthorized.");
      err.status = 401;
      throw err;
    }
    hideAuthBanner();
    return res;
  }

  function hasValidPdfSource() {
    if (activeMode === "upload") {
      return Boolean(pdfFileInput.files && pdfFileInput.files[0]);
    }
    return pdfPathInput.value.trim().length > 0;
  }

  function syncButtons() {
    const modelLoading = modelState === "downloading" || modelState === "loading";
    const modelReady = modelState === "ready";

    if (modelReady) {
      loadBtn.hidden = true;
      loadBtn.disabled = true;
      loadBtn.textContent = "Load Model";
      unloadBtn.hidden = false;
      unloadBtn.disabled = jobActive;
    } else if (modelLoading) {
      loadBtn.hidden = false;
      loadBtn.disabled = true;
      loadBtn.textContent = modelState === "downloading" ? "Downloading..." : "Loading...";
      unloadBtn.hidden = true;
      unloadBtn.disabled = true;
    } else {
      loadBtn.hidden = false;
      loadBtn.disabled = jobActive;
      loadBtn.textContent = "Load Model";
      unloadBtn.hidden = true;
      unloadBtn.disabled = true;
    }

    setVoiceDisabled(modelLoading || modelReady || jobActive);
    generateBtn.disabled = !modelReady || !hasValidPdfSource() || jobActive;
    cancelBtn.disabled = !jobActive;
  }

  // ------------------------------------------------------------------ Model Lifecycle
  function applyModelStatus(data) {
    modelState = data.state || "unloaded";
    if (data.version && versionBadgeEl) {
      versionBadgeEl.textContent = `v${data.version}`;
      versionBadgeEl.hidden = false;
    }

    const labelMap = {
      unloaded: "Unloaded",
      downloading: "Downloading weights...",
      loading: "Loading model...",
      ready: "Ready",
      error: "Error",
    };

    modelStatusPillEl.dataset.state = modelState;
    modelStatusPillEl.textContent = labelMap[modelState] || modelState;

    if (data.voice && (getSelectedVoice() !== data.voice) && !jobActive && modelState === "ready") {
      setVoiceValue(data.voice);
    }

    if (modelState === "ready") {
      const voiceLabel = data.voice ? data.voice : "juno";
      weightsNoteEl.textContent = `Weights loaded in RAM (39 MB | voice: ${voiceLabel})`;
    } else if (data.weights_cached) {
      weightsNoteEl.textContent = "Weights cached locally (39 MB | underdog_woof)";
    } else {
      weightsNoteEl.textContent = "Weights not cached yet (downloads ~39 MB on first load)";
    }

    if (modelState === "error" && data.error) {
      modelErrorEl.textContent = data.error;
      modelErrorEl.hidden = false;
    } else {
      modelErrorEl.textContent = "";
      modelErrorEl.hidden = true;
    }

    syncButtons();
  }

  async function refreshModelStatus() {
    try {
      const res = await apiFetch("/api/model/status");
      if (!res.ok) return;
      const data = await res.json();
      applyModelStatus(data);
    } catch (_err) {
      // Handled by apiFetch if 401
    }
  }

  loadBtn.addEventListener("click", async () => {
    modelErrorEl.hidden = true;
    applyModelStatus({ state: "loading", weights_cached: true });
    if (modelLoadPollTimer) clearInterval(modelLoadPollTimer);
    modelLoadPollTimer = setInterval(refreshModelStatus, 400);

    try {
      const res = await apiFetch("/api/model/load", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ voice: getSelectedVoice() }),
      });
      const data = await res.json();
      if (!res.ok) {
        applyModelStatus({
          state: "error",
          error: data.detail || "Failed to load model.",
        });
      } else {
        applyModelStatus(data);
      }
    } catch (err) {
      if (err.status !== 401) {
        applyModelStatus({ state: "error", error: String(err.message || err) });
      }
    } finally {
      if (modelLoadPollTimer) {
        clearInterval(modelLoadPollTimer);
        modelLoadPollTimer = null;
      }
      await refreshModelStatus();
    }
  });

  unloadBtn.addEventListener("click", async () => {
    modelErrorEl.hidden = true;
    try {
      const res = await apiFetch("/api/model/unload", { method: "POST" });
      const data = await res.json();
      if (!res.ok) {
        modelErrorEl.textContent = data.detail || "Unable to unload model.";
        modelErrorEl.hidden = false;
      } else {
        applyModelStatus(data);
      }
    } catch (err) {
      if (err.status !== 401) {
        modelErrorEl.textContent = String(err.message || err);
        modelErrorEl.hidden = false;
      }
    }
  });

  // ------------------------------------------------------------------ PDF Source & Inspection
  function clearInspectPreview() {
    inspectBoxEl.hidden = true;
    inspectTitleEl.textContent = "";
    inspectMetaEl.textContent = "";
    inspectChaptersListEl.innerHTML = "";
    inspectedBookTitle = "";
  }

  function setSourceError(msg) {
    if (!msg) {
      sourceErrorEl.hidden = true;
      sourceErrorEl.textContent = "";
    } else {
      sourceErrorEl.hidden = false;
      sourceErrorEl.textContent = msg;
    }
  }

  function switchSourceTab(mode) {
    activeMode = mode;
    const isUpload = mode === "upload";
    tabUploadBtn.setAttribute("aria-selected", isUpload ? "true" : "false");
    tabPathBtn.setAttribute("aria-selected", isUpload ? "false" : "true");
    panelUploadEl.hidden = !isUpload;
    panelPathEl.hidden = isUpload;

    // Clear the inactive input so XOR validation is never violated accidentally.
    if (isUpload) {
      pdfPathInput.value = "";
    } else {
      pdfFileInput.value = "";
      dropzoneTitleEl.textContent = "Drag & drop PDF here";
      dropzoneSubEl.textContent = "or click to browse local files (.pdf)";
    }
    setSourceError("");
    clearInspectPreview();
    syncButtons();
  }

  tabUploadBtn.addEventListener("click", () => switchSourceTab("upload"));
  tabPathBtn.addEventListener("click", () => switchSourceTab("path"));

  async function inspectCurrentPdf() {
    setSourceError("");
    if (!hasValidPdfSource()) {
      clearInspectPreview();
      return;
    }

    try {
      let res;
      if (activeMode === "upload") {
        const file = pdfFileInput.files[0];
        const fd = new FormData();
        fd.append("file", file);
        res = await apiFetch("/api/pdf/inspect", { method: "POST", body: fd });
      } else {
        res = await apiFetch("/api/pdf/inspect", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ pdf_path: pdfPathInput.value.trim() }),
        });
      }

      const data = await res.json();
      if (!res.ok) {
        clearInspectPreview();
        setSourceError(data.detail || "Unable to inspect PDF.");
        return;
      }

      inspectedBookTitle = data.title || "";
      inspectTitleEl.textContent = data.title || "Untitled PDF";
      const chapterCount = Array.isArray(data.chapters) ? data.chapters.length : 0;
      inspectMetaEl.textContent = `${data.author || "Unknown Author"} | ${data.pages || 0} page(s) | ${chapterCount} chapter(s)`;

      inspectChaptersListEl.innerHTML = "";
      for (const ch of data.chapters || []) {
        const li = document.createElement("li");
        li.textContent = `${ch.title} (Pages ${ch.start_page}-${ch.end_page}, ${ch.total_words} words)`;
        inspectChaptersListEl.appendChild(li);
      }
      inspectBoxEl.hidden = false;
    } catch (err) {
      if (err.status !== 401) {
        clearInspectPreview();
        setSourceError(String(err.message || err));
      }
    }
  }

  pdfFileInput.addEventListener("change", () => {
    const file = pdfFileInput.files[0];
    if (file) {
      dropzoneTitleEl.textContent = file.name;
      const mb = (file.size / (1024 * 1024)).toFixed(2);
      dropzoneSubEl.textContent = `${mb} MB selected`;
    } else {
      dropzoneTitleEl.textContent = "Drag & drop PDF here";
      dropzoneSubEl.textContent = "or click to browse local files (.pdf)";
    }
    syncButtons();
    inspectCurrentPdf();
  });

  ["dragenter", "dragover"].forEach((evtName) => {
    dropzoneEl.addEventListener(evtName, (e) => {
      e.preventDefault();
      dropzoneEl.classList.add("is-dragover");
    });
  });

  ["dragleave", "drop"].forEach((evtName) => {
    dropzoneEl.addEventListener(evtName, (e) => {
      e.preventDefault();
      dropzoneEl.classList.remove("is-dragover");
    });
  });

  dropzoneEl.addEventListener("drop", (e) => {
    const dropped = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (!dropped) return;
    const dt = new DataTransfer();
    dt.items.add(dropped);
    pdfFileInput.files = dt.files;
    pdfFileInput.dispatchEvent(new Event("change"));
  });

  pdfPathInput.addEventListener("input", () => {
    setSourceError("");
    syncButtons();
  });

  pdfPathInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      inspectCurrentPdf();
    }
  });

  inspectPathBtn.addEventListener("click", inspectCurrentPdf);

  formatPills.forEach((pill) => {
    pill.addEventListener("click", () => {
      selectedFormat = pill.dataset.format || "mp3";
      formatPills.forEach((p) => {
        p.setAttribute("aria-pressed", p === pill ? "true" : "false");
      });
    });
  });

  // ------------------------------------------------------------------ Job Conversion & Live Progress
  function stopStreamingAndPolling() {
    if (activeEventSource) {
      activeEventSource.close();
      activeEventSource = null;
    }
    if (pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  function computeOverallPercent(job) {
    const p = job.progress || {};
    if (job.status === "completed") return 100;
    const totalChapters = Number(p.total_chapters || 0);
    const chapterIndex = Number(p.chapter_index || 0);
    const chapterPct = Number(p.percent || 0);
    if (totalChapters > 0 && chapterIndex > 0) {
      const overall = ((chapterIndex - 1) + (chapterPct / 100)) / totalChapters * 100;
      return Math.max(0, Math.min(100, Math.round(overall)));
    }
    return Math.max(0, Math.min(100, Math.round(chapterPct)));
  }

  function renderJobSnapshot(job) {
    const p = job.progress || {};
    const status = job.status || "queued";
    const pct = computeOverallPercent(job);
    const displayTitle = inspectedBookTitle || job.pdf_filename || "Audiobook";

    progressTitleEl.textContent = `Converting: ${displayTitle}`;
    if (p.total_chapters > 0) {
      const chTitle = p.chapter_title ? `: "${p.chapter_title}"` : "";
      progressChapterEl.textContent = `Chapter ${p.chapter_index || 0} / ${p.total_chapters}${chTitle}`;
    } else {
      progressChapterEl.textContent = "Preparing chapters...";
    }

    progressFillEl.style.width = `${pct}%`;
    progressLeafEl.style.left = `${pct}%`;
    progressPercentEl.textContent = `${pct}% Complete`;
    progressStatusEl.textContent = status.toUpperCase();
    progressSnippetEl.textContent = job.error ? job.error : (p.message || status);

    const running = status === "queued" || status === "running";
    jobActive = running;
    waveformEl.classList.toggle("is-active", running);
    progressCardEl.hidden = false;

    if (status === "completed") {
      stopStreamingAndPolling();
      outputCardEl.hidden = false;
      const fmtUpper = (job.audio_format || selectedFormat).toUpperCase();
      downloadLinkEl.textContent = `Download Audiobook (${fmtUpper})`;
      downloadLinkEl.href = `/api/jobs/${job.job_id}/download`;
      downloadZipLinkEl.href = `/api/jobs/${job.job_id}/download?bundle=zip`;
      outputNoteEl.textContent = `Completed ${job.chapters ? job.chapters.length : 1} chapter(s) in ${fmtUpper}.`;
      refreshModelStatus();
    } else if (status === "cancelled" || status === "failed") {
      stopStreamingAndPolling();
      outputCardEl.hidden = true;
      refreshModelStatus();
    }

    syncButtons();
  }

  function startFallbackPolling(jobId) {
    if (pollTimer) return;
    pollTimer = setInterval(async () => {
      try {
        const res = await apiFetch(`/api/jobs/${jobId}`);
        if (!res.ok) {
          stopStreamingAndPolling();
          return;
        }
        const job = await res.json();
        renderJobSnapshot(job);
      } catch (_err) {
        stopStreamingAndPolling();
      }
    }, 750);
  }

  generateBtn.addEventListener("click", async () => {
    setSourceError("");
    if (modelState !== "ready") {
      setSourceError("Load the TTS model first before generating.");
      return;
    }
    if (!hasValidPdfSource()) {
      setSourceError("Select a PDF file or enter a local PDF path.");
      return;
    }

    stopStreamingAndPolling();
    outputCardEl.hidden = true;
    jobActive = true;
    syncButtons();

    try {
      let res;
      if (activeMode === "upload") {
        const fd = new FormData();
        fd.append("file", pdfFileInput.files[0]);
        fd.append("voice", getSelectedVoice());
        fd.append("audio_format", selectedFormat);
        fd.append("merge_master", mergeMasterCheckbox.checked ? "true" : "false");
        res = await apiFetch("/api/jobs", { method: "POST", body: fd });
      } else {
        res = await apiFetch("/api/jobs", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            pdf_path: pdfPathInput.value.trim(),
            voice: getSelectedVoice(),
            audio_format: selectedFormat,
            merge_master: mergeMasterCheckbox.checked,
          }),
        });
      }

      const data = await res.json();
      if (!res.ok) {
        jobActive = false;
        syncButtons();
        setSourceError(data.detail || `Error (${res.status}) starting conversion.`);
        return;
      }

      currentJobId = data.job_id;
      progressCardEl.hidden = false;
      progressFillEl.style.width = "0%";
      progressLeafEl.style.left = "0%";
      progressPercentEl.textContent = "0% Complete";
      progressStatusEl.textContent = "QUEUED";
      progressSnippetEl.textContent = "Queued for synthesis...";
      waveformEl.classList.add("is-active");
      refreshModelStatus();

      activeEventSource = new EventSource(`/api/jobs/${currentJobId}/events`);
      activeEventSource.onmessage = (event) => {
        const snapshot = JSON.parse(event.data);
        renderJobSnapshot(snapshot);
      };
      activeEventSource.onerror = () => {
        if (activeEventSource) {
          activeEventSource.close();
          activeEventSource = null;
        }
        if (currentJobId && jobActive) {
          startFallbackPolling(currentJobId);
        }
      };
    } catch (err) {
      jobActive = false;
      syncButtons();
      if (err.status !== 401) {
        setSourceError(String(err.message || err));
      }
    }
  });

  cancelBtn.addEventListener("click", async () => {
    if (!currentJobId) return;
    cancelBtn.disabled = true;
    try {
      const res = await apiFetch(`/api/jobs/${currentJobId}/cancel`, { method: "POST" });
      if (res.ok) {
        renderJobSnapshot(await res.json());
      }
    } catch (_err) {
      // Handled by apiFetch
    }
  });

  convertAnotherBtn.addEventListener("click", async () => {
    stopStreamingAndPolling();
    if (currentJobId) {
      try {
        await apiFetch(`/api/jobs/${currentJobId}`, { method: "DELETE" });
      } catch (_err) {
        // Non-fatal cleanup
      }
      currentJobId = null;
    }
    outputCardEl.hidden = true;
    progressCardEl.hidden = true;
    switchSourceTab(activeMode);
  });

  // ------------------------------------------------------------------ Shutdown Modal
  function openShutdownModal() {
    if (!shutdownModalEl) return;
    shutdownModalEl.hidden = false;
    if (shutdownCancelBtn) shutdownCancelBtn.focus();
  }

  function closeShutdownModal() {
    if (!shutdownModalEl) return;
    shutdownModalEl.hidden = true;
    shutdownBtn.focus();
  }

  shutdownBtn.addEventListener("click", openShutdownModal);

  if (shutdownCancelBtn) {
    shutdownCancelBtn.addEventListener("click", closeShutdownModal);
  }

  if (shutdownModalEl) {
    shutdownModalEl.addEventListener("click", (e) => {
      if (e.target === shutdownModalEl) {
        closeShutdownModal();
      }
    });
  }

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && shutdownModalEl && !shutdownModalEl.hidden) {
      closeShutdownModal();
    }
  });

  if (shutdownConfirmBtn) {
    shutdownConfirmBtn.addEventListener("click", async () => {
      shutdownConfirmBtn.disabled = true;
      shutdownBtn.disabled = true;
      if (shutdownCancelBtn) shutdownCancelBtn.disabled = true;
      stopStreamingAndPolling();
      try {
        await apiFetch("/api/shutdown", { method: "POST" });
      } catch (_err) {
        // Server may close socket immediately
      }
      if (shutdownModalEl) shutdownModalEl.hidden = true;
      if (workspaceGridEl) workspaceGridEl.hidden = true;
      shutdownScreenEl.hidden = false;
    });
  }

  // Initialize
  setVoiceValue(getSelectedVoice());
  applyTheme(getCurrentTheme(), false);
  loadSceneIllustration();
  refreshModelStatus();
})();
