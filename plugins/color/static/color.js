(() => {
  const root = document.querySelector(".color-play");
  if (!root) return;
  const canvas = root.querySelector("canvas:not([data-line-canvas])"), context = canvas.getContext("2d");
  const lineCanvas = root.querySelector("[data-line-canvas]"), lineContext = lineCanvas.getContext("2d");
  const lineElement = root.querySelector(".color-stage img"), stage = root.querySelector(".color-stage");
  const wrap = root.querySelector(".color-stage-wrap"), status = root.querySelector(".color-status");
  const regions = JSON.parse(root.dataset.regions || "[]"), palette = JSON.parse(root.dataset.palette || "[]");
  const authoredBackground = JSON.parse(root.dataset.background || "{}");
  const progressive = JSON.parse(root.dataset.progressive || '{"enabled":false}');
  const width = Number(root.dataset.width), height = Number(root.dataset.height), mode = root.dataset.mode;
  const progressUrl = root.dataset.progressUrl;
  const requiredRegions = regions.filter(region => !region.background), backgroundRegions = regions.filter(region => region.background);
  const regionById = new Map(requiredRegions.map(region => [region.id, region]));
  const regionAt = new Int32Array(width * height);
  requiredRegions.forEach((region, index) => region.runs.forEach(([y, start, end]) => {
    for (let x = start; x <= end; x += 1) regionAt[y * width + x] = index + 1;
  }));
  let answers = {};
  try { answers = JSON.parse(root.dataset.answers || "{}"); } catch (_error) { answers = {}; }
  let revealed = new Set(JSON.parse(root.dataset.revealed || "[]"));
  let progressBackground = JSON.parse(root.dataset.progressBackground || "{}");
  let selectedColor = palette[0]?.color || "#4F8EF7", undo = [], redo = [], saveTimer = null;
  let saving = false, dirty = false, completed = false, groupSnapshot = null, feedback = "";
  let backgroundImage = null, backgroundImageSource = "";
  const group = window.PuzzaryGroup || null, lineImage = new Image(), preparedLines = document.createElement("canvas"), preparedContext = preparedLines.getContext("2d",{willReadFrequently:true});
  let outlinePixels, visibleOutline, strokeWidths, linesReady = false;
  function prepareLineImage() {
    preparedLines.width = width;
    preparedLines.height = height;
    preparedContext.drawImage(lineImage, 0, 0, width, height);
    const pixels = preparedContext.getImageData(0, 0, width, height);
    const data = pixels.data;
    for (let offset = 0; offset < data.length; offset += 4) {
      if (data[offset] >= 250 && data[offset + 1] >= 250 && data[offset + 2] >= 250) {
        data[offset + 3] = 0;
      }
    }
    if (progressive.enabled) {
      outlinePixels = pixels;
      visibleOutline = preparedContext.createImageData(width, height);
      visibleOutline.data.set(data);
      strokeWidths = new Uint16Array(width * height);
      strokeWidths.fill(65535);
      scanStrokeRuns((start, stride, length) => {
        for (let i = 0; i < length; i += 1) {
          const pixel = start + i * stride;
          strokeWidths[pixel] = Math.min(strokeWidths[pixel], length);
        }
      });
    }
    preparedContext.putImageData(pixels, 0, 0);
    linesReady = true;
  }

  function scanStrokeRuns(visit) {
    const data = outlinePixels.data;
    function scan(start, stride, length) {
      let position = 0;
      while (position < length) {
        const first = position;
        while (position < length && data[(start + position * stride) * 4 + 3]) position += 1;
        if (position > first) {
          const before = first > 0 ? regionAt[start + (first - 1) * stride] : 0;
          const after = position < length ? regionAt[start + position * stride] : 0;
          visit(start + first * stride, stride, position - first, before, after);
        }
        position += 1;
      }
    }
    for (let y = 0; y < height; y += 1) scan(y * width, 1, width);
    for (let x = 0; x < width; x += 1) scan(x, width, height);
  }

  function revealOutline(visible) {
    const shown = [false, ...requiredRegions.map(region => visible.has(region.id))];
    const source = outlinePixels.data, result = visibleOutline.data;
    for (let pixel = 0; pixel < regionAt.length; pixel += 1) {
      const alpha = pixel * 4 + 3;
      result[alpha] = shown[regionAt[pixel]] ? source[alpha] : 0;
    }
    // Use the shorter cross-section at each pixel to reveal across a stroke.
    // Following the longer run could reveal an entire connected outline.
    scanStrokeRuns((start, stride, length, before, after) => {
      function revealFrom(pixel, step) {
        for (let i = 0; i < length; i += 1, pixel += step) {
          if (strokeWidths[pixel] < length) break;
          const alpha = pixel * 4 + 3;
          result[alpha] = source[alpha];
        }
      }
      if (shown[before]) revealFrom(start, stride);
      if (shown[after]) revealFrom(start + (length - 1) * stride, -stride);
    });
    // At bends and joins, the shortest cross-section can switch direction
    // within one stroke. Restore short gaps bounded by already visible ink.
    // Scan only continuous source ink so open paper stays open.
    const restored = [];
    scanStrokeRuns((start, stride, length) => {
      let lastVisible = -1;
      let gapWidth = Infinity;
      for (let i = 0; i < length; i += 1) {
        const pixel = start + i * stride;
        if (result[pixel * 4 + 3]) {
          if (lastVisible >= 0 && i - lastVisible - 1 <= gapWidth) {
            for (let gap = lastVisible + 1; gap < i; gap += 1) {
              restored.push((start + gap * stride) * 4 + 3);
            }
          }
          lastVisible = i;
          gapWidth = Infinity;
        } else {
          gapWidth = Math.min(gapWidth, strokeWidths[pixel]);
        }
      }
    });
    for (const alpha of restored) result[alpha] = source[alpha];
    // Follow nearby original ink around corners where neither straight
    // cross-section alone can cover a curved stroke. Limit the walk so it
    // cannot travel along the whole connected drawing.
    const cornerReach = Math.min(8, Math.floor(Math.min(width, height) / 75));
    let frontier = [];
    if (cornerReach > 0) {
      for (let pixel = 0; pixel < regionAt.length; pixel += 1) {
        const alpha = pixel * 4 + 3;
        if (result[alpha]) frontier.push(pixel);
      }
    }
    for (let distance = 0; distance < cornerReach && frontier.length; distance += 1) {
      const next = [];
      for (const pixel of frontier) {
        const x = pixel % width, y = Math.floor(pixel / width);
        for (let dy = -1; dy <= 1; dy += 1) {
          for (let dx = -1; dx <= 1; dx += 1) {
            if (x + dx < 0 || x + dx >= width || y + dy < 0 || y + dy >= height) continue;
            const neighbor = pixel + dy * width + dx;
            const alpha = neighbor * 4 + 3;
            if (!source[alpha] || result[alpha]) continue;
            result[alpha] = source[alpha];
            next.push(neighbor);
          }
        }
      }
      frontier = next;
    }
    preparedContext.putImageData(visibleOutline, 0, 0);
  }
  lineImage.onload = ()=>{prepareLineImage();render();}; lineImage.src = root.dataset.lineArt;

  function fillRuns(target, region, color) {
    target.fillStyle = color;
    region.runs.forEach(([y, start, end]) => target.fillRect(start, y, end - start + 1, 1));
  }
  function maskRegions(target, items) {
    target.beginPath();
    items.forEach(region => region.runs.forEach(([y, start, end]) => target.rect(start, y, end-start+1, 1)));
    target.clip();
  }
  function imageBox(image, fit, position) {
    if (fit === "stretch") return {x:0, y:0, width, height};
    const scale = fit === "contain" ? Math.min(width/image.naturalWidth,height/image.naturalHeight) : Math.max(width/image.naturalWidth,height/image.naturalHeight);
    const drawWidth=image.naturalWidth*scale,drawHeight=image.naturalHeight*scale;
    let x=(width-drawWidth)/2,y=(height-drawHeight)/2;
    if(position==="left")x=0;if(position==="right")x=width-drawWidth;if(position==="top")y=0;if(position==="bottom")y=height-drawHeight;
    return{x,y,width:drawWidth,height:drawHeight};
  }
  function parseBackgroundAnswer() {
    if (answers.__background) { try { return JSON.parse(answers.__background); } catch (_error) {} }
    return progressBackground?.kind && progressBackground.kind!=="default" ? progressBackground : authoredBackground.default || {kind:"none",value:"",fit:"cover",position:"center"};
  }
  function loadBackground(value) {
    if (!value || value === backgroundImageSource) return;
    backgroundImageSource=value;backgroundImage=new Image();backgroundImage.onload=render;
    backgroundImage.onerror=()=>{backgroundImage=null;feedback="The selected background image could not be displayed.";render();};backgroundImage.src=value;
  }
  function participantCount(){return groupSnapshot?.context?.participants?.length||1;}
  function scaledStarts(){const starts=[...(progressive.starting_region_ids||[])];if(progressive.scale_starting_regions){const target=Math.max(starts.length,participantCount());for(const item of progressive.candidate_region_ids||[]){if(!starts.includes(item))starts.push(item);if(starts.length>=target)break;}}return starts;}
  function validRevealFill(id){return Boolean(answers[id])&&(mode==="free"||answers[id]===regionById.get(id)?.target);}
  function deriveRevealed(){
    if(!progressive.enabled)return new Set(requiredRegions.map(region=>region.id));
    const next=new Set(scaledStarts().filter(id=>regionById.has(id)));
    if(progressive.rule==="sequential"){let changed=true;while(changed){const desired=Math.min((progressive.sequence||[]).length,scaledStarts().length+[...next].filter(validRevealFill).length),before=next.size;for(const id of progressive.sequence||[]){if(next.size<desired)next.add(id);}changed=next.size!==before;}}
    else{let changed=true;while(changed){const before=next.size;[...next].filter(validRevealFill).forEach(id=>(progressive.adjacency?.[id]||[]).forEach(neighbor=>next.add(neighbor)));changed=next.size!==before;}}
    return next;
  }
  function renderBackground(){
    context.fillStyle="#fff";context.fillRect(0,0,width,height);if(!backgroundRegions.length)return;const state=parseBackgroundAnswer();
    if(state.kind==="color"&&/^#[0-9A-F]{6}$/i.test(state.value||""))backgroundRegions.forEach(region=>fillRuns(context,region,state.value));
    else if(state.kind==="image"&&state.value){loadBackground(state.value);if(backgroundImage?.complete&&backgroundImage.naturalWidth){context.save();maskRegions(context,backgroundRegions);const box=imageBox(backgroundImage,state.fit||"cover",state.position||"center");context.drawImage(backgroundImage,box.x,box.y,box.width,box.height);context.restore();}}
  }
  function renderLines(visible) {
    lineContext.clearRect(0, 0, width, height);
    lineElement.hidden = true;
    lineCanvas.hidden = true;
    if (!lineImage.complete || !lineImage.naturalWidth || !preparedLines.width) return;
    if (progressive.enabled) {
      if (visible.size === requiredRegions.length) preparedContext.putImageData(outlinePixels, 0, 0);
      else revealOutline(visible);
    }
    context.drawImage(preparedLines, 0, 0);
  }
  function render(){
    revealed=deriveRevealed();context.clearRect(0,0,width,height);renderBackground();requiredRegions.forEach(region=>{if(revealed.has(region.id)&&answers[region.id])fillRuns(context,region,answers[region.id]);});renderLines(revealed);
    root.querySelectorAll("[data-region-button]").forEach(button=>{const available=revealed.has(button.dataset.regionButton);button.hidden=progressive.enabled&&!available;button.disabled=!available;});
    root.querySelector("[data-undo]").disabled=undo.length===0||!historyCurrent(undo.at(-1),"undo");root.querySelector("[data-redo]").disabled=redo.length===0||!historyCurrent(redo.at(-1),"redo");
    const filled=requiredRegions.filter(region=>answers[region.id]).length,revealText=progressive.enabled?` ${revealed.size} of ${requiredRegions.length} regions revealed.`:"";
    const summary=mode==="numbers"?`${filled} of ${requiredRegions.length} regions colored.${revealText}`:answers.__complete==="1"?"Coloring marked complete.":`${filled} of ${requiredRegions.length} regions colored.${revealText}`;status.textContent=feedback||summary;
    window.PuzzaryExport?.refresh();
  }
  function answerValue(regionId){return answers[regionId]||"";}
  function historyCurrent(item,direction){if(!item)return false;const expected=direction==="undo"?item.after:item.before;if(answerValue(item.regionId)!==expected)return false;if(!group)return true;const owner=groupSnapshot?.state?._attribution?.owners?.[item.regionId],revision=direction==="undo"?item.afterRevision:item.beforeRevision;return Boolean(owner&&revision&&owner.user_id===groupSnapshot.user_id&&owner.revision===revision);}
  function adoptHistoryRevision(){if(!group||!groupSnapshot)return;const adopt=(item,direction)=>{if(!item)return;const owner=groupSnapshot.state?._attribution?.owners?.[item.regionId],expected=direction==="after"?item.after:item.before;if(owner&&owner.user_id===groupSnapshot.user_id&&answerValue(item.regionId)===expected)item[`${direction}Revision`]=owner.revision;};adopt(undo.at(-1),"after");adopt(redo.at(-1),"before");}
  function completionState(showFeedback=false){if(mode==="free")return answers.__complete==="1";const wrong=requiredRegions.filter(region=>answers[region.id]&&answers[region.id]!==region.target),done=requiredRegions.length>0&&requiredRegions.every(region=>answers[region.id]===region.target);if(showFeedback&&wrong.length&&root.dataset.incorrectFeedback==="true")status.textContent=`${wrong.length} region${wrong.length===1?" has":"s have"} a different color than the legend.`;else if(showFeedback&&!done)status.textContent="Keep coloring; some numbered regions are unfinished.";if(done&&!completed)window.PuzzaryCelebrate?.complete();completed=done;return done;}
  async function save(strict=false){if(group)return;dirty=true;if(saving)return;saving=true;let failed=false;while(dirty){dirty=false;try{const response=await fetch(progressUrl,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({answers})});if(!response.ok)throw new Error("save failed");}catch(_error){status.textContent="Progress could not be saved. Your next change will retry.";failed=true;break;}}saving=false;if(failed&&strict)throw new Error("Progress could not be saved");}
  function queueSave(){if(group){group.save();return;}clearTimeout(saveTimer);saveTimer=setTimeout(save,150);}
  window.PuzzaryPrintState={async flush(){clearTimeout(saveTimer);saveTimer=null;if(group)return group.flush();while(saving)await new Promise(resolve=>setTimeout(resolve,20));return save(true);}};
  function changeRegion(regionId,color,record=true){const region=regionById.get(regionId);if(!region||!revealed.has(regionId)){feedback="That region has not been revealed yet.";render();return;}const before=answers[regionId]||"";if(before===color)return;if(record){undo.push({regionId,before,after:color,beforeRevision:null,afterRevision:null});redo=[];}if(color)answers[regionId]=color;else delete answers[regionId];delete answers.__complete;const previousCount=revealed.size;revealed=deriveRevealed();feedback=revealed.size>previousCount?`${revealed.size-previousCount} new region${revealed.size-previousCount===1?"":"s"} revealed.`:"";render();completionState(false);queueSave();}
  function selectColor(color){selectedColor=color.toUpperCase();root.querySelectorAll("[data-color]").forEach(button=>button.setAttribute("aria-pressed",String(button.dataset.color.toUpperCase()===selectedColor)));}
  root.querySelectorAll("[data-color]").forEach(button=>button.addEventListener("click",()=>selectColor(button.dataset.color)));root.querySelector("[data-custom-color]")?.addEventListener("input",event=>selectColor(event.target.value));
  function fillAt(clientX,clientY){const box=canvas.getBoundingClientRect(),x=Math.max(0,Math.min(width-1,Math.floor((clientX-box.left)*width/box.width))),y=Math.max(0,Math.min(height-1,Math.floor((clientY-box.top)*height/box.height))),index=regionAt[y*width+x]-1;if(index>=0)changeRegion(requiredRegions[index].id,selectedColor);}
  root.querySelectorAll("[data-region-button]").forEach(button=>button.addEventListener("click",()=>changeRegion(button.dataset.regionButton,selectedColor)));
  root.querySelector("[data-undo]").addEventListener("click",()=>{const item=undo.at(-1);if(!item)return;if(!historyCurrent(item,"undo")){undo.pop();feedback="Undo skipped because another participant changed that region.";render();return;}undo.pop();redo.push(item);changeRegion(item.regionId,item.before,false);});
  root.querySelector("[data-redo]").addEventListener("click",()=>{const item=redo.at(-1);if(!item)return;if(!historyCurrent(item,"redo")){redo.pop();feedback="Redo skipped because the shared region changed.";render();return;}redo.pop();undo.push(item);changeRegion(item.regionId,item.after,false);});
  root.querySelector("[data-reset]").addEventListener("click",async()=>{if(!window.confirm("Clear every color and restore the authored background?"))return;if(group){const changed=await group.action("reset");if(changed){undo=[];redo=[];feedback="Shared artwork reset.";render();}return;}const cleared=Object.fromEntries(Object.keys(answers).map(key=>[key,""]));answers={};revealed=new Set();progressBackground={};undo=[];redo=[];render();fetch(progressUrl,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({answers:cleared})}).catch(()=>{status.textContent="Reset could not be saved. Try again while online.";});});
  root.querySelector("[data-complete]")?.addEventListener("click",()=>{answers.__complete="1";feedback="";render();queueSave();if(!completed)window.PuzzaryCelebrate?.complete();completed=true;});root.querySelector("[data-check]")?.addEventListener("click",async()=>{if(group)await group.action("check");if(completionState(true))status.textContent="Color by Numbers complete.";});

  function applyBackground(item){answers.__background=JSON.stringify(item);progressBackground=item;feedback="Background updated.";render();queueSave();}
  root.querySelector("[data-background-apply-color]")?.addEventListener("click",()=>applyBackground({kind:"color",value:root.querySelector("[data-background-color]").value.toUpperCase(),fit:"cover",position:"center"}));
  root.querySelector("[data-background-reset]")?.addEventListener("click",()=>{delete answers.__background;progressBackground=authoredBackground.default||{};backgroundImage=null;backgroundImageSource="";feedback="Authored background restored.";render();queueSave();});
  root.querySelector("[data-background-image]")?.addEventListener("change",event=>{const file=event.target.files[0];if(!file)return;if(!["image/png","image/jpeg","image/webp"].includes(file.type)||file.size>8*1024*1024){feedback="Use a PNG, JPEG, or WebP image no larger than 8 MB.";render();return;}const url=URL.createObjectURL(file),image=new Image();image.onload=()=>{const scale=Math.min(1,512/image.naturalWidth,512/image.naturalHeight),out=document.createElement("canvas");out.width=Math.max(1,Math.round(image.naturalWidth*scale));out.height=Math.max(1,Math.round(image.naturalHeight*scale));const outContext=out.getContext("2d");outContext.fillStyle="#fff";outContext.fillRect(0,0,out.width,out.height);outContext.drawImage(image,0,0,out.width,out.height);let value=out.toDataURL("image/jpeg",.78);if(value.length>56000)value=out.toDataURL("image/jpeg",.48);URL.revokeObjectURL(url);if(value.length>56000){feedback="Choose a smaller or simpler image for a shared background.";render();return;}applyBackground({kind:"image",value,fit:root.querySelector("[data-background-fit]").value,position:root.querySelector("[data-background-position]").value});};image.onerror=()=>{URL.revokeObjectURL(url);feedback="That background image could not be decoded.";render();};image.src=url;});
  for(const selector of ["[data-background-fit]","[data-background-position]"])root.querySelector(selector)?.addEventListener("change",()=>{const state=parseBackgroundAnswer();if(state.kind==="image")applyBackground({...state,fit:root.querySelector("[data-background-fit]").value,position:root.querySelector("[data-background-position]").value});});

  let zoom=1,panMode=false,spacePan=false,gestureUsed=false;const pointers=new Map();let panStart=null,pinchStart=null;const zoomInput=root.querySelector("[data-zoom]");
  function setZoom(next,clientX=null,clientY=null){next=Math.max(.5,Math.min(5,next));const old=stage.getBoundingClientRect(),wrapBox=wrap.getBoundingClientRect(),anchorX=clientX??wrapBox.left+wrap.clientWidth/2,anchorY=clientY??wrapBox.top+wrap.clientHeight/2,nx=old.width?(anchorX-old.left)/old.width:.5,ny=old.height?(anchorY-old.top)/old.height:.5;zoom=next;stage.style.width=`${zoom*100}%`;zoomInput.value=String(Math.round(zoom*100));const fresh=stage.getBoundingClientRect();wrap.scrollLeft+=fresh.left+fresh.width*nx-anchorX;wrap.scrollTop+=fresh.top+fresh.height*ny-anchorY;}
  function resetView(){setZoom(1);wrap.scrollTo({left:0,top:0});}
  zoomInput.addEventListener("input",event=>setZoom(Number(event.target.value)/100));root.querySelector("[data-zoom-in]").addEventListener("click",()=>setZoom(zoom*1.2));root.querySelector("[data-zoom-out]").addEventListener("click",()=>setZoom(zoom/1.2));root.querySelector("[data-fit]").addEventListener("click",resetView);root.querySelector("[data-view-reset]").addEventListener("click",resetView);
  root.querySelector("[data-pan]").addEventListener("click",event=>{panMode=!panMode;event.currentTarget.setAttribute("aria-pressed",String(panMode));wrap.dataset.pan=String(panMode);});root.querySelector("[data-expand]").addEventListener("click",()=>document.fullscreenElement?document.exitFullscreen():root.requestFullscreen?.());
  wrap.addEventListener("wheel",event=>{event.preventDefault();setZoom(zoom*Math.exp(-event.deltaY*.0015),event.clientX,event.clientY);},{passive:false});window.addEventListener("keydown",event=>{if(event.code==="Space"&&!event.repeat)spacePan=true;});window.addEventListener("keyup",event=>{if(event.code==="Space")spacePan=false;});
  wrap.addEventListener("pointerdown",event=>{pointers.set(event.pointerId,{x:event.clientX,y:event.clientY,startX:event.clientX,startY:event.clientY});wrap.setPointerCapture(event.pointerId);if(pointers.size===2){const values=[...pointers.values()];pinchStart={distance:Math.hypot(values[1].x-values[0].x,values[1].y-values[0].y),zoom,midX:(values[0].x+values[1].x)/2,midY:(values[0].y+values[1].y)/2};gestureUsed=true;}else if(panMode||spacePan||event.button===1){panStart={x:event.clientX,y:event.clientY,left:wrap.scrollLeft,top:wrap.scrollTop};gestureUsed=true;wrap.classList.add("is-panning");}else gestureUsed=false;});
  wrap.addEventListener("pointermove",event=>{const point=pointers.get(event.pointerId);if(!point)return;point.x=event.clientX;point.y=event.clientY;if(pointers.size>=2&&pinchStart){const values=[...pointers.values()].slice(0,2),distance=Math.hypot(values[1].x-values[0].x,values[1].y-values[0].y),midX=(values[0].x+values[1].x)/2,midY=(values[0].y+values[1].y)/2;setZoom(pinchStart.zoom*distance/Math.max(1,pinchStart.distance),midX,midY);wrap.scrollLeft-=midX-pinchStart.midX;wrap.scrollTop-=midY-pinchStart.midY;pinchStart.midX=midX;pinchStart.midY=midY;gestureUsed=true;}else if(panStart){wrap.scrollLeft=panStart.left-(event.clientX-panStart.x);wrap.scrollTop=panStart.top-(event.clientY-panStart.y);if(Math.hypot(event.clientX-panStart.x,event.clientY-panStart.y)>4)gestureUsed=true;}else if(Math.hypot(event.clientX-point.startX,event.clientY-point.startY)>8)gestureUsed=true;});
  function endPointer(event){const point=pointers.get(event.pointerId),shouldFill=point&&pointers.size===1&&!gestureUsed&&!panStart&&event.button===0;pointers.delete(event.pointerId);if(pointers.size<2)pinchStart=null;if(!pointers.size){panStart=null;wrap.classList.remove("is-panning");}if(shouldFill)fillAt(event.clientX,event.clientY);}
  wrap.addEventListener("pointerup",endPointer);wrap.addEventListener("pointercancel",endPointer);new ResizeObserver(()=>{if(zoom===1)resetView();}).observe(wrap);

  function artworkUnavailable() {
    if (group && !groupSnapshot) return "Join the Group Solve to export its artwork.";
    const done = mode === "free" ? answers.__complete === "1"
      : requiredRegions.length > 0 && requiredRegions.every(region => answers[region.id] === region.target);
    return done ? "" : "Complete the artwork to download it.";
  }

  async function exportArtwork(mime) {
    if (group && await group.flush() === false) {
      throw new Error("The shared artwork could not be saved. Try again while connected.");
    }
    const initialReason = artworkUnavailable();
    if (initialReason) throw new Error(initialReason);
    try {
      await lineImage.decode();
    } catch (_error) {
      throw new Error("The artwork outlines could not be loaded.");
    }
    if (!linesReady) prepareLineImage();

    const background = parseBackgroundAnswer();
    if (backgroundRegions.length && background.kind === "image" && background.value) {
      loadBackground(background.value);
      try {
        await backgroundImage.decode();
      } catch (_error) {
        throw new Error("The selected background image could not be loaded.");
      }
      if (parseBackgroundAnswer().value !== background.value) {
        throw new Error("The shared background changed. Download the updated artwork again.");
      }
    }
    const reason = artworkUnavailable();
    if (reason) throw new Error(reason);

    // The canvas contains only the artwork at its original dimensions. Zoom,
    // cursors, controls and other overlays are separate DOM elements.
    render();
    return new Promise(resolve => canvas.toBlob(resolve, mime));
  }

  window.PuzzaryExport?.register("artwork", {
    unavailableReason: artworkUnavailable,
    render: exportArtwork,
  });

  completed=completionState(false);render();
  if(group)group.register({read(){return{...answers};},pointerSurface(){return{element:canvas,clip:wrap};},scope(values){const allowed=new Set(requiredRegions.map(region=>region.id));if(mode==="free")allowed.add("__complete");if(authoredBackground.customizable)allowed.add("__background");return Object.fromEntries(Object.entries(values||{}).filter(([key])=>allowed.has(key)));},apply(data,snapshot){const previous=answers;answers={...(data.answers||{})};groupSnapshot=snapshot;revealed=new Set(data.revealed||[]);progressBackground=data.background||{};if(Object.keys(previous).length&&!Object.keys(answers).length){undo=[];redo=[];}adoptHistoryRevision();const reset=root.querySelector("[data-reset]");reset.disabled=!snapshot.can_moderate;reset.title=snapshot.can_moderate?"Reset the shared artwork":"Only the group host or a moderator can reset the shared artwork";feedback="";completed=completionState(false);render();}});
})();
