(() => {
  const root = document.querySelector(".jigsaw-play");
  if (!root) return;
  const board = root.querySelector(".jigsaw-board");
  const boardFrame = root.querySelector(".jigsaw-board-frame");
  const workspace = root.querySelector(".jigsaw-workspace");
  const tray = root.querySelector(".jigsaw-tray");
  const image = root.querySelector("[data-jigsaw-image]");
  const assembled = root.querySelector("[data-jigsaw-assembled]");
  const status = root.querySelector(".jigsaw-status");
  const rows = Number(root.dataset.rows);
  const columns = Number(root.dataset.columns);
  const traditional = root.dataset.edgeStyle === "traditional";
  const progressUrl = root.dataset.progressUrl;
  const pieces = new Map([...root.querySelectorAll("[data-piece]")].map(piece => [piece.dataset.piece,piece]));
  const piecePositions = new Map([...pieces.values()].map(piece => [`${piece.dataset.row}:${piece.dataset.column}`,piece]));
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
  const dragPreviews = new Map();
  const transparentDragImage=document.createElement("canvas");
  transparentDragImage.width=transparentDragImage.height=1;
  transparentDragImage.style.cssText="position:fixed;left:0;top:0;z-index:-1;pointer-events:none";
  document.body.append(transparentDragImage);
  let activeDragPreview=null;
  let touchDrag = null;
  let ignoreTouchClick = false;

  const referenceToggle=root.querySelector("[data-jigsaw-reference-toggle]");
  const referenceOpacity=root.querySelector("[data-jigsaw-reference-opacity]");
  const referenceKey=`puzzary:jigsaw-reference:${root.dataset.puzzleId || "puzzle"}`;
  let referenceVisible=!!referenceToggle;
  let referencePercent=Math.max(10,Math.min(100,Number(root.dataset.referenceOpacity) || 35));
  try {
    const saved=JSON.parse(localStorage.getItem(referenceKey) || "null");
    if (saved && typeof saved === "object") {
      if (typeof saved.visible === "boolean") referenceVisible=saved.visible;
      if (Number.isFinite(Number(saved.opacity))) referencePercent=Math.max(10,Math.min(100,Number(saved.opacity)));
    }
  } catch (_) {}

  function renderReference() {
    image.hidden=!referenceToggle || !referenceVisible;
    board.style.setProperty("--reference-opacity",String(referencePercent/100));
    if (referenceToggle) {
      referenceToggle.setAttribute("aria-pressed",String(referenceVisible));
      referenceToggle.textContent=referenceVisible ? "Hide reference" : "Show reference";
    }
    if (referenceOpacity) { referenceOpacity.value=String(referencePercent);referenceOpacity.disabled=!referenceVisible; }
  }

  function saveReference() {
    try { localStorage.setItem(referenceKey,JSON.stringify({visible:referenceVisible,opacity:referencePercent})); } catch (_) {}
  }

  function hideActiveDragPreview() {
    if (!activeDragPreview) return;
    activeDragPreview.classList.remove("is-active");
    Object.assign(activeDragPreview.style,{display:"none",left:"0",top:"0",zIndex:"-1",filter:"none"});
    activeDragPreview=null;
  }

  function clearDragPreviews() {
    hideActiveDragPreview();
    for (const canvas of dragPreviews.values()) canvas.remove();
    dragPreviews.clear();
  }

  function edgeKind(row, column, side) {
    if (side === "top") return row === 0 ? "flat" : (((row - 1 + column) % 2 === 0) ? "in" : "out");
    if (side === "right") return column === columns - 1 ? "flat" : ((row + column) % 2 === 0 ? "out" : "in");
    if (side === "bottom") return row === rows - 1 ? "flat" : ((row + column) % 2 === 0 ? "out" : "in");
    return column === 0 ? "flat" : ((row + column - 1) % 2 === 0 ? "in" : "out");
  }

  function traditionalPath(row, column) {
    const persisted=piecePositions.get(`${row}:${column}`)?.dataset.path;
    if (persisted) return persisted;
    const top=edgeKind(row,column,"top"), right=edgeKind(row,column,"right");
    const bottom=edgeKind(row,column,"bottom"), left=edgeKind(row,column,"left");
    const topY=top === "out" ? 0 : 20, rightX=right === "out" ? 120 : 100;
    const bottomY=bottom === "out" ? 120 : 100, leftX=left === "out" ? 0 : 20;
    const d=["M10 10"];
    d.push(top === "flat" ? "L110 10" : `L45 10 C45 ${topY} 50 ${topY} 60 ${topY} C70 ${topY} 75 ${topY} 75 10 L110 10`);
    d.push(right === "flat" ? "L110 110" : `L110 45 C${rightX} 45 ${rightX} 50 ${rightX} 60 C${rightX} 70 ${rightX} 75 110 75 L110 110`);
    d.push(bottom === "flat" ? "L10 110" : `L75 110 C75 ${bottomY} 70 ${bottomY} 60 ${bottomY} C50 ${bottomY} 45 ${bottomY} 45 110 L10 110`);
    d.push(left === "flat" ? "L10 10" : `L10 75 C${leftX} 75 ${leftX} 70 ${leftX} 60 C${leftX} 50 ${leftX} 45 10 45 L10 10`);
    d.push("Z");
    return d.join(" ");
  }

  function traditionalMask(row, column) {
    const path=traditionalPath(row,column);
    const svg=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" preserveAspectRatio="none"><path d="${path}" fill="white"/></svg>`;
    return `url("data:image/svg+xml,${encodeURIComponent(svg)}")`;
  }

  function createDragPreview(piece) {
    if (!window.Path2D) return null;
    const slot=slots.values().next().value;
    const rect=slot?.getBoundingClientRect();
    if (!rect?.width || !rect?.height || !image.complete || !image.naturalWidth) return null;
    const row=Number(piece.dataset.row), column=Number(piece.dataset.column);
    const bleed=traditional ? .1 : 0;
    const width=Math.max(1,Math.round(rect.width*(1+2*bleed)));
    const height=Math.max(1,Math.round(rect.height*(1+2*bleed)));
    const canvas=document.createElement("canvas");
    canvas.className="jigsaw-drag-preview";canvas.width=width;canvas.height=height;
    canvas.style.cssText=`display:none;position:fixed;left:0;top:0;z-index:-1;width:${width}px;height:${height}px;pointer-events:none`;
    const context=canvas.getContext("2d");
    if (!context) return null;
    if (traditional) {
      context.scale(width/120,height/120);context.clip(new Path2D(traditionalPath(row,column)));context.setTransform(1,0,0,1,0,0);
    }
    const cellWidth=width/(1+2*bleed), cellHeight=height/(1+2*bleed);
    context.drawImage(image,(-column+bleed)*cellWidth,(-row+bleed)*cellHeight,columns*cellWidth,rows*cellHeight);
    canvas.dataset.piecePreview=piece.dataset.piece;
    return canvas;
  }

  function refreshDragPreviews() {
    clearDragPreviews();
    for (const [pieceId,piece] of pieces) {
      const canvas=createDragPreview(piece);
      if (canvas) { document.body.append(canvas);dragPreviews.set(pieceId,canvas); }
    }
  }

  function setDragPreview(piece,event) {
    if (!event.dataTransfer) return;
    if (!dragPreviews.has(piece.dataset.piece)) return;
    event.dataTransfer.setDragImage(transparentDragImage,0,0);
    showDragPreview(piece, event);
  }

  function showDragPreview(piece, event) {
    const canvas = dragPreviews.get(piece.dataset.piece);
    if (!canvas) return;
    activeDragPreview=canvas;canvas.classList.add("is-active");
    Object.assign(canvas.style,{display:"block",zIndex:"1000",filter:"drop-shadow(0 3px 5px #0008)"});
    moveDragPreview(event);
  }

  function moveDragPreview(event) {
    if (!activeDragPreview || event.clientX <= 0 || event.clientY <= 0) return;
    activeDragPreview.style.left=`${event.clientX-activeDragPreview.width/2}px`;
    activeDragPreview.style.top=`${event.clientY-activeDragPreview.height/2}px`;
  }

  function fitBoard() {
    if (!boardFrame) return;
    const imageWidth=Number(board.dataset.imageWidth) || image.naturalWidth || columns;
    const imageHeight=Number(board.dataset.imageHeight) || image.naturalHeight || rows;
    const ratio=imageWidth/imageHeight;
    const availableWidth=Math.max(1,boardFrame.clientWidth);
    const top=boardFrame.getBoundingClientRect().top;
    const availableHeight=Math.max(160,Math.min(window.innerHeight * .78,window.innerHeight-top-24));
    const width=Math.max(1,Math.min(850,availableWidth,availableHeight*ratio));
    board.style.width=`${Math.floor(width)}px`;
    board.style.height=`${Math.floor(width/ratio)}px`;
    const boardHeight=Math.floor(width/ratio);
    const cell = slots.values().next().value?.getBoundingClientRect();
    if (cell?.width && cell.height) {
      const scale = traditional ? 1.2 : 1;
      tray.style.setProperty("--tray-piece-width", `${cell.width * scale}px`);
      tray.style.setProperty("--tray-piece-height", `${cell.height * scale}px`);
    }
    if (window.matchMedia("(min-width: 761px)").matches) tray.style.maxHeight=`${Math.max(180,boardHeight-44)}px`;
    else tray.style.maxHeight="18rem";
    refreshDragPreviews();
    if (touchDrag?.moved) showDragPreview(touchDrag.piece, touchDrag);
    renderAssembled();
  }

  function piecePosition(piece) {
    const column = Number(piece.dataset.column), row = Number(piece.dataset.row);
    piece.style.setProperty("--piece-image", `url("${image.currentSrc || image.src}")`);
    piece.style.setProperty("--rows", rows);
    piece.style.setProperty("--columns", columns);
    piece.style.setProperty("--piece-ratio", `${image.naturalWidth / columns}/${image.naturalHeight / rows}`);
    piece.style.setProperty("--piece-x", columns === 1 ? "0%" : `${column * 100 / (columns - 1)}%`);
    piece.style.setProperty("--piece-y", rows === 1 ? "0%" : `${row * 100 / (rows - 1)}%`);
    if (traditional) {
      piece.classList.add("is-traditional");
      piece.style.setProperty("--piece-mask",traditionalMask(row,column));
      piece.style.setProperty("--traditional-x",`${(-column+.1)*100/(1.2-columns)}%`);
      piece.style.setProperty("--traditional-y",`${(-row+.1)*100/(1.2-rows)}%`);
    }
  }

  function renderAssembled() {
    if (!assembled || !image.complete || !image.naturalWidth || !window.Path2D) return;
    const width=Math.max(1,board.clientWidth),height=Math.max(1,board.clientHeight);
    const ratio=Math.max(1,Math.min(2,window.devicePixelRatio || 1));
    const pixelWidth=Math.max(1,Math.round(width*ratio)),pixelHeight=Math.max(1,Math.round(height*ratio));
    if (assembled.width !== pixelWidth) assembled.width=pixelWidth;
    if (assembled.height !== pixelHeight) assembled.height=pixelHeight;
    const context=assembled.getContext("2d");
    if (!context) return;
    context.setTransform(ratio,0,0,ratio,0,0);context.clearRect(0,0,width,height);
    const mask=new Path2D(),cellWidth=width/columns,cellHeight=height/rows;
    let placed=0;
    for (const [pieceId,piece] of pieces) {
      if (!answers[pieceId]) continue;
      placed+=1;
      const row=Number(piece.dataset.row),column=Number(piece.dataset.column);
      if (traditional && typeof mask.addPath === "function") {
        const transform=new DOMMatrix().translate(column*cellWidth-cellWidth*.1,row*cellHeight-cellHeight*.1)
          .scale(cellWidth*1.2/120,cellHeight*1.2/120);
        mask.addPath(new Path2D(traditionalPath(row,column)),transform);
      } else {
        mask.rect(column*cellWidth,row*cellHeight,cellWidth,cellHeight);
      }
    }
    if (!placed) return;
    context.fillStyle="#fff";context.fill(mask);
    context.globalCompositeOperation="source-in";
    context.drawImage(image,0,0,width,height);
    context.globalCompositeOperation="source-over";
  }

  function render() {
    for (const [pieceId,piece] of pieces) {
      piecePosition(piece);
      const slot = slots.get(answers[pieceId]);
      const parent = slot || tray;
      if (piece.parentElement !== parent) parent.append(piece);
      if (slot) piece.draggable = false;
      piece.classList.toggle("is-placed",!!slot);
      slots.get(expected.get(pieceId))?.classList.toggle("is-filled",!!slot);
      piece.setAttribute("aria-pressed", String(selected === pieceId));
      piece.setAttribute("aria-label", slot ? `Placed piece ${pieceId.slice(1)}` : `Loose piece ${pieceId.slice(1)}`);
    }
    const placed = [...expected].filter(([pieceId,slotId]) => answers[pieceId] === slotId).length;
    const done = expected.size > 0 && placed === expected.size;
    renderAssembled();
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

  function touchTarget(drag) {
    const slot = document.elementFromPoint(drag.clientX, drag.clientY)?.closest("[data-slot]");
    return board.contains(slot) ? slot : null;
  }

  function updateTouchTarget(drag) {
    const target = touchTarget(drag);
    if (target === drag.target) return;
    drag.target?.classList.remove("is-target");
    drag.target = target;
    target?.classList.add("is-target");
  }

  function scrollWhileDragging(drag) {
    if (touchDrag !== drag) return;
    const viewport = window.visualViewport;
    const top = viewport?.offsetTop ?? 0;
    const bottom = top + (viewport?.height ?? window.innerHeight);
    const edge = 48;
    const direction = drag.clientY < top + edge ? -1 : drag.clientY > bottom - edge ? 1 : 0;
    if (direction) window.scrollBy({top: direction * 12, behavior: "instant"});
    updateTouchTarget(drag);
    drag.scrollFrame = requestAnimationFrame(() => scrollWhileDragging(drag));
  }

  function finishTouchDrag() {
    const drag = touchDrag;
    if (!drag) return;
    touchDrag = null;
    if (drag.scrollFrame) cancelAnimationFrame(drag.scrollFrame);
    drag.target?.classList.remove("is-target");
    hideActiveDragPreview();
    if (drag.piece.hasPointerCapture(drag.pointerId)) drag.piece.releasePointerCapture(drag.pointerId);
  }

  // Native HTML drag events are for mouse input. Capture the touch pointer
  // for the gesture and use viewport hit-testing because capture retargets
  // pointer events to the piece, even when the finger is over the board.
  root.addEventListener("pointerdown", event => {
    if (event.isPrimary) ignoreTouchClick = false;
    const piece = event.target.closest("[data-piece]");
    if (!piece || !tray.contains(piece)) return;
    // A native draggable can bring up the phone's context menu before
    // JavaScript gets a drag event. Arm it only for a non-touch press.
    piece.draggable = event.pointerType !== "touch";
    if (piece.draggable || !event.isPrimary) return;
    piece.setPointerCapture(event.pointerId);
    touchDrag = {
      piece, pointerId: event.pointerId, startX: event.clientX, startY: event.clientY,
      clientX: event.clientX, clientY: event.clientY, moved: false, target: null, scrollFrame: null,
    };
  });
  root.addEventListener("pointermove", event => {
    const drag = touchDrag;
    if (!drag || event.pointerId !== drag.pointerId) return;
    drag.clientX = event.clientX;
    drag.clientY = event.clientY;
    if (!drag.moved) {
      if (Math.hypot(drag.clientX - drag.startX, drag.clientY - drag.startY) < 8) return;
      drag.moved = true;
      showDragPreview(drag.piece, drag);
      scrollWhileDragging(drag);
    } else {
      moveDragPreview(drag);
      updateTouchTarget(drag);
    }
  });
  root.addEventListener("pointerup", event => {
    const drag = touchDrag;
    if (!drag || event.pointerId !== drag.pointerId) return;
    const slot = drag.moved ? touchTarget(event) : null;
    ignoreTouchClick = true;
    finishTouchDrag();
    if (!tray.contains(drag.piece)) return;
    if (slot) place(drag.piece.dataset.piece, slot.dataset.slot);
    else if (!drag.moved) select(drag.piece.dataset.piece);
  });
  function cancelTouchDrag() {
    if (!touchDrag) return;
    ignoreTouchClick = true;
    finishTouchDrag();
  }
  for (const eventName of ["pointercancel", "lostpointercapture"]) {
    root.addEventListener(eventName, event => {
      if (event.pointerId === touchDrag?.pointerId) cancelTouchDrag();
    });
  }
  window.addEventListener("pointerdown", event => {
    if (event.pointerType === "touch" && touchDrag && event.pointerId !== touchDrag.pointerId) cancelTouchDrag();
  }, true);
  window.addEventListener("blur", cancelTouchDrag);
  window.addEventListener("pagehide", cancelTouchDrag);
  root.addEventListener("click", event => {
    if (!ignoreTouchClick || !event.detail) return;
    ignoreTouchClick = false;
    event.preventDefault();
    event.stopImmediatePropagation();
  }, true);
  root.addEventListener("contextmenu", event => {
    const piece = event.target.closest("[data-piece]");
    if (piece && tray.contains(piece) && (event.pointerType === "touch" || !piece.draggable)) {
      event.preventDefault();
    }
  });

  for (const piece of pieces.values()) {
    piece.addEventListener("click",event => {
      event.stopPropagation();
      const placed = answers[piece.dataset.piece];
      if (placed) { answers[piece.dataset.piece] = ""; selected = piece.dataset.piece; feedback = "Piece returned to the tray."; render(); queueSave(); }
      else select(piece.dataset.piece);
    });
    piece.addEventListener("dragstart",event => {
      if (touchDrag) { event.preventDefault(); return; }
      selected = piece.dataset.piece;
      event.dataTransfer?.setData("text/plain",selected);
      setDragPreview(piece,event);
    });
    piece.addEventListener("drag",moveDragPreview);
    piece.addEventListener("dragend",hideActiveDragPreview);
  }
  for (const [slotId,slot] of slots) {
    slot.addEventListener("click",() => place(selected,slotId));
    slot.addEventListener("dragover",event => { event.preventDefault(); slot.classList.add("is-target"); });
    slot.addEventListener("dragleave",() => slot.classList.remove("is-target"));
    slot.addEventListener("drop",event => { event.preventDefault(); hideActiveDragPreview(); slot.classList.remove("is-target"); place(event.dataTransfer?.getData("text/plain") || selected,slotId); });
  }
  root.querySelector("[data-jigsaw-shuffle]").addEventListener("click",() => {
    cancelTouchDrag();
    const loose = [...pieces.values()].filter(piece => !answers[piece.dataset.piece]);
    for (let index=loose.length-1;index>0;index-=1) { const swap=Math.floor(Math.random()*(index+1)); [loose[index],loose[swap]]=[loose[swap],loose[index]]; }
    loose.forEach(piece => tray.append(piece)); selected=""; feedback="Loose pieces shuffled."; render();
  });
  root.querySelector("[data-jigsaw-reset]").addEventListener("click",async () => {
    cancelTouchDrag();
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

  referenceToggle?.addEventListener("click",() => { referenceVisible=!referenceVisible;renderReference();saveReference(); });
  referenceOpacity?.addEventListener("input",event => { referencePercent=Number(event.target.value);renderReference();saveReference(); });

  image.addEventListener("load",() => { fitBoard(); render(); },{once:true});
  window.addEventListener("resize",fitBoard,{passive:true});
  window.addEventListener("orientationchange",fitBoard,{passive:true});
  if (window.ResizeObserver && boardFrame) new ResizeObserver(fitBoard).observe(boardFrame);
  renderReference();
  fitBoard();
  render();
  if (group) group.register({
    read() { return {...answers}; },
    pointerSurface() { return workspace; },
    scope(values) { return Object.fromEntries(Object.entries(values || {}).filter(([key,value]) => expected.get(key) === value)); },
    apply(data,snapshot) {
      answers={...(data.answers || {})};groupSnapshot=snapshot;selected="";feedback="";
      const endedDrag = snapshot.closed || snapshot.edits_paused || snapshot.role === "spectator";
      if (touchDrag && (endedDrag || answers[touchDrag.piece.dataset.piece])) cancelTouchDrag();
      const reset=root.querySelector("[data-jigsaw-reset]");reset.disabled=!snapshot.can_moderate;
      reset.title=snapshot.can_moderate?"Reset the shared jigsaw":"Only the group host or a moderator can reset the shared jigsaw";
      render();
    },
  });
})();
