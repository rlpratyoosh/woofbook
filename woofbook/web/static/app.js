(() => {
  "use strict";

  const authBannerEl = document.getElementById("auth-banner");
  const connBadgeEl = document.getElementById("conn-badge");
  const connTextEl = document.getElementById("conn-text");
  const versionBadgeEl = document.getElementById("app-version");
  const shutdownBtn = document.getElementById("shutdown-btn");
  const appShellEl = document.getElementById("app-shell");
  const shutdownScreenEl = document.getElementById("shutdown-screen");

  const modelStatusPillEl = document.getElementById("model-status-pill");
  const voiceSelectEl = document.getElementById("voice");
  const weightsNoteEl = document.getElementById("weights-note");
  const modelErrorEl = document.getElementById("model-error");
  const loadBtn = document.getElementById("load-model-btn");
  const unloadBtn = document.getElementById("unload-model-btn");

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

  // ------------------------------------------------------------------ Page Visibility CPU Guard
  function syncAnimationVisibility() {
    document.body.setAttribute("data-paused", document.hidden ? "true" : "false");
  }
  document.addEventListener("visibilitychange", syncAnimationVisibility);
  syncAnimationVisibility();

  // ------------------------------------------------------------------ Falling Leaves Pool (14 GPU-composited leaves)
  function initFallingLeaves() {
    if (!leafStageEl) return;
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      return;
    }
    const colors = ["#C85A17", "#D97706", "#E59224", "#B34714", "#DF7D1C"];
    const leafCount = 14;
    const frag = document.createDocumentFragment();
    for (let i = 0; i < leafCount; i++) {
      const wrap = document.createElement("div");
      wrap.className = "falling-leaf";
      const leftPct = 4 + ((i * 7.1) % 92);
      const dur = 11 + (i % 6) * 2.1;
      const delay = -(i * 1.45);
      const sway = (i % 2 === 0 ? -1 : 1) * (35 + (i % 4) * 14);
      const driftEnd = sway * 1.9;
      const size = 16 + (i % 4) * 4;
      wrap.style.left = `${leftPct.toFixed(1)}%`;
      wrap.style.width = `${size}px`;
      wrap.style.height = `${size}px`;
      wrap.style.setProperty("--dur", `${dur.toFixed(1)}s`);
      wrap.style.setProperty("--delay", `${delay.toFixed(2)}s`);
      wrap.style.setProperty("--sway", `${sway}px`);
      wrap.style.setProperty("--drift-end", `${driftEnd}px`);

      const color = colors[i % colors.length];
      wrap.innerHTML = `<svg viewBox="0 0 24 24" width="${size}" height="${size}" aria-hidden="true"><path d="M12 2C9.5 6.2 5 8.2 4 13.4c-.6 3.1 2.2 5.6 5.6 5.8-.3 1.1-.6 2.1-1.1 2.8h2.2c.4-.8.7-1.7.9-2.8 3.6-.1 6.8-2.4 6.4-5.9C17.4 8.2 14.2 6.2 12 2z" fill="${color}"/><path d="M12 6v13" stroke="#78350F" stroke-width="1.1" stroke-linecap="round" opacity="0.45"/></svg>`;
      frag.appendChild(wrap);
    }
    leafStageEl.appendChild(frag);
  }

  // Inline scene.svg so canopy sway & animations stay lightweight and crisp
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
      }
    } catch (_err) {
      // Non-fatal decorative asset fallback
    }
  }

  // ------------------------------------------------------------------ Helpers
  function showAuthRequiredBanner() {
    authBannerEl.hidden = false;
    connBadgeEl.classList.remove("is-ready");
    connBadgeEl.classList.add("is-offline");
    connTextEl.textContent = "Auth required";
  }

  function hideAuthBanner() {
    authBannerEl.hidden = true;
    connBadgeEl.classList.remove("is-offline");
    connBadgeEl.classList.add("is-ready");
    connTextEl.textContent = "Connected: 127.0.0.1";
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
    loadBtn.disabled = modelLoading || jobActive;
    unloadBtn.disabled = modelState !== "ready" || jobActive;
    generateBtn.disabled = modelState !== "ready" || !hasValidPdfSource() || jobActive;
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

    if (data.voice && (voiceSelectEl.value !== data.voice) && !jobActive && modelState === "ready") {
      voiceSelectEl.value = data.voice;
    }

    if (modelState === "ready") {
      const voiceLabel = data.voice ? data.voice : "juno";
      weightsNoteEl.textContent = `Weights loaded in RAM (39 MB · voice: ${voiceLabel})`;
    } else if (data.weights_cached) {
      weightsNoteEl.textContent = "Weights cached locally (39 MB · underdog_woof)";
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
        body: JSON.stringify({ voice: voiceSelectEl.value }),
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
      inspectMetaEl.textContent = `${data.author || "Unknown Author"} · ${data.pages || 0} page(s) · ${chapterCount} chapter(s)`;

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
        fd.append("voice", voiceSelectEl.value);
        fd.append("audio_format", selectedFormat);
        fd.append("merge_master", mergeMasterCheckbox.checked ? "true" : "false");
        res = await apiFetch("/api/jobs", { method: "POST", body: fd });
      } else {
        res = await apiFetch("/api/jobs", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            pdf_path: pdfPathInput.value.trim(),
            voice: voiceSelectEl.value,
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

  // ------------------------------------------------------------------ Shutdown
  shutdownBtn.addEventListener("click", async () => {
    if (!window.confirm("Stop the local Woofbook server? Any active conversion will be cancelled.")) {
      return;
    }
    shutdownBtn.disabled = true;
    stopStreamingAndPolling();
    try {
      await apiFetch("/api/shutdown", { method: "POST" });
    } catch (_err) {
      // Server may close socket immediately
    }
    appShellEl.hidden = true;
    shutdownScreenEl.hidden = false;
    connBadgeEl.classList.remove("is-ready");
    connBadgeEl.classList.add("is-offline");
    connTextEl.textContent = "Server stopped";
  });

  // Initialize
  initFallingLeaves();
  loadSceneIllustration();
  refreshModelStatus();
})();
