(() => {
  "use strict";

  const RELEASE_URLS = {
    windows: {
      label: "Download for Windows (x86_64)",
      sub: "Standalone ZIP bundle · Zero Python required",
      url: "https://github.com/rlpratyoosh/woofbook/releases/latest/download/woofbook-windows-x86_64.zip",
    },
    "macos-arm64": {
      label: "Download for macOS (Apple Silicon)",
      sub: "Standalone tar.gz bundle · arm64",
      url: "https://github.com/rlpratyoosh/woofbook/releases/latest/download/woofbook-macos-arm64.tar.gz",
    },
    "macos-x64": {
      label: "Download for macOS (Intel)",
      sub: "Standalone tar.gz bundle · x86_64",
      url: "https://github.com/rlpratyoosh/woofbook/releases/latest/download/woofbook-macos-x86_64.tar.gz",
    },
    linux: {
      label: "Download for Linux (x86_64)",
      sub: "Standalone tar.gz bundle · Zero Python required",
      url: "https://github.com/rlpratyoosh/woofbook/releases/latest/download/woofbook-linux-x86_64.tar.gz",
    },
  };

  function syncAnimationVisibility() {
    document.body.setAttribute("data-paused", document.hidden ? "true" : "false");
  }
  document.addEventListener("visibilitychange", syncAnimationVisibility);
  syncAnimationVisibility();

  function initFallingLeaves() {
    const stage = document.getElementById("leaf-stage");
    if (!stage) return;
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      return;
    }
    const colors = ["#C85A17", "#D97706", "#E59224", "#B34714", "#DF7D1C"];
    const frag = document.createDocumentFragment();
    for (let i = 0; i < 14; i++) {
      const wrap = document.createElement("div");
      wrap.className = "falling-leaf";
      const leftPct = 4 + ((i * 7.1) % 92);
      const dur = 11 + (i % 6) * 2.1;
      const delay = -(i * 1.45);
      const sway = (i % 2 === 0 ? -1 : 1) * (35 + (i % 4) * 14);
      const size = 16 + (i % 4) * 4;
      wrap.style.left = `${leftPct.toFixed(1)}%`;
      wrap.style.width = `${size}px`;
      wrap.style.height = `${size}px`;
      wrap.style.setProperty("--dur", `${dur.toFixed(1)}s`);
      wrap.style.setProperty("--delay", `${delay.toFixed(2)}s`);
      wrap.style.setProperty("--sway", `${sway}px`);
      wrap.style.setProperty("--drift-end", `${sway * 1.9}px`);
      const color = colors[i % colors.length];
      wrap.innerHTML = `<svg viewBox="0 0 24 24" width="${size}" height="${size}" aria-hidden="true"><path d="M12 2C9.5 6.2 5 8.2 4 13.4c-.6 3.1 2.2 5.6 5.6 5.8-.3 1.1-.6 2.1-1.1 2.8h2.2c.4-.8.7-1.7.9-2.8 3.6-.1 6.8-2.4 6.4-5.9C17.4 8.2 14.2 6.2 12 2z" fill="${color}"/><path d="M12 6v13" stroke="#78350F" stroke-width="1.1" stroke-linecap="round" opacity="0.45"/></svg>`;
      frag.appendChild(wrap);
    }
    stage.appendChild(frag);
  }

  async function enhanceSceneIllustration() {
    const container = document.getElementById("hero-scene");
    if (!container) return;
    try {
      const res = await fetch("./scene.svg");
      if (!res.ok) return;
      const svgText = await res.text();
      container.innerHTML = svgText;
      const svgEl = container.querySelector("svg");
      if (svgEl) {
        svgEl.classList.add("scene-svg");
      }
    } catch (_err) {
      // Keep fallback <img> when opened directly over file://
    }
  }

  function detectOSKey() {
    const uaData = navigator.userAgentData;
    const platform = ((uaData && uaData.platform) || navigator.platform || "").toLowerCase();
    const ua = (navigator.userAgent || "").toLowerCase();

    if (platform.includes("win") || ua.includes("windows")) {
      return "windows";
    }
    if (platform.includes("mac") || ua.includes("macintosh") || ua.includes("mac os")) {
      if (ua.includes("arm") || ua.includes("aarch64")) {
        return "macos-arm64";
      }
      // Modern Safari/Chrome on Apple Silicon often reports MacIntel in UA; default macOS to Apple Silicon
      // while keeping Intel clearly available in the download grid below.
      return "macos-arm64";
    }
    if (platform.includes("linux") || ua.includes("linux")) {
      return "linux";
    }
    return "linux";
  }

  function applyDetectedOS() {
    const key = detectOSKey();
    const spec = RELEASE_URLS[key];
    const heroBtn = document.getElementById("hero-download-btn");
    const heroNote = document.getElementById("hero-download-note");
    if (heroBtn && spec) {
      heroBtn.href = spec.url;
      heroBtn.textContent = spec.label;
    }
    if (heroNote && spec) {
      heroNote.textContent = spec.sub;
    }

    document.querySelectorAll(".download-card").forEach((card) => {
      const match = card.dataset.os === key;
      card.classList.toggle("is-detected", match);
      const badge = card.querySelector(".detected-badge");
      if (badge) {
        badge.hidden = !match;
      }
    });
  }

  function initCopyButtons() {
    document.querySelectorAll("[data-copy-target]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const targetId = btn.getAttribute("data-copy-target");
        const codeEl = targetId ? document.getElementById(targetId) : null;
        if (!codeEl) return;
        const text = codeEl.textContent.trim();
        try {
          await navigator.clipboard.writeText(text);
          const prev = btn.textContent;
          btn.textContent = "Copied";
          setTimeout(() => {
            btn.textContent = prev;
          }, 1600);
        } catch (_err) {
          // Fallback selection if clipboard permission is unavailable
          const range = document.createRange();
          range.selectNodeContents(codeEl);
          const sel = window.getSelection();
          sel.removeAllRanges();
          sel.addRange(range);
        }
      });
    });
  }

  initFallingLeaves();
  enhanceSceneIllustration();
  applyDetectedOS();
  initCopyButtons();
})();
