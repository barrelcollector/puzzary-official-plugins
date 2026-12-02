(() => {
  const DEFAULT_PALETTE = "#E74C3C Red\n#F39C12 Orange\n#F1C40F Yellow\n#2ECC71 Green\n#3498DB Blue\n#9B59B6 Purple";

  function editorTarget() {
    for (const form of document.querySelectorAll("form[data-generation-form], form[data-manual-form]")) {
      const manual = form.hasAttribute("data-manual-form");
      const type = form.querySelector(manual ? "[data-manual-puzzle-type]" : "[data-puzzle-type]");
      const field = form.querySelector(manual ? '[name="manual_definition"]' : '[name="gen_definition"]');
      if (type?.value === "color" && field && !field.dataset.colorEnhanced) return {form, field, manual};
    }
    return null;
  }

  function start() {
    const target = editorTarget();
    if (!target) return;
    const {form, field, manual} = target;
    field.dataset.colorEnhanced = "true";
    field.dataset.summarySkip = "true";
    const editor = document.createElement("section");
    editor.className = "panel color-editor";
    editor.innerHTML = `
      <style>.color-editor{display:grid;gap:1rem;margin:1rem 0}.color-editor-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:1rem}.color-editor canvas{width:100%;height:auto;border:1px solid var(--border);background:#fff;touch-action:none}.color-editor-controls{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:.75rem}.color-editor-regions{max-height:22rem;overflow:auto;display:grid;gap:.35rem}.color-editor-region{display:grid;grid-template-columns:auto minmax(130px,1fr) auto auto auto minmax(110px,auto);gap:.5rem;align-items:center;padding:.25rem}.color-editor-region.is-background{background:color-mix(in srgb,var(--accent) 18%,transparent);border-left:4px solid var(--accent)}.color-editor-region small{display:block}.color-editor .notice{margin:0}.color-editor-advanced{border:1px solid var(--border);border-radius:.5rem;padding:.75rem}.color-editor-advanced>summary{cursor:pointer;font-weight:700}.color-definition-advanced{margin-top:1rem}.color-definition-advanced>summary{cursor:pointer;font-weight:700}</style>
      <h3>Color Artwork</h3>
      <p class="muted">Choose an image and Puzzary will prepare its fillable regions automatically. The original stays in this browser; the saved puzzle contains only the processed artwork.</p>
      <div class="color-editor-controls">
        <label>Artwork file<input type="file" accept="image/png,image/jpeg,image/webp,image/svg+xml,application/pdf" data-art-file ${manual ? "" : "required"}></label>
        <label>PDF page<input type="number" min="1" max="100" value="1" data-pdf-page></label>
        <label>Mode<select data-art-mode><option value="free">Free Coloring</option><option value="numbers">Color by Numbers</option></select></label>
        <label><input type="checkbox" data-custom checked> Allow custom colors</label>
        <label><input type="checkbox" data-feedback checked> Show incorrect-color feedback</label>
      </div>
      <label>Palette (one #RRGGBB and optional label per line)<textarea rows="6" data-palette>${DEFAULT_PALETTE}</textarea></label>
      <details class="color-editor-advanced"><summary>Background and Progressive Reveal</summary>
        <h4>Background regions</h4><div class="color-editor-controls"><label><input type="checkbox" data-background-customizable> Let players customize the background</label><label>Authored default<select data-background-kind><option value="none">Original / none</option><option value="color">Solid color</option><option value="image">Image</option></select></label><label>Default color<input type="color" value="#FFFFFF" data-background-color></label><label>Default image<input type="file" accept="image/png,image/jpeg,image/webp" data-background-image></label><label>Image fit<select data-background-fit><option value="cover">Cover</option><option value="contain">Contain</option><option value="stretch">Stretch</option></select></label><label>Image position<select data-background-position><option value="center">Center</option><option value="top">Top</option><option value="bottom">Bottom</option><option value="left">Left</option><option value="right">Right</option></select></label></div>
        <h4>Progressive Reveal</h4><div class="color-editor-controls"><label><input type="checkbox" data-progressive-enabled> Enable Progressive Reveal</label><label>Reveal rule<select data-progressive-rule><option value="adjacent">Adjacent shared boundaries</option><option value="sequential">Defined sequence</option></select></label><label><input type="checkbox" data-progressive-scale> Scale starting regions with participant count</label></div><p class="muted">Use the region list to mark starting areas, multiplayer candidates, and sequence order. Disconnected areas automatically receive a fallback start.</p>
      </details>
      <div class="action-row"><button type="button" data-import>Import Again</button><button type="button" data-process disabled>Convert and Detect Regions</button></div>
      <p class="notice is-hidden" data-message role="status"></p>
      <div class="color-editor-grid"><div><h4>Original</h4><canvas data-original></canvas></div><div><h4>Processed line art</h4><canvas data-lines></canvas><label>Outline tool <select data-outline-tool><option value="none">Inspect</option><option value="draw">Close gaps / draw</option><option value="erase">Erase detail</option></select></label></div></div>
      <details class="color-editor-advanced"><summary>Advanced conversion and region editing</summary>
        <div class="color-editor-controls">
          <label>Conversion<select data-conversion><option value="line">Preserve dark outlines</option><option value="color">Derive outlines from colors</option></select></label>
          <label>Edge sensitivity<input type="range" min="10" max="120" value="42" data-sensitivity></label>
          <label>Outline thickness<input type="range" min="1" max="5" value="2" data-thickness></label>
          <label>Minimum region size<input type="number" min="10" max="10000" value="80" data-min-region></label>
          <label><input type="checkbox" data-exclude-background checked> Exclude outside background</label>
        </div>
        <div class="action-row"><button type="button" class="ghost-button" data-redetect disabled>Redetect After Outline Edits</button><button type="button" class="ghost-button" data-outline-undo disabled>Undo Outline</button><button type="button" class="ghost-button" data-outline-redo disabled>Redo Outline</button><button type="button" class="ghost-button" data-reprocess disabled>Reset Conversion</button></div>
        <div><h4>Detected regions</h4><div class="action-row"><button type="button" class="ghost-button" data-background-selected>Mark selected Background</button><button type="button" class="ghost-button" data-foreground-selected>Mark selected Fillable</button><button type="button" class="ghost-button" data-remove>Exclude Selected</button><button type="button" class="ghost-button" data-merge>Merge Selected</button><button type="button" class="ghost-button" data-split-x>Split Selected Vertically</button><button type="button" class="ghost-button" data-split-y>Split Selected Horizontally</button></div><div class="color-editor-regions" data-regions></div></div>
      </details>`;
    const fieldLabel = field.closest("label");
    fieldLabel.before(editor);
    const definitionDetails = document.createElement("details");
    definitionDetails.className = "color-definition-advanced";
    const definitionSummary = document.createElement("summary");
    definitionSummary.textContent = "Advanced generated region definition";
    definitionDetails.append(definitionSummary, fieldLabel);
    editor.after(definitionDetails);

    const originalCanvas = editor.querySelector("[data-original]");
    const lineCanvas = editor.querySelector("[data-lines]");
    const originalContext = originalCanvas.getContext("2d", {willReadFrequently: true});
    const lineContext = lineCanvas.getContext("2d", {willReadFrequently: true});
    const message = editor.querySelector("[data-message]");
    let sourceImage = null;
    let sourceData = null;
    let boundary = null;
    let regions = [];
    let backgroundImageData = "";
    let progressiveStarts = new Set();
    let progressiveCandidates = new Set();
    let progressiveSequence = [];
    let drawing = false;
    let boundaryUndo = [];
    let boundaryRedo = [];

    function note(text, danger = false) {
      message.textContent = text; message.classList.remove("is-hidden"); message.classList.toggle("danger", danger);
    }
    function palette() {
      const seen = new Set();
      return editor.querySelector("[data-palette]").value.split(/\r?\n/).map((line) => {
        const match = line.trim().match(/^(#[0-9a-f]{6})(?:\s+(.+))?$/i);
        if (!match || seen.has(match[1].toUpperCase())) return null;
        seen.add(match[1].toUpperCase()); return {color: match[1].toUpperCase(), label: (match[2] || match[1]).slice(0, 40)};
      }).filter(Boolean);
    }
    function closestColor(red, green, blue, colors) {
      let best = colors[0]?.color || "#4F8EF7", distance = Infinity;
      colors.forEach((item) => { const value = item.color.slice(1); const r=parseInt(value.slice(0,2),16),g=parseInt(value.slice(2,4),16),b=parseInt(value.slice(4),16); const d=(r-red)**2+(g-green)**2+(b-blue)**2;if(d<distance){distance=d;best=item.color;} });
      return best;
    }
    function encloseOuterEdge() {
      if (!boundary || !lineCanvas.width || !lineCanvas.height) return;
      const width = lineCanvas.width, height = lineCanvas.height;
      for (let x = 0; x < width; x += 1) {
        boundary[x] = 1;
        boundary[(height - 1) * width + x] = 1;
      }
      for (let y = 0; y < height; y += 1) {
        boundary[y * width] = 1;
        boundary[y * width + width - 1] = 1;
      }
    }
    function renderBoundary(showBackground = true) {
      encloseOuterEdge();
      const image = lineContext.createImageData(lineCanvas.width, lineCanvas.height);
      for (let i=0;i<boundary.length;i+=1) { const value=boundary[i]?0:255, offset=i*4; image.data[offset]=value;image.data[offset+1]=value;image.data[offset+2]=value;image.data[offset+3]=255; }
      lineContext.putImageData(image,0,0);
      if(showBackground){lineContext.fillStyle="rgba(52,152,219,.35)";regions.filter(region=>region.background).forEach(region=>region.runs.forEach(([y,start,end])=>lineContext.fillRect(start,y,end-start+1,1)));}
      editor.querySelector("[data-outline-undo]").disabled=boundaryUndo.length===0;
      editor.querySelector("[data-outline-redo]").disabled=boundaryRedo.length===0;
    }
    function detect() {
      if (!boundary) return;
      const w=lineCanvas.width,h=lineCanvas.height,min=Number(editor.querySelector("[data-min-region]").value||80),exclude=editor.querySelector("[data-exclude-background]").checked;
      const labels=new Int32Array(w*h); let next=1; const output=[]; const pixels=sourceData.data;
      for(let start=0;start<labels.length;start+=1){if(boundary[start]||labels[start])continue;const queue=[start];labels[start]=next;let head=0,touches=false,sumX=0,sumY=0,sumR=0,sumG=0,sumB=0;const indexes=[];while(head<queue.length){const index=queue[head++],x=index%w,y=Math.floor(index/w);indexes.push(index);sumX+=x;sumY+=y;sumR+=pixels[index*4];sumG+=pixels[index*4+1];sumB+=pixels[index*4+2];if(x===0||y===0||x===w-1||y===h-1)touches=true;for(const neighbor of [index-1,index+1,index-w,index+w]){if(neighbor<0||neighbor>=labels.length||labels[neighbor]||boundary[neighbor])continue;const nx=neighbor%w;if(Math.abs(nx-x)>1)continue;labels[neighbor]=next;queue.push(neighbor);}}if(indexes.length>=min&&!(exclude&&touches)){const runs=[];indexes.sort((a,b)=>a-b);let y=-1,x0=0,last=-2;indexes.forEach(index=>{const py=Math.floor(index/w),px=index%w;if(py!==y||px!==last+1){if(y>=0)runs.push([y,x0,last]);y=py;x0=px;}last=px;});runs.push([y,x0,last]);output.push({id:`r${output.length+1}`,runs,label:[Math.round(sumX/indexes.length),Math.round(sumY/indexes.length)],target:closestColor(sumR/indexes.length,sumG/indexes.length,sumB/indexes.length,palette())});}next+=1;}
      regions=output.map(region=>({...region,background:false}));progressiveStarts=new Set(regions[0]?[regions[0].id]:[]);progressiveCandidates=new Set();progressiveSequence=regions.map(region=>region.id);renderRegions();updateDefinition();note(`${regions.length} regions detected.`);
    }
    function backgroundDefinition(){const kind=editor.querySelector("[data-background-kind]").value;return{customizable:editor.querySelector("[data-background-customizable]").checked,default:{kind,value:kind==="color"?editor.querySelector("[data-background-color]").value.toUpperCase():kind==="image"?backgroundImageData:"",fit:editor.querySelector("[data-background-fit]").value,position:editor.querySelector("[data-background-position]").value}};}
    function progressiveDefinition(){const eligible=regions.filter(region=>!region.background).map(region=>region.id),sequence=progressiveSequence.filter(id=>eligible.includes(id));eligible.forEach(id=>{if(!sequence.includes(id))sequence.push(id);});return{enabled:editor.querySelector("[data-progressive-enabled]").checked,rule:editor.querySelector("[data-progressive-rule]").value,starting_region_ids:[...progressiveStarts].filter(id=>eligible.includes(id)),candidate_region_ids:[...progressiveCandidates].filter(id=>eligible.includes(id)),sequence,scale_starting_regions:editor.querySelector("[data-progressive-scale]").checked};}
    function updateDefinition() {
      const colors=palette();
      renderBoundary(false);const lineArt=lineCanvas.toDataURL("image/png");renderBoundary(true);
      const serialized=JSON.stringify({schema:"puzzary.color.v1",mode:editor.querySelector("[data-art-mode]").value,width:lineCanvas.width,height:lineCanvas.height,line_art:lineArt,palette:colors,regions,background:backgroundDefinition(),progressive:progressiveDefinition(),allow_custom:editor.querySelector("[data-custom]").checked,incorrect_feedback:editor.querySelector("[data-feedback]").checked});
      if(serialized.length>900000){note("This result is too complex to save. Increase minimum region size, simplify the outlines, or exclude tiny regions.",true);return;}
      field.value=serialized;
      field.dispatchEvent(new Event("input",{bubbles:true}));
    }
    function renderRegions() {
      const target=editor.querySelector("[data-regions]");target.innerHTML="";const colors=palette();
      regions.forEach((region,index)=>{const row=document.createElement("label");row.className=`color-editor-region ${region.background?"is-background":""}`;const order=Math.max(1,progressiveSequence.indexOf(region.id)+1);row.innerHTML=`<input type="checkbox" data-select-region="${region.id}"><span>Region ${index+1}<small>${region.background?"Background":"Fillable"} · ${region.runs.reduce((n,run)=>n+run[2]-run[1]+1,0)} px</small></span><label title="Background"><input type="checkbox" data-background-region="${region.id}" ${region.background?"checked":""}> BG</label><label title="Progressive start"><input type="checkbox" data-start-region="${region.id}" ${progressiveStarts.has(region.id)?"checked":""} ${region.background?"disabled":""}> Start</label><label title="Multiplayer start candidate"><input type="checkbox" data-candidate-region="${region.id}" ${progressiveCandidates.has(region.id)?"checked":""} ${region.background?"disabled":""}> Candidate</label><label>Order <input type="number" min="1" max="${regions.length}" value="${order}" data-sequence-region="${region.id}" ${region.background?"disabled":""}></label><select data-target-region="${region.id}" ${region.background?"disabled":""}>${colors.map(item=>`<option value="${item.color}" ${item.color===region.target?"selected":""}>${item.label}</option>`).join("")}</select>`;target.appendChild(row);});
      target.querySelectorAll("[data-target-region]").forEach(select=>select.addEventListener("change",()=>{region(select.dataset.targetRegion).target=select.value;updateDefinition();}));
      target.querySelectorAll("[data-background-region]").forEach(input=>input.addEventListener("change",()=>{const item=region(input.dataset.backgroundRegion);item.background=input.checked;if(item.background){progressiveStarts.delete(item.id);progressiveCandidates.delete(item.id);}renderRegions();renderBoundary();updateDefinition();}));
      target.querySelectorAll("[data-start-region]").forEach(input=>input.addEventListener("change",()=>{input.checked?progressiveStarts.add(input.dataset.startRegion):progressiveStarts.delete(input.dataset.startRegion);updateDefinition();}));
      target.querySelectorAll("[data-candidate-region]").forEach(input=>input.addEventListener("change",()=>{input.checked?progressiveCandidates.add(input.dataset.candidateRegion):progressiveCandidates.delete(input.dataset.candidateRegion);updateDefinition();}));
      target.querySelectorAll("[data-sequence-region]").forEach(input=>input.addEventListener("change",()=>{const values=[...target.querySelectorAll("[data-sequence-region]")].sort((a,b)=>Number(a.value)-Number(b.value));progressiveSequence=values.map(item=>item.dataset.sequenceRegion);renderRegions();updateDefinition();}));
      renderBoundary();
    }
    const region = id => regions.find(item=>item.id===id);
    const selected = () => [...editor.querySelectorAll("[data-select-region]:checked")].map(input=>input.dataset.selectRegion);
    function split(axis) {const ids=selected();if(ids.length!==1)return note("Select exactly one region to split.",true);const item=region(ids[0]),cut=item.label[axis],parts=[[],[]];item.runs.forEach(([y,a,b])=>{if(axis===0){if(a<cut)parts[0].push([y,a,Math.min(b,cut-1)]);if(b>=cut)parts[1].push([y,Math.max(a,cut),b]);}else parts[y<cut?0:1].push([y,a,b]);});if(parts.some(part=>!part.length))return note("That region cannot be split at its label point.",true);const wasStart=progressiveStarts.delete(item.id),wasCandidate=progressiveCandidates.delete(item.id),position=Math.max(0,progressiveSequence.indexOf(item.id));progressiveSequence=progressiveSequence.filter(id=>id!==item.id);regions=regions.filter(r=>r!==item);const created=parts.map((runs,i)=>({...item,id:`${item.id}_${i+1}`,runs,label:labelFor(runs)}));regions.push(...created);progressiveSequence.splice(position,0,...created.map(part=>part.id));if(wasStart)created.forEach(part=>progressiveStarts.add(part.id));if(wasCandidate)created.forEach(part=>progressiveCandidates.add(part.id));renderRegions();updateDefinition();}
    function labelFor(runs){let count=0,sx=0,sy=0;runs.forEach(([y,a,b])=>{const n=b-a+1;count+=n;sx+=(a+b)*n/2;sy+=y*n;});return[Math.round(sx/count),Math.round(sy/count)];}

    async function importArtwork() {
      const file = editor.querySelector("[data-art-file]").files[0];
      if (!file) return note("Choose an artwork file first.", true);
      const formData = new FormData();
      formData.append("upload", file);
      formData.append("page", editor.querySelector("[data-pdf-page]").value);
      note("Validating artwork...");
      try {
        const response = await fetch("/api/color/editor-import", {method: "POST", body: formData});
        const result = await response.json();
        if (!response.ok) throw new Error(result.detail || "Import failed");
        sourceImage = new Image();
        sourceImage.onload = () => {
          const scale = Math.min(1, 600 / sourceImage.naturalWidth, 600 / sourceImage.naturalHeight);
          const w = Math.max(16, Math.round(sourceImage.naturalWidth * scale));
          const h = Math.max(16, Math.round(sourceImage.naturalHeight * scale));
          [originalCanvas, lineCanvas].forEach((canvas) => { canvas.width = w; canvas.height = h; });
          originalContext.clearRect(0, 0, w, h);
          originalContext.drawImage(sourceImage, 0, 0, w, h);
          sourceData = originalContext.getImageData(0, 0, w, h);
          editor.querySelector("[data-process]").disabled = false;
          processArtwork();
        };
        sourceImage.onerror = () => note("The validated artwork could not be decoded by this browser.", true);
        sourceImage.src = result.data_url;
      } catch (error) {
        note(error.message, true);
      }
    }
    editor.querySelector("[data-art-file]").addEventListener("change", importArtwork);
    editor.querySelector("[data-import]").addEventListener("click", importArtwork);
    function processArtwork(){const w=originalCanvas.width,h=originalCanvas.height,data=sourceData.data,sensitivity=Number(editor.querySelector("[data-sensitivity]").value),method=editor.querySelector("[data-conversion]").value;boundary=new Uint8Array(w*h);boundaryUndo=[];boundaryRedo=[];const luminance=i=>.299*data[i*4]+.587*data[i*4+1]+.114*data[i*4+2];for(let y=0;y<h;y+=1)for(let x=0;x<w;x+=1){const i=y*w+x;if(method==="line")boundary[i]=luminance(i)<sensitivity*2;else{const right=x+1<w?i+1:i,down=y+1<h?i+w:i;const delta=Math.max(Math.abs(data[i*4]-data[right*4])+Math.abs(data[i*4+1]-data[right*4+1])+Math.abs(data[i*4+2]-data[right*4+2]),Math.abs(data[i*4]-data[down*4])+Math.abs(data[i*4+1]-data[down*4+1])+Math.abs(data[i*4+2]-data[down*4+2]));boundary[i]=delta>sensitivity*3||luminance(i)<35;}}const thickness=Number(editor.querySelector("[data-thickness]").value);for(let pass=1;pass<thickness;pass+=1){const copy=boundary.slice();for(let i=0;i<copy.length;i+=1)if(copy[i])for(const n of [i-1,i+1,i-w,i+w])if(n>=0&&n<boundary.length)boundary[n]=1;}encloseOuterEdge();renderBoundary();detect();editor.querySelector("[data-redetect]").disabled=false;editor.querySelector("[data-reprocess]").disabled=false;}
    editor.querySelector("[data-process]").addEventListener("click",processArtwork);
    editor.querySelector("[data-reprocess]").addEventListener("click",processArtwork);
    editor.querySelector("[data-redetect]").addEventListener("click",detect);
    lineCanvas.addEventListener("pointerdown",event=>{if(editor.querySelector("[data-outline-tool]").value==="none"||!boundary)return;boundaryUndo.push(boundary.slice());boundaryRedo=[];drawing=true;lineCanvas.setPointerCapture(event.pointerId);editOutline(event);});lineCanvas.addEventListener("pointermove",event=>{if(drawing)editOutline(event);});lineCanvas.addEventListener("pointerup",()=>{drawing=false;renderBoundary();});
    function editOutline(event){const box=lineCanvas.getBoundingClientRect(),x=Math.floor((event.clientX-box.left)*lineCanvas.width/box.width),y=Math.floor((event.clientY-box.top)*lineCanvas.height/box.height),value=editor.querySelector("[data-outline-tool]").value==="draw"?1:0;for(let dy=-2;dy<=2;dy+=1)for(let dx=-2;dx<=2;dx+=1){const px=x+dx,py=y+dy;if(px>=0&&py>=0&&px<lineCanvas.width&&py<lineCanvas.height)boundary[py*lineCanvas.width+px]=value;}renderBoundary();}
    editor.querySelector("[data-outline-undo]").addEventListener("click",()=>{if(!boundaryUndo.length)return;boundaryRedo.push(boundary.slice());boundary=boundaryUndo.pop();renderBoundary();});
    editor.querySelector("[data-outline-redo]").addEventListener("click",()=>{if(!boundaryRedo.length)return;boundaryUndo.push(boundary.slice());boundary=boundaryRedo.pop();renderBoundary();});
    editor.querySelector("[data-remove]").addEventListener("click",()=>{const ids=new Set(selected());regions=regions.filter(item=>!ids.has(item.id));ids.forEach(id=>{progressiveStarts.delete(id);progressiveCandidates.delete(id);});progressiveSequence=progressiveSequence.filter(id=>!ids.has(id));renderRegions();updateDefinition();});
    editor.querySelector("[data-merge]").addEventListener("click",()=>{const ids=new Set(selected());if(ids.size<2)return note("Select at least two regions to merge.",true);const items=regions.filter(item=>ids.has(item.id)),runs=items.flatMap(item=>item.runs),merged={id:`r${Date.now()}`,runs,label:labelFor(runs),target:items[0].target,background:items.every(item=>item.background)};const wasStart=items.some(item=>progressiveStarts.has(item.id)),wasCandidate=items.some(item=>progressiveCandidates.has(item.id));regions=regions.filter(item=>!ids.has(item.id));ids.forEach(id=>{progressiveStarts.delete(id);progressiveCandidates.delete(id);});progressiveSequence=progressiveSequence.filter(id=>!ids.has(id));regions.push(merged);progressiveSequence.push(merged.id);if(wasStart&&!merged.background)progressiveStarts.add(merged.id);if(wasCandidate&&!merged.background)progressiveCandidates.add(merged.id);renderRegions();updateDefinition();});
    editor.querySelector("[data-background-selected]").addEventListener("click",()=>{const ids=new Set(selected());regions.forEach(item=>{if(ids.has(item.id)){item.background=true;progressiveStarts.delete(item.id);progressiveCandidates.delete(item.id);}});renderRegions();updateDefinition();});
    editor.querySelector("[data-foreground-selected]").addEventListener("click",()=>{const ids=new Set(selected());regions.forEach(item=>{if(ids.has(item.id))item.background=false;});renderRegions();updateDefinition();});
    editor.querySelector("[data-split-x]").addEventListener("click",()=>split(0));editor.querySelector("[data-split-y]").addEventListener("click",()=>split(1));
    ["[data-art-mode]","[data-custom]","[data-feedback]","[data-background-customizable]","[data-background-kind]","[data-background-color]","[data-background-fit]","[data-background-position]","[data-progressive-enabled]","[data-progressive-rule]","[data-progressive-scale]"].forEach(selector=>editor.querySelector(selector).addEventListener("change",()=>{if(regions.length)updateDefinition();}));
    editor.querySelector("[data-background-image]").addEventListener("change",event=>{const file=event.target.files[0];if(!file)return;if(!["image/png","image/jpeg","image/webp"].includes(file.type)||file.size>512000)return note("Use a PNG, JPEG, or WebP default background no larger than 500 KB.",true);const reader=new FileReader();reader.onload=()=>{backgroundImageData=String(reader.result||"");editor.querySelector("[data-background-kind]").value="image";updateDefinition();note("Default background image added.");};reader.onerror=()=>note("The default background image could not be read.",true);reader.readAsDataURL(file);});
    editor.querySelector("[data-palette]").addEventListener("change",()=>{if(regions.length){renderRegions();updateDefinition();}});
    function hydrateDefinition(){
      if(!field.value.trim())return;
      let definition;try{definition=JSON.parse(field.value);}catch(_error){return;}
      if(definition?.schema!=="puzzary.color.v1"||!definition.line_art)return;
      regions=(definition.regions||[]).map(region=>({...region,background:Boolean(region.background)}));
      editor.querySelector("[data-art-mode]").value=definition.mode||"free";editor.querySelector("[data-custom]").checked=Boolean(definition.allow_custom);editor.querySelector("[data-feedback]").checked=definition.incorrect_feedback!==false;
      editor.querySelector("[data-palette]").value=(definition.palette||[]).map(item=>`${item.color} ${item.label||item.color}`).join("\n")||DEFAULT_PALETTE;
      const background=definition.background||{},backgroundDefault=background.default||{};editor.querySelector("[data-background-customizable]").checked=Boolean(background.customizable);editor.querySelector("[data-background-kind]").value=backgroundDefault.kind||"none";if(/^#[0-9A-F]{6}$/i.test(backgroundDefault.value||""))editor.querySelector("[data-background-color]").value=backgroundDefault.value;editor.querySelector("[data-background-fit]").value=backgroundDefault.fit||"cover";editor.querySelector("[data-background-position]").value=backgroundDefault.position||"center";backgroundImageData=backgroundDefault.kind==="image"?backgroundDefault.value||"":"";
      const progressive=definition.progressive||{};editor.querySelector("[data-progressive-enabled]").checked=Boolean(progressive.enabled);editor.querySelector("[data-progressive-rule]").value=progressive.rule||"adjacent";editor.querySelector("[data-progressive-scale]").checked=Boolean(progressive.scale_starting_regions);progressiveStarts=new Set(progressive.starting_region_ids||[]);progressiveCandidates=new Set(progressive.candidate_region_ids||[]);progressiveSequence=[...(progressive.sequence||regions.filter(region=>!region.background).map(region=>region.id))];
      sourceImage=new Image();sourceImage.onload=()=>{const w=Number(definition.width),h=Number(definition.height);[originalCanvas,lineCanvas].forEach(canvas=>{canvas.width=w;canvas.height=h;});originalContext.fillStyle="#fff";originalContext.fillRect(0,0,w,h);originalContext.drawImage(sourceImage,0,0,w,h);sourceData=originalContext.getImageData(0,0,w,h);lineContext.drawImage(sourceImage,0,0,w,h);const pixels=lineContext.getImageData(0,0,w,h).data;boundary=new Uint8Array(w*h);for(let index=0;index<boundary.length;index+=1){const offset=index*4,luma=.299*pixels[offset]+.587*pixels[offset+1]+.114*pixels[offset+2];boundary[index]=pixels[offset+3]>20&&luma<180?1:0;}renderBoundary();renderRegions();editor.querySelector("[data-process]").disabled=false;editor.querySelector("[data-redetect]").disabled=false;editor.querySelector("[data-reprocess]").disabled=false;note(`${regions.length} saved regions loaded. Background and reveal settings are ready to edit.`);};sourceImage.onerror=()=>note("The saved line art could not be loaded in the editor.",true);sourceImage.src=definition.line_art;
    }
    hydrateDefinition();
  }

  const observer = new MutationObserver(start); observer.observe(document.documentElement,{childList:true,subtree:true});
  document.addEventListener("DOMContentLoaded",start); start();
})();
