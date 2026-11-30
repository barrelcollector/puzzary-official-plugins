(() => {
  const root = document.querySelector(".jigsaw-play");
  if (!root) return;
  const board = root.querySelector(".jigsaw-board");
  const tray = root.querySelector(".jigsaw-tray");
  const image = root.querySelector("[data-jigsaw-image]");
  const status = root.querySelector(".jigsaw-status");
  const rows = Number(root.dataset.rows);
  const columns = Number(root.dataset.columns);
  const progressUrl = root.dataset.progressUrl;
  const pieces = new Map([...root.querySelectorAll("[data-piece]")].map(piece => [piece.dataset.piece,piece]));
  const slots = new Map([...root.querySelectorAll("[data-slot]")].map(slot => [slot.dataset.slot,slot]));
  const expected = new Map([...pieces.values()].map(piece => [piece.dataset.piece,`s${Number(piece.dataset.row)+1}-${Number(piece.dataset.column)+1}`]));
  let answers = {};
  try { answers = JSON.parse(root.dataset.answers || "{}"); } catch (_) { answers = {}; }
  let selected = "";
  let saveTimer = null;
  let saving = false;
  let dirty = false;
  let completed = false;
  let feedback = "";
  const group = window.PuzzaryGroup || null;
  let groupSnapshot = null;

  function piecePosition(piece) {
    const column = Number(piece.dataset.column), row = Number(piece.dataset.row);
    piece.style.setProperty("--piece-image", `url("${image.currentSrc || image.src}")`);
    piece.style.setProperty("--rows", rows);
    piece.style.setProperty("--columns", columns);
    piece.style.setProperty("--piece-ratio", `${image.naturalWidth / columns}/${image.naturalHeight / rows}`);
    piece.style.setProperty("--piece-x", columns === 1 ? "0%" : `${column * 100 / (columns - 1)}%`);
    piece.style.setProperty("--piece-y", rows === 1 ? "0%" : `${row * 100 / (rows - 1)}%`);
  }

  function render() {
    for (const [pieceId,piece] of pieces) {
      piecePosition(piece);
      const slot = slots.get(answers[pieceId]);
      const parent = slot || tray;
      if (piece.parentElement !== parent) parent.append(piece);
      piece.draggable = !slot;
      piece.setAttribute("aria-pressed", String(selected === pieceId));
      piece.setAttribute("aria-label", slot ? `Placed piece ${pieceId.slice(1)}` : `Loose piece ${pieceId.slice(1)}`);
    }
    const placed = [...expected].filter(([pieceId,slotId]) => answers[pieceId] === slotId).length;
    const done = expected.size > 0 && placed === expected.size;
    status.textContent = done ? `Jigsaw complete. All ${placed} pieces placed.` : (feedback || `${placed} of ${expected.size} pieces placed.`);
    if (done && !completed) window.PuzzaryCelebrate?.complete();
    completed = done;
  }

  async function save() {
    if (group) return;
    dirty = true;
    if (saving) return;
    saving = true;
    while (dirty) {
      dirty = false;
      try {
        const response = await fetch(progressUrl,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({answers})});
        if (!response.ok) throw new Error("save failed");
      } catch (_) {
        status.textContent = "Progress could not be saved. Your next move will retry.";
        break;
      }
    }
    saving = false;
  }

  function queueSave() {
    if (group) { group.save(); return; }
    clearTimeout(saveTimer); saveTimer = setTimeout(save,120);
  }

  function select(pieceId) {
    selected = selected === pieceId ? "" : pieceId;
    feedback = selected ? "Choose this piece's position." : "";
    render();
  }

  function place(pieceId,slotId) {
    if (!pieceId || !expected.has(pieceId)) return;
    if (expected.get(pieceId) !== slotId) {
      feedback = "That piece belongs in a different position.";
      root.querySelector(`[data-slot="${CSS.escape(slotId)}"]`)?.classList.add("is-target");
      setTimeout(() => root.querySelector(`[data-slot="${CSS.escape(slotId)}"]`)?.classList.remove("is-target"),350);
      render(); return;
    }
    answers[pieceId] = slotId; selected = ""; feedback = "Piece placed.";
    render(); queueSave();
  }

  for (const piece of pieces.values()) {
    piece.addEventListener("click",event => {
      event.stopPropagation();
      const placed = answers[piece.dataset.piece];
      if (placed) { answers[piece.dataset.piece] = ""; selected = piece.dataset.piece; feedback = "Piece returned to the tray."; render(); queueSave(); }
      else select(piece.dataset.piece);
    });
    piece.addEventListener("dragstart",event => { selected = piece.dataset.piece; event.dataTransfer?.setData("text/plain",selected); });
  }
  for (const [slotId,slot] of slots) {
    slot.addEventListener("click",() => place(selected,slotId));
    slot.addEventListener("dragover",event => { event.preventDefault(); slot.classList.add("is-target"); });
    slot.addEventListener("dragleave",() => slot.classList.remove("is-target"));
    slot.addEventListener("drop",event => { event.preventDefault(); slot.classList.remove("is-target"); place(event.dataTransfer?.getData("text/plain") || selected,slotId); });
  }
  root.querySelector("[data-jigsaw-shuffle]").addEventListener("click",() => {
    const loose = [...pieces.values()].filter(piece => !answers[piece.dataset.piece]);
    for (let index=loose.length-1;index>0;index-=1) { const swap=Math.floor(Math.random()*(index+1)); [loose[index],loose[swap]]=[loose[swap],loose[index]]; }
    loose.forEach(piece => tray.append(piece)); selected=""; feedback="Loose pieces shuffled."; render();
  });
  root.querySelector("[data-jigsaw-reset]").addEventListener("click",async () => {
    if (!window.confirm("Return every piece to the tray?")) return;
    if (group) {
      const changed = await group.action("reset");
      if (changed) { selected=""; feedback="Shared jigsaw reset."; render(); }
      return;
    }
    const cleared=Object.fromEntries(Object.keys(answers).map(key=>[key,""]));
    answers={};selected="";feedback="Jigsaw reset.";render();
    fetch(progressUrl,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({answers:cleared})})
      .catch(()=>{status.textContent="Reset could not be saved. Try again while online.";});
  });

  image.addEventListener("load",render,{once:true});
  render();
  if (group) group.register({
    read() { return {...answers}; },
    pointerSurface() { return board; },
    scope(values) { return Object.fromEntries(Object.entries(values || {}).filter(([key,value]) => expected.get(key) === value)); },
    apply(data,snapshot) {
      answers={...(data.answers || {})};groupSnapshot=snapshot;selected="";feedback="";
      const reset=root.querySelector("[data-jigsaw-reset]");reset.disabled=!snapshot.can_moderate;
      reset.title=snapshot.can_moderate?"Reset the shared jigsaw":"Only the group host or a moderator can reset the shared jigsaw";
      render();
    },
  });
})();
