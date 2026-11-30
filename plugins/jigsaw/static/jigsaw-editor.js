(() => {
  function editorTarget() {
    for (const form of document.querySelectorAll("form[data-generation-form], form[data-manual-form]")) {
      const manual = form.hasAttribute("data-manual-form");
      const type = form.querySelector(manual ? "[data-manual-puzzle-type]" : "[data-puzzle-type]");
      const field = form.querySelector(manual ? '[name="manual_image_data"]' : '[name="gen_image_data"]');
      if (type?.value === "jigsaw" && field && !field.dataset.jigsawEnhanced) return {field,manual};
    }
    return null;
  }

  function start() {
    const target=editorTarget();
    if (!target) return;
    const {field,manual}=target;
    field.dataset.jigsawEnhanced="true";field.dataset.summarySkip="true";
    const editor=document.createElement("section");
    editor.className="panel jigsaw-editor";
    editor.innerHTML=`
      <style>.jigsaw-editor{display:grid;gap:.8rem;margin:1rem 0}.jigsaw-editor-grid{display:grid;grid-template-columns:minmax(220px,1fr) minmax(220px,2fr);gap:1rem;align-items:start}.jigsaw-editor-preview{display:block;width:100%;max-height:360px;object-fit:contain;border:1px solid var(--border);background:var(--surface-muted)}.jigsaw-editor-advanced{margin-top:.6rem}.jigsaw-editor .notice{margin:0}@media(max-width:650px){.jigsaw-editor-grid{grid-template-columns:1fr}}</style>
      <h3>Jigsaw Image</h3>
      <p class="muted">Choose the image players will rebuild. Puzzary resizes large raster images and removes their metadata before saving.</p>
      <div class="jigsaw-editor-grid"><div><label>Image file<input type="file" accept="image/png,image/jpeg,image/webp,image/svg+xml" data-jigsaw-file ${manual ? "" : "required"}></label><p class="notice is-hidden" data-jigsaw-message role="status"></p></div><img class="jigsaw-editor-preview" data-jigsaw-preview alt="Selected jigsaw preview" hidden></div>`;
    const label=field.closest("label");label.before(editor);
    const details=document.createElement("details");details.className="jigsaw-editor-advanced";details.innerHTML="<summary>Advanced embedded image data</summary>";details.append(label);editor.after(details);
    const input=editor.querySelector("[data-jigsaw-file]");
    const preview=editor.querySelector("[data-jigsaw-preview]");
    const message=editor.querySelector("[data-jigsaw-message]");
    function note(text,danger=false){message.textContent=text;message.classList.remove("is-hidden");message.classList.toggle("danger",danger);}
    function update(dataUrl){
      if(dataUrl.length>8*1024*1024)return note("The processed image is still larger than 8 MB. Choose a smaller image.",true);
      field.value=dataUrl;field.dispatchEvent(new Event("input",{bubbles:true}));preview.src=dataUrl;preview.hidden=false;note("Image ready for the jigsaw.");
    }
    input.addEventListener("change",()=>{
      const file=input.files[0];if(!file)return;
      if(file.size>15*1024*1024)return note("Choose an image no larger than 15 MB.",true);
      const reader=new FileReader();
      reader.onerror=()=>note("The image could not be read.",true);
      reader.onload=()=>{
        const source=String(reader.result||"");
        if(file.type==="image/svg+xml"){update(source);return;}
        const image=new Image();
        image.onerror=()=>note("The selected file is not a supported image.",true);
        image.onload=()=>{
          const scale=Math.min(1,1600/image.naturalWidth,1600/image.naturalHeight);
          const canvas=document.createElement("canvas");canvas.width=Math.max(16,Math.round(image.naturalWidth*scale));canvas.height=Math.max(16,Math.round(image.naturalHeight*scale));
          const context=canvas.getContext("2d");context.fillStyle="#fff";context.fillRect(0,0,canvas.width,canvas.height);context.drawImage(image,0,0,canvas.width,canvas.height);
          let result=canvas.toDataURL("image/webp",.88);if(!result.startsWith("data:image/webp"))result=canvas.toDataURL("image/jpeg",.9);update(result);
        };
        image.src=source;
      };
      reader.readAsDataURL(file);
    });
    if(field.value){preview.src=field.value;preview.hidden=false;}
  }

  const observer=new MutationObserver(start);observer.observe(document.documentElement,{childList:true,subtree:true});
  document.addEventListener("DOMContentLoaded",start);start();
})();
