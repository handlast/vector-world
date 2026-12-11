(() => {
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const toast = $("#toast");
  const announcer = $("#announcer");
  let toastTimer = 0;

  const refreshIcons = () => globalThis.lucide?.createIcons({ attrs: { "aria-hidden": "true" } });
  const announce = (message) => {
    announcer.textContent = "";
    requestAnimationFrame(() => { announcer.textContent = message; });
  };
  const showToast = (message) => {
    clearTimeout(toastTimer);
    toast.textContent = message;
    toast.classList.add("show");
    toastTimer = setTimeout(() => toast.classList.remove("show"), 2400);
    announce(message);
  };

  const variantLabels = {
    command: {
      name: "combo_launch",
      path: "player_attack / branch_04",
      state: "IDLE · 60 FPS",
      scene: "Combo 4 / Building slam",
      kicker: "Shinjuku · Block 04",
      camera: "FIXED SIDE · 35 MM",
      node: "Fourth punch",
    },
    studio: {
      name: "gojo_voxel",
      path: "web / voxel_models / gojo-seven-flat.js",
      state: "ASSET READY · 60 FPS",
      scene: "Gojo Shinjuku / Runtime rig",
      kicker: "Character studio · Slot 01",
      camera: "THREE-QUARTER · 50 MM",
      node: "Gojo model",
    },
  };

  const setVariant = (variant) => {
    if (!variantLabels[variant]) return;
    document.body.dataset.variant = variant;
    const labels = variantLabels[variant];
    $$("[data-variant-button]").forEach((button) => {
      const active = button.dataset.variantButton === variant;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    });
    $("#inspector-name").textContent = labels.name;
    $("#inspector-path").textContent = labels.path;
    $("[data-canvas-state]").textContent = labels.state;
    $("[data-scene-name]").textContent = labels.scene;
    $("[data-scene-kicker]").textContent = labels.kicker;
    $("[data-camera-label]").textContent = labels.camera;
    $$(".tree-node").forEach((node) => node.classList.toggle("active", node.dataset.node === labels.node));
    const sideTabName = variant === "studio" ? "Assets" : "Composition";
    $$(".sidebar-tab").forEach((tab) => {
      const active = tab.dataset.sideTab === sideTabName;
      tab.classList.toggle("active", active);
      tab.setAttribute("aria-selected", String(active));
    });
    $("[data-side-title]").textContent = sideTabName === "Assets" ? "Asset hierarchy" : "Technique tree";
    showToast(variant === "command" ? "A · Command layout active" : "B · Studio layout active");
  };

  $$("[data-variant-button]").forEach((button) => button.addEventListener("click", () => setVariant(button.dataset.variantButton)));
  addEventListener("keydown", (event) => {
    if (!event.altKey) return;
    if (event.key === "1") setVariant("command");
    if (event.key === "2") setVariant("studio");
  });

  $$("[data-nav]").forEach((button) => button.addEventListener("click", () => {
    if (button.dataset.nav === "Lab") return;
    showToast(`${button.dataset.nav} view is represented in this prototype`);
  }));
  $$("[data-toast]").forEach((button) => button.addEventListener("click", () => showToast(button.dataset.toast)));
  $$("[data-export]").forEach((button) => button.addEventListener("click", () => {
    showToast("Build manifest prepared · vectorworld-r218.json");
    $$("[data-canvas-state]").forEach((el) => { el.textContent = "EXPORT READY · 60 FPS"; });
  }));
  $$("[data-validate-node]").forEach((button) => button.addEventListener("click", () => {
    button.innerHTML = '<i data-lucide="loader-circle" class="icon"></i>Validating…';
    refreshIcons();
    setTimeout(() => {
      button.innerHTML = '<i data-lucide="check" class="icon"></i>Node valid';
      refreshIcons();
      showToast("Validation passed · 14 / 14 checks");
    }, 900);
  }));

  $$(".switch").forEach((button) => button.addEventListener("click", () => {
    const next = button.getAttribute("aria-checked") !== "true";
    button.setAttribute("aria-checked", String(next));
    announce(`${button.getAttribute("aria-label")} ${next ? "enabled" : "disabled"}`);
  }));

  const bindSlider = (inputId, valueId, suffix = "") => {
    const input = $(`#${inputId}`);
    const value = $(`#${valueId}`);
    if (!input || !value) return;
    input.addEventListener("input", () => { value.textContent = `${input.value}${suffix}`; });
  };
  bindSlider("impulse-slider", "impulse-value");
  bindSlider("lift-slider", "lift-value");
  bindSlider("outline-slider", "outline-value");

  $$(".tree-node").forEach((node) => node.addEventListener("click", () => {
    $$(".tree-node").forEach((item) => item.classList.toggle("active", item === node));
    $("#inspector-name").textContent = node.dataset.node;
    $("#inspector-path").textContent = node.dataset.node.includes("model")
      ? "characters / asset_slot"
      : "player_attack / selected_node";
    showToast(`Selected ${node.dataset.node}`);
  }));

  $$(".sidebar-tab").forEach((tab) => tab.addEventListener("click", () => {
    $$(".sidebar-tab").forEach((item) => {
      const active = item === tab;
      item.classList.toggle("active", active);
      item.setAttribute("aria-selected", String(active));
    });
    $("[data-side-title]").textContent = tab.dataset.sideTab === "Composition" ? "Technique tree" : "Asset hierarchy";
    showToast(`${tab.dataset.sideTab} panel active`);
  }));
  $$(".canvas-tab").forEach((tab) => tab.addEventListener("click", () => {
    $$(".canvas-tab").forEach((item) => {
      const active = item === tab;
      item.classList.toggle("active", active);
      item.setAttribute("aria-selected", String(active));
    });
    showToast(`${tab.dataset.canvasTab} canvas active`);
  }));
  $$(".inspector-tab").forEach((tab) => tab.addEventListener("click", () => {
    $$(".inspector-tab").forEach((item) => {
      const active = item === tab;
      item.classList.toggle("active", active);
      item.setAttribute("aria-selected", String(active));
    });
    showToast(`Inspector · ${tab.dataset.inspectorTab}`);
  }));

  const playButton = $("#play-button");
  const timelineFill = $("#timeline-fill");
  const timeReadout = $("#time-readout");
  let playing = false;
  let playStarted = 0;
  let playFrame = 0;
  const setProgress = (progress) => {
    const clamped = Math.max(0, Math.min(1, progress));
    timelineFill.style.width = `${clamped * 100}%`;
    const seconds = (clamped * 1.2).toFixed(2);
    timeReadout.textContent = `00:${seconds.padStart(5, "0")}`;
  };
  const tick = (timestamp) => {
    if (!playing) return;
    const progress = ((timestamp - playStarted) % 2200) / 2200;
    setProgress(progress);
    playFrame = requestAnimationFrame(tick);
  };
  const togglePlay = () => {
    playing = !playing;
    playButton.setAttribute("aria-pressed", String(playing));
    playButton.innerHTML = playing
      ? '<i data-lucide="pause" class="icon"></i>'
      : '<i data-lucide="play" class="icon"></i>';
    refreshIcons();
    $("[data-canvas-state]").textContent = playing
      ? "PLAYING · 60 FPS"
      : (document.body.dataset.variant === "studio" ? "ASSET READY · 60 FPS" : "IDLE · 60 FPS");
    if (playing) {
      playStarted = performance.now();
      playFrame = requestAnimationFrame(tick);
    } else {
      cancelAnimationFrame(playFrame);
    }
    announce(playing ? "Timeline playing" : "Timeline paused");
  };
  playButton.addEventListener("click", togglePlay);
  addEventListener("keydown", (event) => {
    if (event.code === "Space" && !["INPUT", "TEXTAREA"].includes(document.activeElement?.tagName)) {
      event.preventDefault();
      togglePlay();
    }
  });
  $("#timeline-track").addEventListener("click", (event) => {
    const rect = event.currentTarget.getBoundingClientRect();
    setProgress((event.clientX - rect.left) / rect.width);
  });

  $$(".tool-square").forEach((button) => button.addEventListener("click", () => {
    $$(".tool-square").forEach((item) => item.classList.toggle("active", item === button));
    showToast(`${button.dataset.studioTool} tool active`);
  }));

  const cards = $$(".asset-card");
  const selectCard = (card) => {
    cards.forEach((item) => item.classList.toggle("active", item === card));
    $("#inspector-name").textContent = card.dataset.assetName;
    $("#inspector-path").textContent = card.dataset.assetPath;
    showToast(`${card.dataset.assetName} selected`);
  };
  cards.forEach((card) => {
    card.addEventListener("click", (event) => {
      if (event.target.closest("[data-favorite]")) return;
      selectCard(card);
    });
    card.addEventListener("keydown", (event) => {
      if (event.key === "Enter") selectCard(card);
    });
  });
  $$("[data-favorite]").forEach((button) => button.addEventListener("click", (event) => {
    event.stopPropagation();
    button.style.color = button.style.color === "rgb(237, 43, 60)" ? "" : "var(--red)";
    showToast("Favorite updated");
  }));

  let activeFilter = "All";
  const search = $("#library-search");
  const applyFilter = () => {
    const query = search.value.trim().toLowerCase();
    let visible = 0;
    cards.forEach((card) => {
      const matchesType = activeFilter === "All" || card.dataset.assetType === activeFilter;
      const matchesQuery = !query || `${card.dataset.assetName} ${card.dataset.assetPath}`.toLowerCase().includes(query);
      card.hidden = !(matchesType && matchesQuery);
      if (!card.hidden) visible += 1;
    });
    $("#empty-state").hidden = visible > 0;
    $("#empty-state").style.display = visible ? "none" : "grid";
  };
  search.addEventListener("input", applyFilter);
  addEventListener("keydown", (event) => {
    if (event.key === "/" && !["INPUT", "TEXTAREA"].includes(document.activeElement?.tagName)) {
      event.preventDefault();
      search.focus();
    }
  });
  $$("[data-filter]").forEach((button) => button.addEventListener("click", () => {
    activeFilter = button.dataset.filter;
    $$("[data-filter]").forEach((item) => item.classList.toggle("active", item === button));
    applyFilter();
  }));

  refreshIcons();
  setProgress(.36);
})();
