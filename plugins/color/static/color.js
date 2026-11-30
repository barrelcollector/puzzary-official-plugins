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
  const group = window.PuzzaryGroup || null;
  let groupSnapshot = null;
  let feedback = "";

  function fillRegion(region, color) {
    context.fillStyle = color;
    region.runs.forEach(([y, start, end]) => context.fillRect(start, y, end - start + 1, 1));
  }

  function render() {
    context.clearRect(0, 0, width, height);
    regions.forEach((region) => {
      if (answers[region.id]) fillRegion(region, answers[region.id]);
    });
    root.querySelector("[data-undo]").disabled = undo.length === 0 || !historyCurrent(undo.at(-1), "undo");
    root.querySelector("[data-redo]").disabled = redo.length === 0 || !historyCurrent(redo.at(-1), "redo");
    const filled = regions.filter((region) => answers[region.id]).length;
    const summary = mode === "numbers"
      ? `${filled} of ${regions.length} regions colored.`
      : answers.__complete === "1" ? "Coloring marked complete." : `${filled} of ${regions.length} regions colored.`;
    status.textContent = feedback || summary;
  }

  function answerValue(regionId) { return answers[regionId] || ""; }

  function historyCurrent(item, direction) {
    if (!item) return false;
    const expected = direction === "undo" ? item.after : item.before;
    if (answerValue(item.regionId) !== expected) return false;
    if (!group) return true;
    const owner = groupSnapshot?.state?._attribution?.owners?.[item.regionId];
    const revision = direction === "undo" ? item.afterRevision : item.beforeRevision;
    return Boolean(owner && revision && owner.user_id === groupSnapshot.user_id && owner.revision === revision);
  }

  function adoptHistoryRevision() {
    if (!group || !groupSnapshot) return;
    const adopt = (item, direction) => {
      if (!item) return;
      const owner = groupSnapshot.state?._attribution?.owners?.[item.regionId];
      const expected = direction === "after" ? item.after : item.before;
      if (owner && owner.user_id === groupSnapshot.user_id && answerValue(item.regionId) === expected) {
        if (direction === "after") item.afterRevision = owner.revision;
        else item.beforeRevision = owner.revision;
      }
    };
    adopt(undo.at(-1), "after");
    adopt(redo.at(-1), "before");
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
    if (group) return;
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
    if (group) { group.save(); return; }
    clearTimeout(saveTimer);
    saveTimer = setTimeout(save, 150);
  }

  function changeRegion(regionId, color, record = true) {
    const region = regionById.get(regionId);
    if (!region) return;
    const before = answers[regionId] || "";
    if (before === color) return;
    if (record) {
      const item = {regionId, before, after: color, beforeRevision: null, afterRevision: null};
      undo.push(item);
      redo = [];
    }
    if (color) answers[regionId] = color; else delete answers[regionId];
    delete answers.__complete;
    feedback = "";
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
    const item = undo.at(-1); if (!item) return;
    if (!historyCurrent(item, "undo")) {
      undo.pop(); feedback = "Undo skipped because another participant changed that region."; render(); return;
    }
    undo.pop(); redo.push(item);
    changeRegion(item.regionId, item.before, false);
  });
  root.querySelector("[data-redo]").addEventListener("click", () => {
    const item = redo.at(-1); if (!item) return;
    if (!historyCurrent(item, "redo")) {
      redo.pop(); feedback = "Redo skipped because the shared region changed."; render(); return;
    }
    redo.pop(); undo.push(item);
    changeRegion(item.regionId, item.after, false);
  });
  root.querySelector("[data-reset]").addEventListener("click", async () => {
    if (!window.confirm("Clear every color from this activity?")) return;
    if (group) {
      const changed = await group.action("reset");
      if (changed) { undo = []; redo = []; feedback = "Shared artwork reset."; render(); }
      return;
    }
    const cleared = Object.fromEntries(Object.keys(answers).map((key) => [key, ""]));
    answers = {};
    undo = []; redo = []; render();
    fetch(progressUrl, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({answers: cleared})})
      .catch(() => { status.textContent = "Reset could not be saved. Try again while online."; });
  });
  root.querySelector("[data-complete]")?.addEventListener("click", () => {
    answers.__complete = "1"; feedback = ""; render(); queueSave(); if (!completed) window.PuzzaryCelebrate?.complete(); completed = true;
  });
  root.querySelector("[data-check]")?.addEventListener("click", async () => {
    if (group) await group.action("check");
    if (completionState(true)) status.textContent = "Color by Numbers complete.";
  });
  root.querySelector("[data-zoom]").addEventListener("input", (event) => { stage.style.width = `${event.target.value}%`; });

  completed = completionState(false);
  render();
  if (group) {
    group.register({
      read() { return {...answers}; },
      pointerSurface() { return {element: canvas, clip: canvas.closest(".color-stage-wrap")}; },
      scope(values) {
        const allowed = new Set(regions.map((region) => region.id));
        if (mode === "free") allowed.add("__complete");
        return Object.fromEntries(Object.entries(values || {}).filter(([key]) => allowed.has(key)));
      },
      apply(data, snapshot) {
        const previous = answers;
        answers = {...(data.answers || {})};
        groupSnapshot = snapshot;
        if (Object.keys(previous).length && !Object.keys(answers).length) {
          undo = []; redo = [];
        }
        adoptHistoryRevision();
        const reset = root.querySelector("[data-reset]");
        reset.disabled = !snapshot.can_moderate;
        reset.title = snapshot.can_moderate ? "Reset the shared artwork" : "Only the group host or a moderator can reset the shared artwork";
        feedback = "";
        completed = completionState(false);
        render();
      }
    });
  }
})();
