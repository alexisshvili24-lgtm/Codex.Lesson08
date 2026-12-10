/* Synthetic, local-only UI regression. Not served by the application.
 * Loaded BEFORE app.js in the offline test document (or Node VM).
 * No real transport, no credentials, no persistent browser storage.
 */
"use strict";
(() => {
 const key="synthetic-ui-fixture-key";
 const replacement="synthetic-ui-replacement-key";
 const initial=()=>({
  provider:"polza",key_state:"absent",key_mask:null,key_usage_rub:null,checked_at:null,
  models:{stt:"ai-sage/gigaam-v3",llm:"deepseek/deepseek-v4.1-flash",tts:"off",voice:null},
  costs:Object.fromEntries(["stt","llm","tts"].map(role=>[role,{total_rub:role==="tts"?"0":null,unknown_count:0,estimated_rub:"0"}])),
  model_calls_enabled:false
 });
 const server=initial(), calls=[];
 let failCheck=false, failTransport=false, pending=null, holdCheck=false, failModels=false, consent=true, releaseProbe=null;
 const copy=v=>JSON.parse(JSON.stringify(v));
 const reply=(ok,data)=>({ok,json:async()=>ok?{ok:true,data:copy(data)}:{ok:false,error:{message:data}}});
 window.fetch=async (url,options={})=>{
  const method=options.method||"GET";
  calls.push({url,method});
  if(url.startsWith("/api/schedule?")){
   const weekday=Number(new URLSearchParams(url.split("?")[1]).get("weekday"));
   return reply(true,{weekday,tables:[],start_hour:null,selected_table_id:null});
  }
  if(url==="/api/settings"&&method==="GET")return reply(true,server);
  if(url==="/api/settings/key"&&method==="PUT"){
   const supplied=JSON.parse(options.body).api_key;
   if(supplied!==key&&supplied!==replacement)throw Error("Unexpected synthetic key");
   Object.assign(server,{key_state:"configured",key_mask:"••••••••",key_usage_rub:null,checked_at:null});
   return reply(true,server);
  }
  if(url==="/api/settings/key"&&method==="DELETE"){
   Object.assign(server,{key_state:"absent",key_mask:null,key_usage_rub:null,checked_at:null});
   return reply(true,server);
  }
  if(url==="/api/settings/models"&&method==="PUT"){
   if(failModels)return reply(false,"Синтетическая ошибка сохранения.");
   server.models=JSON.parse(options.body);
   return reply(true,server);
  }
  if(url==="/api/settings/check"&&method==="POST"){
   if(holdCheck){await new Promise(resolve=>{pending=resolve;});holdCheck=false;}
   if(failTransport)throw Error("Synthetic transport failure");
   if(failCheck){
    server.key_usage_rub=null;server.checked_at=null;
    return reply(false,"Polza отклонила API-ключ.");
   }
   if(server.key_state!=="configured")return reply(false,"Ключ не настроен.");
   Object.assign(server,{key_usage_rub:"20.485",checked_at:"2026-12-10T18:41:19+05:00"});
   for(const role of ["stt","llm","tts"])server.costs[role].total_rub="0";
   return reply(true,server);
  }
  if(url==="/api/settings/llm-probe"&&method==="POST"){
   const input=JSON.parse(options.body);
   if(input.confirm_paid!==true||!/^[a-f0-9]{32}$/.test(input.probe_id))throw Error("Invalid consent or probe ID");
   let index=0;
   const packet=event=>({done:false,value:new TextEncoder().encode(JSON.stringify(event)+"\n")});
   return {ok:true,headers:{get:()=>"application/x-ndjson"},body:{getReader:()=>({
    async read(){
     switch(index++){
      case 0:return packet({type:"text",text:"Ресторан открыт"});
      case 1:await new Promise(resolve=>{releaseProbe=resolve;});return packet({type:"cost",cost:{cost_status:"actual",cost_rub:"0.02"},totals:{total_rub:"0.03",unknown_count:0,estimated_rub:"0"}});
      case 2:return packet({type:"result",text:"Ресторан открыт с 12:00 до 24:00.",all_costs_actual:true,text_updates:2,calls:2});
      default:return {done:true};
     }
    },cancel:async()=>{},releaseLock:()=>{}
   })}};
  }
  throw Error("Unexpected fixture route");
 };
 window.confirm=()=>consent;
 const el=id=>document.getElementById(id);
 const nav=name=>document.querySelector('.pages button[data-view="'+name+'"]');
 const reads=()=>calls.filter(x=>x.url==="/api/settings"&&x.method==="GET").length;
 const checks=()=>calls.filter(x=>x.url==="/api/settings/check").length;
 const count=(url,method)=>calls.filter(x=>x.url===url&&x.method===method).length;
 const assert=(condition,message)=>{if(!condition)throw Error(message);};
 const tick=()=>new Promise(resolve=>setTimeout(resolve,0));
 async function idle(){for(let i=0;i<5;i++)await tick();}
 const input=value=>{
  el("api-key").value=value;
  el("api-key").dispatchEvent(new Event("input",{bubbles:true}));
 };
 const select=value=>{
  el("tts").value=value;
  el("tts").dispatchEvent(new Event("change",{bubbles:true}));
 };
 const status=(id,value)=>assert(el(id).dataset.state===value,id+" expected "+value);
 const visibleText=(id,part)=>assert(el(id).textContent.includes(part),id+" missing expected message");
 const named=[];
 async function step(name,fn){await fn();named.push(name);}
 async function run(){
  await idle();
  await step("navigation and initial settings load",async()=>{
   nav("settings").click();await idle();
   assert(reads()===1,"one settings read on entry");
   assert(!el("settings").hidden&&!el("api-key").disabled,"settings editable after load");
   assert(el("check-key").disabled&&el("delete-key").disabled,"missing key actions disabled");
   assert(checks()===0,"no implicit provider check");
  });
  await step("key focus, mouse click and input events",async()=>{
   const before=reads();
   el("api-key").focus();el("api-key").click();input(key);await idle();
   assert(reads()===before,"ordinary key interaction reloaded settings");
   assert(!el("app-shell").hasAttribute("aria-current"),"layout shell is not navigation");
   assert(document.activeElement===el("api-key"),"ordinary click stole focus");
   assert(el("api-key").value===key&&!el("save-key").disabled,"typed key lost or blocked");
   el("save-key").click();await idle();
   assert(count("/api/settings/key","PUT")===1,"save requested more than once");
   assert(el("api-key").value===""&&!el("check-key").disabled,"key not cleared or check blocked");
   visibleText("key-state","••••••••");status("settings-status","success");
   assert(checks()===0,"saving must not check provider");
  });
  await step("TTS draft is not reset by bubbled clicks",async()=>{
   const before=reads();
   el("tts").click();select("flash");el("model-note").click();await idle();
   assert(reads()===before,"non-navigation click read settings");
   assert(el("tts").value==="flash","TTS draft lost");
   visibleText("models-status","Сохранить назначения");
   assert(server.models.tts==="off","draft was silently persisted");
   assert(el("voice").disabled,"unverified voice must remain disabled");
  });
  await step("pending and successful explicit check",async()=>{
   holdCheck=true;const before=reads();
   el("check-key").click();await idle();status("connection-status","pending");
   assert(el("check-key").disabled&&el("save-models").disabled,"duplicate requests not blocked");
   assert(checks()===1&&typeof pending==="function","check not dispatched");
   pending();pending=null;await idle();
   status("connection-status","success");visibleText("connection-status","API-ключ действителен");
   visibleText("connection-status","18:41:19");visibleText("key-usage","20,49 ₽");
   for(const role of ["stt","llm","tts"])visibleText(role+"-usage","0,00 ₽");
   assert(reads()===before&&el("tts").value==="flash","check reloaded or discarded TTS draft");
   el("key-state").click();await idle();status("connection-status","success");
   assert(reads()===before,"ordinary click erased check result");
  });
  await step("model save and explicit navigation",async()=>{
   el("save-models").click();await idle();status("models-status","success");
   assert(server.models.tts==="flash","selected TTS not saved");
   status("connection-status","success");
   const before=reads();
   nav("prompt").click();await idle();assert(!el("prompt").hidden,"prompt navigation broken");
   nav("settings").click();await idle();
   assert(reads()===before+1&&el("tts").value==="flash","saved settings not restored");
   visibleText("connection-status","последней успешной проверке");
   for(const value of ["lite","mai","off","flash"]){
    select(value);el("save-models").click();await idle();
    assert(server.models.tts===value&&el("tts").value===value,"model selection not preserved");
   }
   assert(checks()===1,"navigation or model changes triggered provider check");
  });
  await step("error statuses preserve draft and do not invent success",async()=>{
   select("mai");failModels=true;el("save-models").click();await idle();
   status("models-status","error");assert(el("tts").value==="mai"&&server.models.tts==="flash","failed save lost draft");
   failModels=false;failCheck=true;el("check-key").click();await idle();
   status("connection-status","error");visibleText("connection-status","Polza отклонила");
   assert(el("key-usage").textContent==="—"&&el("tts").value==="mai","failed check displayed stale spend or reset draft");
   el("model-note").click();await idle();status("connection-status","error");
   failCheck=false;el("check-key").click();await idle();status("connection-status","success");
   failTransport=true;el("check-key").click();await idle();status("connection-status","error");
   assert(el("key-usage").textContent==="—","transport error kept stale spend");
   el("save-models").click();await idle();status("models-status","success");status("connection-status","error");
   assert(el("key-usage").textContent==="—","unrelated save restored stale spend");
   failTransport=false;el("check-key").click();await idle();status("connection-status","success");
  });
  await step("replace/delete/re-add and navigation clears typed key",async()=>{
   input(replacement);el("save-key").click();await idle();
   assert(el("api-key").value===""&&el("key-usage").textContent==="—","replacement kept old check/secret");
   status("connection-status","idle");
   el("delete-key").click();await idle();status("settings-status","success");
   assert(el("check-key").disabled&&el("delete-key").disabled,"delete did not disable actions");
   input(key);el("save-key").click();await idle();el("check-key").click();await idle();
   status("connection-status","success");
   input(replacement);nav("prompt").click();await idle();assert(el("api-key").value==="","navigation retained secret input");
   nav("settings").click();await idle();assert(el("api-key").value==="","stored secret returned to browser");
  });
  await step("chat and schedule regressions",async()=>{
   el("chat-list").children[0].click();await idle();
   assert(!el("chat").hidden&&!el("context-panel").hidden,"chat navigation broken");
   assert(calls.some(x=>x.url.startsWith("/api/schedule?")),"schedule not requested");
   el("new-chat").click();await idle();
   assert(el("chat-title").textContent==="Новый диалог","new chat broken");
   assert(checks()===6,"unexpected number of provider check calls");
  });
  await step("paid probe explicit consent and live partial output",async()=>{
   nav("settings").click();await idle();
   assert(count("/api/settings/llm-probe","POST")===0,"implicit paid request");
   assert(!el("llm-probe").disabled,"configured key did not enable probe");
   consent=false;el("llm-probe").click();await idle();
   assert(count("/api/settings/llm-probe","POST")===0,"declined payment still called provider");
   consent=true;const checkBefore=checks(),draft=el("tts").value;
   el("llm-probe").click();await idle();status("probe-status","pending");
   assert(el("llm-probe").disabled&&el("delete-key").disabled,"pending probe permits duplicate or key change");
   visibleText("probe-text","Ресторан открыт");
   assert(typeof releaseProbe==="function","partial output did not arrive before final");
   releaseProbe();releaseProbe=null;await idle();
   status("probe-status","success");visibleText("probe-text","24:00");visibleText("llm-usage","0,03 ₽");
   assert(count("/api/settings/llm-probe","POST")===1&&checks()===checkBefore,"unexpected duplicate or key check");
   assert(el("tts").value===draft&&!el("llm-probe").disabled,"draft lost or controls blocked");
  });
  return named;
 }
 function report(state,lines){
  const out=document.createElement("pre");out.id="ui-regression-result";out.dataset.result=state;
  out.textContent=lines.join("\n");document.body.append(out);
 }
 window.runSettingsUIRegression=async()=>{
  try{const passed=await run();report("PASS",passed.map(name=>"PASS: "+name));return true;}
  catch(error){report("FAIL",[...named.map(name=>"PASS: "+name),"FAIL: "+error.message]);return false;}
 };
})();
