"use strict";
const $ = id => document.getElementById(id);
const key = document.querySelector('meta[name="studio-key"]').content;
const assetNames = new Map();
let project, projectId=null, selected=0, position=0, playing=false, playFrame=0, startClock=0, startPosition=0, activeJob=null, dirty=false, modalMode="prompt";
let previewVoice=null, previewSfx=null, toastTimer=null;
const defaults = {name:"Untitled episode",series:"PiscartSynergy Comics",episode:"01",premise:"",characters:"",preset:"standard",music:"",music_volume:.16,music_loop:true,duck:true};
const makeScene=(name="New scene",duration=6)=>({name,duration,image:"",voice:"",voice_volume:1,voice_offset:0,sfx:"",sfx_volume:.45,sfx_offset:0,motion:"push",framing:"cover",fade:true,card:"",prompt:"",cues:[]});
const total = ()=> project.scenes.reduce((a,s)=>a+Number(s.duration||0),0);
const mm = n=> String(Math.floor(n/60)).padStart(2,"0")+":"+String(Math.floor(n%60)).padStart(2,"0");
const scene = ()=>project.scenes[selected];
const element = (tag, cls, text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e};
const refURL=ref=>"/"+ref.split("/").map(encodeURIComponent).join("/");
function message(text,error=false){$("toast").textContent=text;$("toast").classList.toggle("error",error);$("toast").hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$("toast").hidden=true,4300)}
async function api(url,body,method="POST"){
  const options=body===undefined?{}:{method,headers:{"Content-Type":"application/json","X-Studio-Key":key},body:JSON.stringify(body)};
  const r=await fetch(url,options);const obj=await r.json();if(!r.ok)throw new Error(obj.error||"Request failed.");return obj;
}
function changed(){dirty=true;$("saveState").textContent="Unsaved changes";updateTotals()}
function confirmLeave(){return !dirty||confirm("Unsaved changes will be lost. Continue?")}
function normalizeDraft(data){
  if(!data||!Array.isArray(data.scenes)||!data.scenes.length||data.scenes.length>60)throw new Error("JSON needs 1–60 scenes.");
  const p={...defaults,...data};
  p.scenes=data.scenes.map((s,i)=>{
    if(!s||typeof s!=="object")throw new Error("Invalid scene.");
    const d=Math.round(Number(s.duration));if(!Number.isFinite(d)||d<1||d>180)throw new Error("Scene "+(i+1)+" duration must be 1–180 seconds.");
    return {...makeScene("Scene "+(i+1),d),...s,duration:d,cues:Array.isArray(s.cues)?s.cues.map(c=>({start:Number(c.start),end:Number(c.end),speaker:String(c.speaker||""),text:String(c.text||"")})):[]};
  });return p;
}
function loadProject(data,id=null,markDirty=false){
  stopPlayback();project=normalizeDraft(data);projectId=id;selected=0;position=0;dirty=markDirty;$("saveState").textContent=markDirty?"Unsaved changes":id?"Saved locally":"Not saved";
  $("resultVideo").pause();$("resultVideo").hidden=true;$("artFrame").hidden=false;
  renderAll();
}
function bind(id,field,event="input",transform=v=>v){
  $(id).addEventListener(event,e=>{project[field]=transform(e.target.type==="checkbox"?e.target.checked:e.target.value);changed();if(["name","series","episode"].includes(field))updatePreview()});
}
function bindScene(id,field,event="input",transform=v=>v){
  $(id).addEventListener(event,e=>{scene()[field]=transform(e.target.type==="checkbox"?e.target.checked:e.target.value);changed();if(field==="duration"){position=Math.min(position,scene().duration||1);renderTimeline();}if(field==="name")renderTimeline();updatePreview()});
}
function setV(id,v){$(id).value=v??""}
function renderAll(){
  for(const id of ["name","series","episode","premise","characters","preset"])setV(id,project[id]);
  setV("musicVolume",project.music_volume);$("musicPercent").textContent=Math.round(project.music_volume*100)+"%";$("musicLoop").checked=project.music_loop;$("duck").checked=project.duck;
  assetControl("musicUpload",project.music,"audio",ref=>{project.music=ref;changed();renderAll()});
  renderScene();renderTimeline();updateTotals();
}
function updateTotals(){
  if(!project)return;
  let t=total();$("totalTime").textContent=mm(t);$("totalTime").style.color=t>0?"#81d7ac":"#ee8585";
  $("workspaceName").textContent=project.name||"Untitled episode";
  $("timelineStatus").textContent=t>0?"Timeline ready · "+project.scenes.length+" scene"+(project.scenes.length===1?"":"s")+" ("+mm(t)+")":"Add scenes to begin.";
  $("renderBtn").disabled=!!activeJob||t<=0;$("previewBtn").disabled=!!activeJob||t<=0;
}
function renderScene(){
  const s=scene();$("sceneNumber").textContent=String(selected+1).padStart(2,"0");
  for(const [id,field] of Object.entries({sceneName:"name",duration:"duration",motion:"motion",framing:"framing",card:"card",imagePrompt:"prompt",voiceOffset:"voice_offset",voiceVolume:"voice_volume",sfxOffset:"sfx_offset",sfxVolume:"sfx_volume"}))setV(id,s[field]);
  $("fade").checked=s.fade;assetControl("imageUpload",s.image,"image",ref=>{s.image=ref;changed();renderScene();renderTimeline()});
  assetControl("voiceUpload",s.voice,"audio",ref=>{s.voice=ref;changed();renderScene()});
  assetControl("sfxUpload",s.sfx,"audio",ref=>{s.sfx=ref;changed();renderScene()});
  renderCues();updatePreview();
}
function renderTimeline(){
  const list=$("sceneList"),bar=$("timelineBar");list.replaceChildren();bar.replaceChildren();
  project.scenes.forEach((s,i)=>{
    const t=element("button","scene-tile"+(selected===i?" active":""));t.type="button";t.title=s.name+" · "+s.duration+" sec";
    const thumb=element("div","scene-thumb");if(s.image){const im=element("img");im.src=refURL(s.image);im.alt=s.name;thumb.append(im)}else{thumb.append(element("span","",s.card?"TEXT CARD":"ADD IMAGE"))}
    thumb.append(element("span","scene-time",s.duration+"s"));t.append(thumb);
    const l=element("div","scene-label");l.append(element("span","",String(i+1).padStart(2,"0")+"."),document.createTextNode(s.name));t.append(l);
    t.addEventListener("click",()=>selectScene(i));list.append(t);
    const b=element("div",selected===i?"active":"");b.style.flex=String(s.duration||1);b.title=s.name+" "+s.duration+"s";b.addEventListener("click",()=>selectScene(i));bar.append(b)
  });
}
function selectScene(i){
  stopPlayback();selected=Math.min(Math.max(i,0),project.scenes.length-1);position=0;$("resultVideo").pause();$("resultVideo").hidden=true;$("artFrame").hidden=false;renderScene();renderTimeline()
}
function updatePreview(){
  if(!project)return;
  const s=scene(),d=Math.max(1,Number(s.duration||1));position=Math.max(0,Math.min(position,d));
  $("scrub").max=d;$("scrub").value=position;$("scrubTime").textContent=mm(position)+" / "+mm(d);
  const img=$("artImage");if(s.image){const src=refURL(s.image);if(img.getAttribute("src")!==src)img.src=src;img.hidden=false;$("emptyArt").hidden=true}else{img.hidden=true;img.removeAttribute("src");$("emptyArt").hidden=!!s.card}
  img.style.objectFit=s.framing==="contain"?"contain":"cover";let zoom=1,x=0,y=0,p=position/d;
  if(s.framing!=="contain"){
    if(s.motion==="push")zoom=1+.18*p;
    else if(s.motion==="pull")zoom=1.18-.18*p;
    else if(s.motion==="left"){zoom=1.14;x=(p-.5)*12}
    else if(s.motion==="right"){zoom=1.14;x=(.5-p)*12}
    else if(s.motion==="up"){zoom=1.14;y=(p-.5)*12}
  }
  img.style.transform="scale("+zoom+") translate("+x/zoom+"%, "+y/zoom+"%)";
  let opacity=1;
  if(s.fade){const fade=Math.min(.35,d/4);if(position<fade)opacity=position/fade;else if(position>d-fade)opacity=Math.max(0,(d-position)/fade);}
  img.style.opacity=String(opacity);
  $("frameHeader").textContent=[project.series,project.episode?"EP "+project.episode:""].filter(Boolean).join(" • ").toUpperCase();
  $("frameCard").textContent=s.card;$("frameCard").hidden=!s.card||(s.image&&position>=6);
  const cue=s.cues.find(c=>position>=c.start&&position<c.end);
  $("frameCaption").hidden=!cue;if(cue){$("frameSpeaker").textContent=cue.speaker;$("frameText").textContent=cue.text}
  $("previewMeta").textContent="VERTICAL · "+s.duration+"s · "+s.motion.toUpperCase();
}
function assetControl(id,ref,kind,onSet){
  const el=$(id);el.replaceChildren();
  const row=element("div","asset-row");const title=element("span","filename",ref?(assetNames.get(ref)||ref.split("/").pop()):kind==="image"?"No artwork selected":"No audio selected");title.title=title.textContent;row.append(title);
  const inp=element("input");inp.type="file";inp.accept=kind==="image"?".png,.jpg,.jpeg,.webp":".mp3,.wav,.m4a,.aac,.ogg,.flac";
  const choose=element("button","secondary",ref?"Replace":"Upload");choose.addEventListener("click",()=>inp.click());row.append(choose);el.append(row,inp);
  if(ref){const clear=element("button","ghost","✕");clear.title="Remove asset";clear.addEventListener("click",()=>onSet(""));row.append(clear);if(kind==="audio"){const a=element("audio");a.controls=true;a.preload="none";a.src=refURL(ref);el.append(a)}}
  inp.addEventListener("change",async()=>{
    const f=inp.files[0];if(!f)return;choose.disabled=true;choose.textContent="Uploading…";
    try{const r=await fetch("/api/upload?kind="+kind+"&name="+encodeURIComponent(f.name),{method:"POST",headers:{"X-Studio-Key":key,"Content-Type":"application/octet-stream"},body:f});const obj=await r.json();if(!r.ok)throw new Error(obj.error);assetNames.set(obj.ref,obj.name);onSet(obj.ref);message("Imported "+obj.name)}
    catch(e){message(e.message,true);choose.disabled=false;choose.textContent="Upload"}
  });
}
function renderCues(){
  const list=$("cueList");list.replaceChildren();const s=scene();
  s.cues.forEach((cue,i)=>{
    const box=element("div","cue"),top=element("div","cue-top"),sp=element("input");sp.placeholder="Speaker / narrator";sp.value=cue.speaker;sp.setAttribute("aria-label","Speaker");
    sp.addEventListener("input",()=>{cue.speaker=sp.value;changed();updatePreview()});const remove=element("button","danger","×");remove.title="Remove caption";remove.addEventListener("click",()=>{s.cues.splice(i,1);changed();renderCues();updatePreview()});top.append(sp,remove);box.append(top);
    const times=element("div","form-row");for(const field of ["start","end"]){const lab=element("label","",field==="start"?"Start (s)":"End (s)"),input=element("input");input.type="number";input.min="0";input.max=s.duration;input.step=".1";input.value=cue[field];input.addEventListener("input",()=>{cue[field]=Number(input.value);changed();updatePreview()});lab.append(input);times.append(lab)}box.append(times);
    const text=element("textarea");text.rows=2;text.placeholder="Caption dialogue";text.value=cue.text;text.addEventListener("input",()=>{cue.text=text.value;changed();updatePreview()});box.append(text);list.append(box)
  });
  if(!s.cues.length)list.append(element("div","helper","No captions yet. Add a timed cue."));
}
function stopPlayback(){
  playing=false;cancelAnimationFrame(playFrame);$("playBtn").textContent="▶";
  for(const a of [previewVoice,previewSfx])if(a)a.pause();previewVoice=previewSfx=null;
  $("artImage").style.opacity="1";
}
function playSceneFromCurrent(){
  for(const a of [previewVoice,previewSfx])if(a)a.pause();previewVoice=previewSfx=null;
  const s=scene();if(position>=s.duration)position=0;startPosition=position;startClock=performance.now();
  const tracks=[["voice","voice_offset","voice_volume"],["sfx","sfx_offset","sfx_volume"]];
  const nodes=tracks.map(([name,offset,volume])=>{
    if(!s[name])return null;const a=new Audio(refURL(s[name]));a.volume=Math.min(1,Number(s[volume]));return {a,offset:s[offset],started:false}
  });previewVoice=nodes[0]?.a;previewSfx=nodes[1]?.a;
  const tick=now=>{
    if(!playing)return;position=Math.min(s.duration,startPosition+(now-startClock)/1000);updatePreview();
    for(const n of nodes){if(n&&!n.started&&position>=n.offset){n.started=true;n.a.currentTime=Math.max(0,position-n.offset);n.a.play().catch(()=>{})}}
    if(position>=s.duration){
      if(selected<project.scenes.length-1){
        selected+=1;position=0;renderScene();renderTimeline();playSceneFromCurrent();return;
      }
      stopPlayback();return;
    }
    playFrame=requestAnimationFrame(tick);
  };playFrame=requestAnimationFrame(tick);
}
function startPlayback(){
  if(playing){stopPlayback();return}
  $("resultVideo").pause();$("resultVideo").hidden=true;$("artFrame").hidden=false;
  if(selected>=project.scenes.length-1&&position>=scene().duration){selected=0;position=0;renderScene();renderTimeline()}
  playing=true;$("playBtn").textContent="Ⅱ";playSceneFromCurrent();
}
async function updateSaved(){
  try{const list=await api("/api/projects");const select=$("savedProjects");select.replaceChildren(new Option("Select a project",""));for(const p of list)select.append(new Option(p.name+(p.episode?" (EP "+p.episode+")":""),p.id));select.value=projectId||""}catch(e){message(e.message,true)}
}
function aiPrompt(){
  return "You are a cinematic 3D motion-comic screenwriter. Write a continuous, family-friendly motion-comic episode.\nSERIES: "+project.series+"\nEPISODE: "+project.episode+" – "+project.name+"\nPREMISE: "+(project.premise||"Develop a compelling original mystery with a clear hook and cliffhanger.")+"\nCHARACTER CONSISTENCY: "+(project.characters||"Describe and maintain distinct characters, clothing and visual identity.")+"\nReturn ONLY valid JSON: an object with a scenes array (2–12 scenes). Every scene must match this schema: {\n  \"name\": \"Scene description\", \"duration\": 8, \"motion\": \"push\", \"prompt\": \"Detailed 9:16 cinematic still-image prompt; no text\", \"card\": \"\", \"cues\": [{\"start\": 1, \"end\": 7, \"speaker\": \"Narrator\", \"text\": \"Exact spoken line\"}]\n}\nAllowed motion: push, pull, left, right, up, still. All cue times are relative to the scene; they must be non-overlapping with end <= duration. Keep each spoken line short enough to be heard naturally. Include visual actions, dialogue, humor, suspense and image prompts with consistent character descriptions. Do not include any asset paths or invented audio files.";
}
function showModal(mode,title,help,value){modalMode=mode;$("modalTitle").textContent=title;$("modalHelp").textContent=help;$("modalText").value=value;$("modalApply").textContent=mode==="prompt"?"Copy prompt":"Import scenes";$("modal").showModal()}
async function copy(text){try{await navigator.clipboard.writeText(text);message("Copied to clipboard.")}catch{message("Clipboard unavailable. Select and copy the text manually.",true)}}
function downloadJSON(){const blob=new Blob([JSON.stringify(project,null,2)],{type:"application/json"});const url=URL.createObjectURL(blob);const a=element("a");a.href=url;a.download=(project.name.replace(/[^a-z0-9]+/gi,"_")||"project")+".json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
function validateLocal(preview){
  if(total()<=0)throw new Error("Add at least one scene before exporting.");
  let remaining=12;
  project.scenes.forEach((s,i)=>{
    if(preview&&remaining<=0)return;
    remaining-=s.duration;
    if(!Number.isInteger(s.duration)||s.duration<1)throw new Error("Scene "+(i+1)+": enter a positive whole-second duration.");
    if(!s.image&&!s.card)throw new Error("Scene "+(i+1)+": add artwork or a text card.");
    let previous=0;for(const c of [...s.cues].sort((a,b)=>a.start-b.start)){if(!c.text||c.start<previous||c.end<=c.start||c.end>s.duration)throw new Error("Scene "+(i+1)+": check caption timing and text.");previous=c.end}
  });
}
async function beginExport(preview){
  try{
    stopPlayback();validateLocal(preview);const r=await api("/api/render",{project,preview});activeJob=r.id;updateTotals();$("jobBar").hidden=false;$("jobLabel").textContent=preview?"Rendering preview":"Rendering full episode";$("jobMessage").textContent="Starting rendering engine…";$("jobProgress").style.width="0%";$("cancelBtn").hidden=false;$("downloadBtn").hidden=true;$("closeJobBtn").hidden=true;
    pollJob(r.id,preview)
  }catch(e){message(e.message,true)}
}
async function pollJob(id,preview){
  try{
    const job=await api("/api/job/"+id);$("jobMessage").textContent=job.message;$("jobProgress").style.width=job.progress+"%";
    if(job.state==="running"||job.state==="queued"){setTimeout(()=>pollJob(id,preview),1000);return}
    activeJob=null;updateTotals();$("cancelBtn").hidden=true;$("closeJobBtn").hidden=false;
    if(job.state==="done"){
      $("jobLabel").textContent=preview?"Preview ready":"Full episode ready";$("downloadBtn").hidden=false;const filename=((project.name.replace(/[^a-z0-9]+/gi,"_")||"Episode").slice(0,75))+(preview?"_preview":"")+".mp4";$("downloadBtn").href=job.file+"?download=1&name="+encodeURIComponent(filename);$("downloadBtn").download=filename;
      $("artFrame").hidden=true;const v=$("resultVideo");v.src=job.file;v.hidden=false;v.load();message("Video export completed.")
    }else{$("jobLabel").textContent=job.state==="error"?"Export failed":"Export cancelled";if(job.state==="error")message(job.message,true)}
  }catch(e){activeJob=null;updateTotals();message("Could not get export status: "+e.message,true)}
}
async function init(){
  try{const status=await api("/api/status");$("engineStatus").textContent=status.ffmpeg?"● Engine ready":"● FFmpeg missing";$("engineStatus").classList.toggle("bad",!status.ffmpeg);
    loadProject(await api("/api/new"));updateSaved()
  }catch(e){message(e.message,true);loadProject({scenes:[makeScene("Scene 1",6),makeScene("Scene 2",6)]})}
}
for(const id of ["series","name","episode","premise","characters"])bind(id,id);
bind("preset","preset","change");bind("musicLoop","music_loop","change");bind("duck","duck","change");
$("musicVolume").addEventListener("input",()=>{project.music_volume=Number($("musicVolume").value);$("musicPercent").textContent=Math.round(project.music_volume*100)+"%";changed()});
bindScene("sceneName","name");bindScene("duration","duration","input",Number);bindScene("motion","motion","change");bindScene("framing","framing","change");bindScene("fade","fade","change");bindScene("card","card");bindScene("imagePrompt","prompt");bindScene("voiceOffset","voice_offset","input",Number);bindScene("voiceVolume","voice_volume","input",Number);bindScene("sfxOffset","sfx_offset","input",Number);bindScene("sfxVolume","sfx_volume","input",Number);
$("newBtn").onclick=async()=>{if(confirmLeave()){loadProject(await api("/api/new"));$("savedProjects").value=""}};
$("demoBtn").onclick=async()=>{if(confirmLeave()){loadProject(await api("/api/demo"));$("savedProjects").value=""}};
$("saveBtn").onclick=async()=>{try{const r=await api("/api/save",{id:projectId,project});projectId=r.id;dirty=false;$("saveState").textContent="Saved locally";updateSaved();message("Project saved.")}catch(e){message(e.message,true)}};
$("savedProjects").onchange=async e=>{const id=e.target.value;if(id&&confirmLeave()){try{loadProject(await api("/api/project/"+id),id);e.target.value=id}catch(err){message(err.message,true)}}else e.target.value=projectId||""};
$("addBtn").onclick=()=>{if(project.scenes.length>=60)return message("Maximum 60 scenes.",true);project.scenes.push(makeScene("Scene "+(project.scenes.length+1),6));changed();selectScene(project.scenes.length-1)};
$("duplicateBtn").onclick=()=>{if(project.scenes.length>=60)return message("Maximum 60 scenes.",true);const s=JSON.parse(JSON.stringify(scene()));s.name+=" copy";project.scenes.splice(selected+1,0,s);changed();selectScene(selected+1)};
$("deleteBtn").onclick=()=>{if(project.scenes.length===1)return message("Keep at least one scene.",true);if(confirm("Delete the selected scene?")){project.scenes.splice(selected,1);changed();selectScene(Math.min(selected,project.scenes.length-1))}};
function move(delta){let i=selected+delta;if(i<0||i>=project.scenes.length)return;[project.scenes[selected],project.scenes[i]]=[project.scenes[i],project.scenes[selected]];changed();selectScene(i)}
$("upBtn").onclick=()=>move(-1);$("downBtn").onclick=()=>move(1);
$("balanceBtn").onclick=()=>{
  const old=total();if(old===180)return message("Timeline is already 180 seconds.");
  if(!confirm("Proportionally adjust every scene and caption time to 180 seconds? Imported audio is not stretched."))return;
  let remaining=180,weight=old;project.scenes.forEach((s,i)=>{const orig=s.duration;const n=i===project.scenes.length-1?remaining:Math.max(1,Math.min(remaining-(project.scenes.length-i-1),Math.round(orig*remaining/weight)));const ratio=n/Math.max(orig,1);s.duration=n;s.cues=s.cues.map(c=>({...c,start:+(c.start*ratio).toFixed(3),end:+(c.end*ratio).toFixed(3)}));s.voice_offset=+(s.voice_offset*ratio).toFixed(3);s.sfx_offset=+(s.sfx_offset*ratio).toFixed(3);remaining-=n;weight-=orig});changed();renderAll();message("Timeline is now 3:00. Review narration and cue alignment.")
};
$("prevBtn").onclick=()=>selectScene(selected-1);$("nextBtn").onclick=()=>selectScene(selected+1);$("playBtn").onclick=startPlayback;
$("scrub").oninput=e=>{stopPlayback();position=Number(e.target.value);$("resultVideo").pause();$("resultVideo").hidden=true;$("artFrame").hidden=false;updatePreview()};
$("addCueBtn").onclick=()=>{const s=scene();const start=s.cues.length?Math.max(...s.cues.map(c=>c.end)):0;if(start>=s.duration)return message("No unused time after the last cue. Adjust existing timing.",true);s.cues.push({start,end:Math.min(s.duration,start+5),speaker:"Narrator",text:""});changed();renderCues();updatePreview()};
$("promptBtn").onclick=()=>showModal("prompt","AI storyboard prompt","Copy this into ChatGPT. Paste the generated JSON using Import AI scene JSON.",aiPrompt());
$("importScriptBtn").onclick=()=>showModal("import","Import AI scene JSON","Paste an object with a scenes array. This replaces the timeline; your series and character notes are retained.","");
$("closeModal").onclick=()=>$("modal").close();
$("modalApply").onclick=()=>{
  if(modalMode==="prompt"){copy($("modalText").value);return}
  try{let raw=$("modalText").value.trim().replace(/^```(?:json)?\s*/i,"").replace(/\s*```$/,"");const data=JSON.parse(raw);const next=normalizeDraft({...project,scenes:data.scenes});if(!confirm("Replace the current scene timeline?"))return;loadProject(next,projectId,true);$("modal").close();message("Scene plan imported. Add the artwork and voice clips.");}catch(e){message(e.message,true)}
};
$("copyImagePrompt").onclick=()=>copy(scene().prompt);
$("genImageBtn").onclick=async()=>{const btn=$("genImageBtn");btn.disabled=true;btn.textContent="Generating...";try{const r=await fetch("/api/generate-image",{method:"POST",headers:{"X-Studio-Key":key,"Content-Type":"application/json"},body:JSON.stringify({prompt:scene().prompt})});const obj=await r.json();if(!r.ok)throw new Error(obj.error||"Generation failed");assetNames.set(obj.ref,obj.name);scene().image=obj.ref;renderScene();renderTimeline();message("AI image generated!");}catch(e){message(e.message,true);}finally{btn.disabled=false;btn.textContent="Generate AI Image";}};
$("genVoiceBtn").onclick=async()=>{const btn=$("genVoiceBtn");btn.disabled=true;btn.textContent="Generating...";try{const r=await fetch("/api/generate-voice",{method:"POST",headers:{"X-Studio-Key":key,"Content-Type":"application/json"},body:JSON.stringify({text:$("voiceText").value,voice:$("voiceSelect").value})});const obj=await r.json();if(!r.ok)throw new Error(obj.error||"Voice generation failed");assetNames.set(obj.ref,obj.name);scene().voice=obj.ref;renderScene();renderTimeline();message("Voiceover generated!");}catch(e){message(e.message,true);}finally{btn.disabled=false;btn.textContent="Generate Voice";}};
$("genSfxBtn").onclick=async()=>{const btn=$("genSfxBtn");btn.disabled=true;btn.textContent="Generating...";try{const r=await fetch("/api/generate-sfx",{method:"POST",headers:{"X-Studio-Key":key,"Content-Type":"application/json"},body:JSON.stringify({sfx:$("sfxSelect").value})});const obj=await r.json();if(!r.ok)throw new Error(obj.error||"SFX generation failed");assetNames.set(obj.ref,obj.name);scene().sfx=obj.ref;renderScene();renderTimeline();message("Sound effect generated!");}catch(e){message(e.message,true);}finally{btn.disabled=false;btn.textContent="Generate SFX";}};
$("jsonBtn").onclick=downloadJSON;$("jsonLoadBtn").onclick=()=>$("jsonFile").click();
$("jsonFile").onchange=async e=>{const file=e.target.files[0];if(file&&confirmLeave()){try{loadProject(JSON.parse(await file.text()),null,true);message("JSON opened. Media references must exist on this computer.")}catch(err){message(err.message,true)}}e.target.value=""};
$("renderBtn").onclick=()=>beginExport(false);$("previewBtn").onclick=()=>beginExport(true);
$("cancelBtn").onclick=async()=>{if(activeJob){try{await api("/api/cancel/"+activeJob,{});$("cancelBtn").disabled=true;setTimeout(()=>$("cancelBtn").disabled=false,1500)}catch(e){message(e.message,true)}}};
$("closeJobBtn").onclick=()=>$("jobBar").hidden=true;
window.addEventListener("beforeunload",e=>{if(dirty||activeJob){e.preventDefault();e.returnValue=""}});
init();
