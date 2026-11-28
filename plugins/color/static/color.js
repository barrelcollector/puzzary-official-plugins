(() => {
  const root = document.querySelector(".color-play");
  if (!root) return;
  const canvas = root.querySelector("canvas");
  const context = canvas.getContext("2d");
  const stage = root.querySelector(".color-stage");
  const status = root.querySelector(".color-status");
  const regions = JSON.parse(root.dataset.regions || "[]");
  const palette = JSON.parse(root.dataset.palette || "[]");
  const width = Number(root.dataset.width);
  const height = Number(root.dataset.height);
  const mode = root.dataset.mode;
  const progressUrl = root.dataset.progressUrl;
  const regionById = new Map(regions.map((region) => [region.id, region]));
  const regionAt = new Int32Array(width * height);
  regions.forEach((region, index) => region.runs.forEach(([y, start, end]) => {
    for (let x = start; x <= end; x += 1) regionAt[y * width + x] = index + 1;
  }));
  let answers = {};
  try { answers = JSON.parse(root.dataset.answers || "{}"); } catch (_error) { answers = {}; }
  let selectedColor = palette[0]?.color || "#4F8EF7";
  let undo = [];
  let redo = [];
  let saveTimer = null;
  let saving = false;
  let dirty = false;
  let completed = false;

  function fillRegion(region, color) {
    context.fillStyle = color;
    region.runs.forEach(([y, start, end]) => context.fillRect(start, y, end - start + 1, 1));
  }

  function render() {
    context.clearRect(0, 0, width, height);
    regions.forEach((region) => {
      if (answers[region.id]) fillRegion(region, answers[region.id]);
    });
    root.querySelector("[data-undo]").disabled = undo.length === 0;
    root.querySelector("[data-redo]").disabled = redo.length === 0;
    const filled = regions.filter((region) => answers[region.id]).length;
    status.textContent = mode === "numbers"
      ? `${filled} of ${regions.length} regions colored.`
      : answers.__complete === "1" ? "Coloring marked complete." : `${filled} of ${regions.length} regions colored.`;
  }

  function completionState(showFeedback = false) {
    if (mode === "free") return answers.__complete === "1";
    const wrong = regions.filter((region) => answers[region.id] && answers[region.id] !== region.target);
    const done = regions.length > 0 && regions.every((region) => answers[region.id] === region.target);
    if (showFeedback && wrong.length && root.dataset.incorrectFeedback === "true") {
      status.textContent = `${wrong.length} region${wrong.length === 1 ? " has" : "s have"} a different color than the legend.`;
    } else if (showFeedback && !done) {
      status.textContent = "Keep coloring; some numbered regions are unfinished.";
    }
    if (done && !completed) window.PuzzaryCelebrate?.complete();
    completed = done;
    return done;
  }

  async function save() {
    dirty = true;
    if (saving) return;
    saving = true;
    while (dirty) {
      dirty = false;
      try {
        const response = await fetch(progressUrl, {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({answers}),
        });
        if (!response.ok) throw new Error("save failed");
      } catch (_error) {
        status.textContent = "Progress could not be saved. Your next color change will retry.";
        break;
      }
    }
    saving = false;
  }

  function queueSave() {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(save, 150);
  }

  function changeRegion(regionId, color, record = true) {
    const region = regionById.get(regionId);
    if (!region) return;
    const before = answers[regionId] || "";
    if (before === color) return;
    if (record) {
      undo.push({regionId, before, after: color});
      redo = [];
    }
    if (color) answers[regionId] = color; else delete answers[regionId];
    delete answers.__complete;
    render();
    completionState(false);
    queueSave();
  }

  function selectColor(color) {
    selectedColor = color.toUpperCase();
    root.querySelectorAll("[data-color]").forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.color.toUpperCase() === selectedColor)));
  }

  root.querySelectorAll("[data-color]").forEach((button) => button.addEventListener("click", () => selectColor(button.dataset.color)));
  root.querySelector("[data-custom-color]")?.addEventListener("input", (event) => selectColor(event.target.value));
  canvas.addEventListener("click", (event) => {
    const box = canvas.getBoundingClientRect();
    const x = Math.max(0, Math.min(width - 1, Math.floor((event.clientX - box.left) * width / box.width)));
    const y = Math.max(0, Math.min(height - 1, Math.floor((event.clientY - box.top) * height / box.height)));
    const index = regionAt[y * width + x] - 1;
    if (index >= 0) changeRegion(regions[index].id, selectedColor);
  });
  root.querySelectorAll("[data-region-button]").forEach((button) => button.addEventListener("click", () => changeRegion(button.dataset.regionButton, selectedColor)));
  root.querySelector("[data-undo]").addEventListener("click", () => {
    const item = undo.pop(); if (!item) return; redo.push(item); changeRegion(item.regionId, item.before, false);
  });
  root.querySelector("[data-redo]").addEventListener("click", () => {
    const item = redo.pop(); if (!item) return; undo.push(item); changeRegion(item.regionId, item.after, false);
  });
  root.querySelector("[data-reset]").addEventListener("click", () => {
    if (!window.confirm("Clear every color from this activity?")) return;
    const cleared = Object.fromEntries(Object.keys(answers).map((key) => [key, ""]));
    answers = {};
    undo = []; redo = []; render();
    fetch(progressUrl, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({answers: cleared})})
      .catch(() => { status.textContent = "Reset could not be saved. Try again while online."; });
  });
  root.querySelector("[data-complete]")?.addEventListener("click", () => {
    answers.__complete = "1"; render(); queueSave(); if (!completed) window.PuzzaryCelebrate?.complete(); completed = true;
  });
  root.querySelector("[data-check]")?.addEventListener("click", () => {
    if (completionState(true)) status.textContent = "Color by Numbers complete.";
  });
  root.querySelector("[data-zoom]").addEventListener("input", (event) => { stage.style.width = `${event.target.value}%`; });

  completed = completionState(false);
  render();
})();
