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
