(() => {
  "use strict";

  const APP_VERSION = "0.3.0";
  const RELEASE_BASE = "https://github.com/rlpratyoosh/woofbook/releases/latest/download";
  const RELEASE_LATEST_PAGE = "https://github.com/rlpratyoosh/woofbook/releases/latest";

  const PLATFORMS = {
    windows: {
      label: "Windows x64",
      ext: ".zip",
      url: `${RELEASE_BASE}/woofbook-windows-x86_64.zip`,
    },
    "macos-arm64": {
      label: "macOS (Apple Silicon)",
      ext: ".tar.gz",
      url: `${RELEASE_BASE}/woofbook-macos-arm64.tar.gz`,
    },
    "macos-x64": {
      label: "macOS (Intel)",
      ext: ".tar.gz",
      url: `${RELEASE_BASE}/woofbook-macos-x86_64.tar.gz`,
    },
    linux: {
      label: "Linux x64",
      ext: ".tar.gz",
      url: `${RELEASE_BASE}/woofbook-linux-x86_64.tar.gz`,
    },
  };

  const CLI_COMMANDS = {
    uv: "uv tool install git+https://github.com/rlpratyoosh/woofbook",
    pipx: "pipx install git+https://github.com/rlpratyoosh/woofbook.git",
  };

  const particleStageEl = document.getElementById("particle-stage");
  const heroSceneWrapEl = document.getElementById("hero-scene-wrap");
  const themeToggleBtn = document.getElementById("theme-toggle-btn");
  const themeIconMoonEl = document.getElementById("theme-icon-moon");
  const themeIconSunEl = document.getElementById("theme-icon-sun");
  const themeToggleLabelEl = document.getElementById("theme-toggle-label");
  const releaseBadgeEl = document.getElementById("release-badge");

  const primaryCardEl = document.getElementById("primary-download-card");
  const primaryTitleEl = document.getElementById("primary-download-title");
  const primarySubEl = document.getElementById("primary-download-sub");
  const detectedPillEl = document.getElementById("detected-pill");
  const mobileNoticeEl = document.getElementById("mobile-notice");
  const platformLinks = Array.from(document.querySelectorAll(".platform-link"));

  const pmUvBtn = document.getElementById("pm-uv");
  const pmPipxBtn = document.getElementById("pm-pipx");
  const heroCliCodeEl = document.getElementById("hero-cli-code");

  // ------------------------------------------------------------------ Version & Release Badge
  if (releaseBadgeEl) {
    releaseBadgeEl.textContent = `v${APP_VERSION} | Released`;
  }

  // ------------------------------------------------------------------ Page Visibility CPU Guard
  function syncAnimationVisibility() {
    document.body.setAttribute("data-paused", document.hidden ? "true" : "false");
  }
  document.addEventListener("visibilitychange", syncAnimationVisibility);
  syncAnimationVisibility();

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
    const sceneSvgEl = heroSceneWrapEl && heroSceneWrapEl.querySelector("svg");
    if (sceneSvgEl) {
      sceneSvgEl.setAttribute(
        "aria-label",
        isDark
          ? "Dog wearing headphones beside an open book under a sky-blue moonlit tree"
          : "Golden dog wearing headphones beside an open book under an autumn oak tree"
      );
    }
  }

  function rebuildParticles(theme = getCurrentTheme()) {
    if (!particleStageEl) return;
    particleStageEl.innerHTML = "";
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
    particleStageEl.appendChild(frag);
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
        // Ignore storage restrictions
      }
    }
    syncThemeControls(normalized);
    rebuildParticles(normalized);
  }

  if (themeToggleBtn) {
    themeToggleBtn.addEventListener("click", () => {
      applyTheme(getCurrentTheme() === "dark" ? "light" : "dark", true);
    });
  }

  // Ensure inlined scene.svg respects Light/Dark mode aria-label, falling back to fetch only if empty
  async function loadSceneIllustration() {
    if (!heroSceneWrapEl) return;
    if (heroSceneWrapEl.querySelector("svg")) {
      syncThemeControls(getCurrentTheme());
      return;
    }
    try {
      const res = await fetch("./scene.svg");
      if (!res.ok) return;
      const svgText = await res.text();
      heroSceneWrapEl.innerHTML = svgText;
      const svgEl = heroSceneWrapEl.querySelector("svg");
      if (svgEl) {
        svgEl.classList.add("scene-svg");
        syncThemeControls(getCurrentTheme());
      }
    } catch (_err) {
      // Non-fatal decorative fallback
    }
  }

  // ------------------------------------------------------------------ Client-Side OS Detection
  function renderDetectedPlatform(platformKey) {
    const isMobile = platformKey === "mobile";
    const info = PLATFORMS[platformKey];

    if (mobileNoticeEl) {
      mobileNoticeEl.hidden = !isMobile;
    }

    if (primaryCardEl && primaryTitleEl && primarySubEl && detectedPillEl) {
      if (isMobile) {
        primaryCardEl.href = RELEASE_LATEST_PAGE;
        primaryTitleEl.textContent = "Desktop App | Linux, macOS & Windows Only";
        primarySubEl.textContent = `Open on a Linux, macOS, or Windows computer to run v${APP_VERSION}`;
        detectedPillEl.textContent = "Desktop Required";
      } else if (info) {
        primaryCardEl.href = info.url;
        primaryTitleEl.textContent = `Download for ${info.label}`;
        primarySubEl.textContent = `v${APP_VERSION} | ${info.ext} | Includes standalone app & server`;
        detectedPillEl.textContent = "Detected for your system";
      } else {
        primaryCardEl.href = RELEASE_LATEST_PAGE;
        primaryTitleEl.textContent = "Browse GitHub Releases";
        primarySubEl.textContent = `v${APP_VERSION} | Standalone Windows, macOS & Linux builds`;
        detectedPillEl.textContent = "All Desktop Builds";
      }
    }

    platformLinks.forEach((link) => {
      link.classList.toggle("is-active", Boolean(platformKey && !isMobile && link.dataset.platform === platformKey));
    });
  }

  function detectPlatformSync() {
    const uaData = navigator.userAgentData;
    const ua = navigator.userAgent || "";
    const plat = (uaData && uaData.platform) || navigator.platform || "";

    if ((uaData && uaData.mobile) || /android|iphone|ipad|ipod|mobile/i.test(ua)) {
      return "mobile";
    }
    if (/win/i.test(plat) || /windows/i.test(ua)) {
      return "windows";
    }
    if (/mac/i.test(plat) || /macintosh|mac os x/i.test(ua)) {
      // Default macOS visitors to Apple Silicon unless x86 is confirmed via UA-CH
      return "macos-arm64";
    }
    if (/linux/i.test(plat) || /linux/i.test(ua)) {
      return "linux";
    }
    return null;
  }

  function initPlatformDetection() {
    const initial = detectPlatformSync();
    renderDetectedPlatform(initial);

    if (
      initial === "macos-arm64" &&
      navigator.userAgentData &&
      typeof navigator.userAgentData.getHighEntropyValues === "function"
    ) {
      navigator.userAgentData
        .getHighEntropyValues(["architecture"])
        .then((hints) => {
          if (hints && hints.architecture === "x86") {
            renderDetectedPlatform("macos-x64");
          }
        })
        .catch(() => {
          // Keep Apple Silicon default if UA-CH query is declined
        });
    }
  }

  // ------------------------------------------------------------------ Terminal Toggle & Copy Buttons
  function setPackageManager(pm) {
    const isUv = pm !== "pipx";
    if (pmUvBtn) pmUvBtn.setAttribute("aria-selected", isUv ? "true" : "false");
    if (pmPipxBtn) pmPipxBtn.setAttribute("aria-selected", isUv ? "false" : "true");
    if (heroCliCodeEl) {
      heroCliCodeEl.textContent = isUv ? CLI_COMMANDS.uv : CLI_COMMANDS.pipx;
    }
  }

  if (pmUvBtn) pmUvBtn.addEventListener("click", () => setPackageManager("uv"));
  if (pmPipxBtn) pmPipxBtn.addEventListener("click", () => setPackageManager("pipx"));

  async function copyTextToClipboard(text) {
    if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
      await navigator.clipboard.writeText(text);
      return;
    }
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    document.body.removeChild(ta);
  }

  document.querySelectorAll(".copy-btn[data-copy-target]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const targetId = btn.getAttribute("data-copy-target");
      const codeEl = targetId ? document.getElementById(targetId) : null;
      if (!codeEl) return;
      try {
        await copyTextToClipboard(codeEl.textContent || "");
        btn.textContent = "Copied";
        btn.classList.add("is-copied");
        window.setTimeout(() => {
          btn.textContent = "Copy";
          btn.classList.remove("is-copied");
        }, 1600);
      } catch (_err) {
        btn.textContent = "Copy failed";
        window.setTimeout(() => {
          btn.textContent = "Copy";
        }, 1600);
      }
    });
  });

  // Initialize
  applyTheme(getCurrentTheme(), false);
  loadSceneIllustration();
  initPlatformDetection();
})();
