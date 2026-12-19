/* Synthetic, local-only UI regression. Not served by the application.
 * Loaded BEFORE app.js in the offline test document (or Node VM).
 * No real transport, no credentials, no persistent browser storage.
 */
"use strict";
(() => {
 const key="synthetic-ui-fixture-key";
 const replacement="synthetic-ui-replacement-key";
 const initial=()=>({
  provider:"polza",key_state:"absent",key_mask:null,key_usage_rub:null,checked_at:null,key_usage_stale:true,
  models:{stt:"ai-sage/gigaam-v3",llm:"deepseek/deepseek-v4.1-flash",tts:"off",voice:null},
  costs:Object.fromEntries(["stt","llm","tts"].map(role=>[role,{total_rub:role==="tts"?"0":null,unknown_count:0,estimated_rub:"0"}])),
  catalog:{tts:[{id:"off",voices:[],voices_verified:false},
   {id:"mai",voices:["ru-RU-Masha:MAI-Voice-2-Flash","ru-RU-Lev:MAI-Voice-2-Flash"],voices_verified:true}]},
  model_calls_enabled:true
 });
 const server=initial(), calls=[];
 let activeProvider="polza",liveConfig={provider:"off",model:"speech-realtime-deepseek-v4-flash",voice:"filipp"};
 const zero=()=>({actual_rub:"0",estimated_rub:"0",total_rub:"0",unknown_count:0,count:0});
 const emptySlots=()=>({name:null,guests:null,weekday:null,day_offset:null,start_hour:null,end_hour:null,duration_hours:null});
 const dialogs=[{id:"a".repeat(32),title:"Столик на среду",slots:{...emptySlots(),weekday:2,day_offset:1,guests:4,start_hour:18,end_hour:20,duration_hours:2},
  availability_checked:true,reservation:null,costs:zero(),turns:[{turn_id:"b".repeat(32),user_text:"Столик на среду",reply_text:"Учебная синтетическая реплика",state:"completed",error_code:null}]}];
 let livePrompt="Инструкция голосового режима",prompt="Первоначальный учебный промпт",releaseTurn=null,failTurn=false,turnKeyError=null,bookingFlow=false;
 let stoppedTurn=null,stopTarget=null;
 let cancelReplyFailure=false,nextReservationId=21,lastTurnDialogId=null;
 let failCheck=false, failTransport=false, pending=null, holdCheck=false, failModels=false, probeConsent=true, releaseProbe=null;
 let providerUsage="20.485";
 function fakeMetadata(){
  if(server.key_state!=="configured")return;
  if(failCheck||failTransport){server.key_usage_stale=true;return;}
  Object.assign(server,{key_usage_rub:providerUsage,checked_at:"2026-12-10T18:41:19+05:00",key_usage_stale:false});
 }
 let journalFail=false,journalRelease=null,journalHold=false,journalCleared=false,clearFail=false,clearConsent=false;
 // Deliberately replace microphone APIs before the real app runs.
 // A fixture never requests actual microphone permission or audio.
 const sttCalls=[],turnTexts=[],streams=[],recorders=[];
 let permissionCount=0,denyMic=false,holdMic=false,releaseMic=null,unsupportedMedia=false;
 let sttQueue=[],holdStt=false,releaseStt=null,failStt=false,wrongSttId=false,emptyCapture=false,oversizeCapture=false;
 const fakeMedia={async getUserMedia(options){
  if(options.audio!==true||options.video!==false)throw Error("Unexpected microphone constraints");
  permissionCount++;
  if(holdMic)await new Promise(resolve=>{releaseMic=resolve;});
  if(denyMic)throw Object.assign(Error("Denied fixture permission"),{name:"NotAllowedError"});
  const track={stopped:false,stop(){this.stopped=true;}};
  const stream={track,getTracks:()=>[track]};streams.push(stream);return stream;
 }};
 Object.defineProperty(window.navigator,"mediaDevices",{configurable:true,value:fakeMedia});
 class FakeRecorder{
  static isTypeSupported(type){return !unsupportedMedia&&type==="audio/webm;codecs=opus";}
  constructor(stream,options){this.stream=stream;this.mimeType=options.mimeType;this.state="inactive";recorders.push(this);}
  start(slice){if(slice!==1000)throw Error("Expected bounded chunks");this.state="recording";}
  stop(){
   if(this.state==="inactive")throw Error("Duplicate stop");
   this.state="inactive";
   const data=new Blob([emptyCapture?"":oversizeCapture?new Uint8Array(8*1024*1024+1):"synthetic audio"],{type:"audio/webm"});
   setTimeout(()=>{this.ondataavailable?.({data});this.onstop?.();},0);
  }
 }
 Object.defineProperty(window,"MediaRecorder",{configurable:true,value:FakeRecorder});
 // Synthetic audio player: neither sound nor browser blob URLs are real.
 const speechCalls=[],players=[],urls=new Set();
 let holdSpeech=false,releaseSpeech=null,speechFail=false,autoplayDenied=false,wrongSpeechId=false;
 let urlSequence=0;
 Object.defineProperty(window.URL,"createObjectURL",{configurable:true,value:blob=>{
  if(!(blob instanceof Blob)||blob.type!=="audio/mpeg")throw Error("Invalid synthetic speech blob");
  const url="blob:fixture-"+(++urlSequence);urls.add(url);return url;
 }});
 Object.defineProperty(window.URL,"revokeObjectURL",{configurable:true,value:url=>{if(!urls.delete(url))throw Error("Duplicate or unknown revoke");}});
 class FakeAudio{
  constructor(){this.src="";this.paused=true;this.plays=0;players.push(this);}
  async play(){this.plays++;if(autoplayDenied)throw Object.assign(Error("blocked"),{name:"NotAllowedError"});this.paused=false;}
  pause(){this.paused=true;}
  removeAttribute(name){if(name==="src")this.src="";}
  load(){}
 }
 Object.defineProperty(window,"Audio",{configurable:true,value:FakeAudio});
 const copy=v=>JSON.parse(JSON.stringify(v));
 const reply=(ok,data)=>({ok,json:async()=>ok?{ok:true,data:copy(data)}:{ok:false,error:{message:data}}});
 window.fetch=async (url,options={})=>{
  const method=options.method||"GET";
  calls.push({url,method});
  if(url==="/api/settings/journal/clear"&&method==="POST"){
   if(options.headers?.["X-Journal-Clear"]!=="confirm"||options.body!==undefined)throw Error("Invalid clear request");
   if(clearFail)return reply(false,"Очистка недоступна.");
   journalCleared=true;return reply(true,{cleared:true});
  }
  if(url.startsWith("/api/settings/journal?")&&method==="GET"){
   const params=new URLSearchParams(url.split("?")[1]),page=Number(params.get("page"));
   if(page<1||page>3||(page>1&&params.get("snapshot")!=="100"))throw Error("Invalid journal navigation");
   if(journalHold)await new Promise(resolve=>{journalRelease=resolve;});
   if(journalFail)return reply(false,"Журнал недоступен.");
   if(journalCleared)return reply(true,{page:1,total_pages:1,total_events:1,snapshot:200,events:[{component:"journal",step:"cleared"}]});
   return reply(true,{page,total_pages:3,total_events:41,snapshot:100,
    events:[{component:"fixture",request:{text:page===1?"<b>literal text</b>":page===2?"second page":"last page"}}]});
  }
  if(url.startsWith("/api/schedule?")){
   const weekday=Number(new URLSearchParams(url.split("?")[1]).get("weekday"));
   return reply(true,{weekday,tables:[],start_hour:null,selected_table_id:null});
  }
  if(url==="/api/dialogs"&&method==="GET")return reply(true,dialogs.map(d=>({id:d.id,title:d.title})));
  if(url==="/api/dialogs"&&method==="POST"){
   const d={id:crypto.randomUUID().replaceAll("-",""),title:"Новый диалог",slots:emptySlots(),availability_checked:false,reservation:null,costs:zero(),turns:[]};
   dialogs.unshift(d);return reply(true,d);
  }
  if(url==="/api/dialogs/rename"||url==="/api/dialogs/delete"){
   const data=JSON.parse(options.body),index=dialogs.findIndex(d=>d.id===data.dialog_id);
   if(index<0)return reply(false,"Диалог не найден.");
   if(url.endsWith("/rename")){
    dialogs[index].title=data.title;
    return reply(true,{id:data.dialog_id,title:data.title});
   }
   assert(data.confirmed===true,"missing confirmation");
   dialogs.splice(index,1);
   return reply(true,{id:data.dialog_id});
  }
  if(url==="/api/dialogs/get"&&method==="POST"){
   const d=dialogs.find(x=>x.id===JSON.parse(options.body).dialog_id);
   return d?reply(true,d):reply(false,"Диалог не найден.");
  }
  if(url==="/api/prompt/editor"&&method==="GET")return reply(true,{sequential:prompt,realtime:livePrompt,sequential_rules:"Контракт",sequential_final:"После MCP",realtime_rules:"Уточнение",realtime_speech:"Озвучивание"});
  if(url==="/api/prompt/editor"&&method==="PUT"){
   const {mode,text}=JSON.parse(options.body);
   if(mode==="sequential")prompt=text;else if(mode==="realtime")livePrompt=text;else throw Error("wrong prompt mode");
   return reply(true,{text});
  }
  if(url.startsWith("/api/dialogs/stt?")&&method==="POST"){
   const params=new URLSearchParams(url.split("?")[1]),dialogId=params.get("dialog_id"),fragmentId=params.get("fragment_id");
   const d=dialogs.find(x=>x.id===dialogId);
   if(!d||!/^[a-f0-9]{32}$/.test(fragmentId)||options.headers["Content-Type"]!=="audio/webm"||
      !(options.body instanceof Blob)||options.body.size!==15||options.cache!=="no-store"||
      sttCalls.some(x=>x.fragmentId===fragmentId))throw Error("Invalid or repeated STT POST");
   sttCalls.push({dialogId,fragmentId}); // do not retain audio
   const text=sttQueue.shift();
   if(holdStt)await new Promise(resolve=>{releaseStt=resolve;});
   d.sttCount=(d.sttCount||0)+1;
   const amount=(d.sttCount*2/100).toFixed(2);
   d.costs={...zero(),actual_rub:amount,total_rub:amount,count:d.sttCount};
   if(failStt)return {ok:false,json:async()=>({ok:false,error:{code:"STT_INVALID_KEY",message:"Polza отклонила API-ключ."}})};
   return reply(true,{dialog_id:wrongSttId?"f".repeat(32):dialogId,fragment_id:fragmentId,text:text||"распознанный текст",
    cost:{cost_status:"actual",cost_rub:"0.02"},dialog_cost:d.costs,totals:d.costs});
  }
  if(url==="/api/dialogs/tts"&&method==="POST"){
   const data=JSON.parse(options.body),d=dialogs.find(x=>x.id===data.dialog_id),t=d?.turns.at(-1);
   if(!d||t?.turn_id!==data.turn_id||t.state!=="completed"||!server.models.voice||server.models.tts==="off"||
      speechCalls.some(x=>x.turn_id===data.turn_id)||options.cache!=="no-store"||Object.keys(data).length!==2)throw Error("Invalid/repeated TTS POST");
   speechCalls.push(data);
   if(holdSpeech)await new Promise(resolve=>{releaseSpeech=resolve;});
   d.costs={...d.costs,total_rub:(Number(d.costs.total_rub)+0.02).toFixed(2),actual_rub:(Number(d.costs.actual_rub)+0.02).toFixed(2),count:d.costs.count+1};
   if(speechFail)return {ok:false,json:async()=>({ok:false,error:{code:"TTS_INVALID_KEY",message:"Polza отклонила API-ключ."}})};
   const blob=new Blob(["synthetic audio response"],{type:"audio/mpeg"});
   const headers={"content-type":"audio/mpeg","content-length":String(blob.size),"x-dialog-id":wrongSpeechId?"f".repeat(32):data.dialog_id,"x-turn-id":data.turn_id};
   return {ok:true,headers:{get:k=>headers[k.toLowerCase()]??null},blob:async()=>blob};
  }
  if(url==="/api/dialogs/turn/stop"&&method==="POST"){
   const data=JSON.parse(options.body);
   if(!stopTarget||data.dialog_id!==stopTarget.dialog_id||data.turn_id!==stopTarget.turn_id||Object.keys(data).length!==2)
    throw Error("Stop does not match the active turn");
   stoppedTurn=data.turn_id;
   if(releaseTurn){releaseTurn();releaseTurn=null;}
   return reply(true,{requested:true});
  }
  if(url==="/api/dialogs/turn"&&method==="POST"){
   const data=JSON.parse(options.body),d=dialogs.find(x=>x.id===data.dialog_id);
   if(!d||!data.text||!data.turn_id)throw Error("Invalid dialog POST");
   turnTexts.push({dialogId:d.id,text:data.text});
   const confirming=bookingFlow&&data.text==="Подтверждаю";
   const cancelling=bookingFlow&&data.text==="Отмени бронь";
   if(cancelling&&!d.reservation)throw Error("No active reservation to cancel");
   if(bookingFlow&&confirming&&(!d.proposal||data.proposal_id!==d.proposal.id))throw Error("Missing exact proposal ID");
   if(bookingFlow&&!confirming&&data.proposal_id!==null)throw Error("New dialog reused an old proposal ID");
   const t={turn_id:data.turn_id,user_text:data.text,reply_text:null,state:"pending",error_code:null};
   stopTarget={dialog_id:data.dialog_id,turn_id:data.turn_id};
   d.turns.push(t);if(d.title==="Новый диалог")d.title=data.text.slice(0,80);
   // Match the real store: list is ordered by most recently updated dialog.
   dialogs.splice(dialogs.indexOf(d),1);dialogs.unshift(d);lastTurnDialogId=d.id;
   let index=0;
   const packet=event=>({done:false,value:new TextEncoder().encode(JSON.stringify(event)+"\n")});
   return {ok:true,headers:{get:()=>"application/x-ndjson"},body:{getReader:()=>({
    async read(){
     switch(index++){
      case 0:return packet({type:"accepted",turn_id:data.turn_id,wait_for_tts:server.models.tts==="mai"&&!!server.models.voice});
      case 1:
       if(turnKeyError==="KEY_MISSING"){
        t.state="error";t.error_code=turnKeyError;index=5;
        return packet({type:"error",code:turnKeyError,message:"API-ключ не настроен."});
       }
       return packet({type:"status",message:"Проверяю расписание…"});
      case 2:
       if(turnKeyError==="LLM_INVALID_KEY"){
        d.costs={...zero(),unknown_count:1,count:1};
        return packet({type:"cost",dialog_cost:copy(d.costs),totals:copy(d.costs)});
       }
       const n=bookingFlow?d.costs.count+1:1+(d.sttCount||0),amount=((n+(d.sttCount||0))/100).toFixed(2);
       d.costs={...zero(),actual_rub:amount,total_rub:amount,count:n};
       return packet({type:"cost",dialog_cost:copy(d.costs),totals:copy(d.costs)});
      case 3:
       if(turnKeyError==="LLM_INVALID_KEY"){
        t.state="error";t.error_code=turnKeyError;index=5;
        return packet({type:"error",code:turnKeyError,message:"Polza отклонила API-ключ."});
       }
       return packet({type:"text",text:"Уточните"});
      case 4:await new Promise(resolve=>{releaseTurn=resolve;});
       if(stoppedTurn===data.turn_id){
        t.state="error";t.error_code="TURN_STOPPED";
        return packet({type:"error",code:"TURN_STOPPED",message:"Генерация остановлена пользователем."});
       }
       if(failTurn){t.state="error";t.error_code="LLM_FORMAT";return packet({type:"error",code:"LLM_FORMAT",message:"Синтетическая ошибка."});}
       t.state="completed";
       if(bookingFlow){
        const args={name:"Анна",guests:4,weekday:4,day_offset:1,start_hour:21,end_hour:22,table_id:"table_4"};
        if(cancelling){
         d.last_cancelled_reservation={reservation_id:d.reservation.reservation_id,status:"cancelled"};
         d.slots={...emptySlots(),name:d.reservation.name};d.reservation=null;
         d.proposal=null;d.availability_checked=false;
         if(cancelReplyFailure){
          t.state="error";t.error_code="BOOKING_CANCELLED_REPLY_FAILED";
          return packet({type:"error",code:t.error_code,message:"Бронь отменена, но ответ агента не завершён."});
         }
         t.reply_text="Бронь №"+d.last_cancelled_reservation.reservation_id+" отменена.";
        }else if(confirming){
         d.reservation={...args,reservation_id:nextReservationId++,status:"active"};d.proposal=null;
         // Real UI must show authoritative reservation even if slots are stale.
         d.slots=emptySlots();d.availability_checked=false;
         t.reply_text="Бронь №"+d.reservation.reservation_id+" создана.";
        }else{
         d.slots={...emptySlots(),name:args.name,guests:args.guests,weekday:args.weekday,day_offset:args.day_offset,
          start_hour:args.start_hour,end_hour:args.end_hour,duration_hours:1};
         d.proposal={id:crypto.randomUUID().replaceAll("-",""),arguments:args,expires_at:"2026-12-10T10:15:00+05:00"};
         d.availability_checked=true;
         t.reply_text="Предлагаю бронь: Анна, пятница, 21:00–22:00. Бронь ещё не создана. Подтвердите словом «Подтверждаю».";
        }
       }else{
        t.reply_text="Уточните время визита.";d.slots={...emptySlots(),weekday:4,day_offset:1,guests:4};
       }
       return packet({type:"result",dialog:copy(d),text_updates:2,...(server.models.tts!=="off"&&server.models.voice?{tts_ready:true}:{})});
      default:return {done:true};
     }
    },cancel:async()=>{},releaseLock:()=>{}
   })}};
  }
  if(url==="/api/settings/providers"){
   if(method==="PUT")liveConfig=JSON.parse(options.body);
   return reply(true,{active:activeProvider,realtime:liveConfig,costs:{},routes:{
    stt:server.models.stt_provider||"polza",llm:server.models.llm_provider||"polza",tts:server.models.tts_provider||"polza"},
    voice:server.models.yandex_voice});
  }
  if(url==="/api/settings"&&method==="GET"){fakeMetadata();return reply(true,server);}
  if(url==="/api/settings/key"&&method==="PUT"){
   const supplied=JSON.parse(options.body).api_key;
   if(supplied!==key&&supplied!==replacement)throw Error("Unexpected synthetic key");
   providerUsage=supplied===key?"20.485":"3.125";
   Object.assign(server,{key_state:"configured",key_mask:"••••••••",key_usage_rub:null,checked_at:null,key_usage_stale:true});
   for(const role of ["stt","llm","tts"])server.costs[role]=zero();
   fakeMetadata();
   return reply(true,server);
  }
  if(url==="/api/settings/key"&&method==="DELETE"){
   Object.assign(server,{key_state:"absent",key_mask:null,key_usage_rub:null,checked_at:null,key_usage_stale:true});
   return reply(true,server);
  }
  if(url==="/api/settings/models"&&method==="PUT"){
   if(failModels)return reply(false,"Синтетическая ошибка сохранения.");
   server.models=JSON.parse(options.body);
   return reply(true,server);
  }
  if(url==="/api/settings/check"&&method==="POST"){
   if(holdCheck){await new Promise(resolve=>{pending=resolve;});holdCheck=false;}
   if(failTransport){server.key_usage_stale=true;throw Error("Synthetic transport failure");}
   if(failCheck){
    server.key_usage_stale=true;
    return reply(false,"Polza отклонила API-ключ.");
   }
   if(server.key_state!=="configured")return reply(false,"Ключ не настроен.");
   fakeMetadata();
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
      case 2:
       providerUsage="20.515";fakeMetadata();
       return packet({type:"key_usage",key_usage_rub:server.key_usage_rub,checked_at:server.checked_at,key_usage_stale:false});
      case 3:return packet({type:"result",text:"Ресторан открыт с 12:00 до 24:00.",all_costs_actual:true,text_updates:2,calls:2});
      default:return {done:true};
     }
    },cancel:async()=>{},releaseLock:()=>{}
   })}};
  }
  throw Error("Unexpected fixture route");
 };
 // One confirmation dispatcher for all actual application prompts.
 // Independent decisions; a later assignment must never overwrite journal consent.
 const confirmations=[];
 const confirmationKinds=new Map([
  ["Удалить сохранённый ключ Polza? История расходов приложения останется.","key"],
  ["Выполнить платную проверку DeepSeek? Два модельных запроса, при транспортной ошибке один повтор каждого. Расходы будут учтены в приложении.","probe"],
  ["Удалить все прежние записи диагностического журнала? Диалоги, бронирования, настройки, ключ и расходы сохранятся. Отменить удаление нельзя.","journal"]
 ]);
 let keyConsent=true;
 window.confirm=message=>{
  const kind=confirmationKinds.get(message);
  if(!kind)throw Error("Unexpected confirmation prompt");
  const accepted=kind==="key"?keyConsent:kind==="probe"?probeConsent:clearConsent;
  confirmations.push({kind,accepted});
  return accepted;
 };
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
 const visibleText=(id,part)=>assert(el(id).textContent.includes(part),id+" expected "+JSON.stringify(part)+"; actual "+JSON.stringify(el(id).textContent));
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
   assert(checks()===0,"saving should not dispatch a second manual check");
   visibleText("key-usage","20,49 ₽");status("connection-status","success");
  });
  await step("TTS draft is not reset by bubbled clicks",async()=>{
   const before=reads();
   el("tts").click();select("mai");el("model-note").click();await idle();
   assert(reads()===before,"non-navigation click read settings");
   assert(el("tts").value==="mai","TTS draft lost");
   visibleText("models-status","Сохранить назначения");
   assert(server.models.tts==="off","draft was silently persisted");
   assert(!el("voice").disabled&&el("voice").value==="","candidate must require explicit selection");
   assert(el("voice").textContent.includes("Masha"),"verified voice is missing");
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
   assert(reads()===before&&el("tts").value==="mai","check reloaded or discarded TTS draft");
   el("key-state").click();await idle();status("connection-status","success");
   assert(reads()===before,"ordinary click erased check result");
  });
  await step("model save and explicit navigation",async()=>{
   el("save-models").click();await idle();status("models-status","success");
   assert(server.models.tts==="mai","selected TTS not saved");
   status("connection-status","success");
   const before=reads();
   nav("prompt").click();await idle();assert(!el("prompt").hidden,"prompt navigation broken");
   nav("settings").click();await idle();
   assert(reads()===before+1&&el("tts").value==="mai","saved settings not restored");
   visibleText("connection-status","последней успешной проверке");
   for(const value of ["off","mai"]){
    select(value);el("save-models").click();await idle();
    assert(server.models.tts===value&&el("tts").value===value,"model selection not preserved");
   }
   assert(checks()===1,"navigation or model changes triggered provider check");
  });
  await step("error statuses preserve draft and do not invent success",async()=>{
   select("off");failModels=true;el("save-models").click();await idle();
   status("models-status","error");assert(el("tts").value==="off"&&server.models.tts==="mai","failed save lost draft");
   failModels=false;failCheck=true;el("check-key").click();await idle();
   status("connection-status","error");visibleText("connection-status","Polza отклонила");
   visibleText("key-usage","20,49 ₽");visibleText("usage-note","неактуальна");
   assert(el("tts").value==="off","failed check reset draft");
   el("model-note").click();await idle();status("connection-status","error");
   failCheck=false;el("check-key").click();await idle();status("connection-status","success");
   failTransport=true;el("check-key").click();await idle();status("connection-status","error");
   visibleText("key-usage","20,49 ₽");visibleText("usage-note","неактуальна");
   el("save-models").click();await idle();status("models-status","success");status("connection-status","error");
   visibleText("key-usage","20,49 ₽");visibleText("usage-note","неактуальна");
   failTransport=false;el("check-key").click();await idle();status("connection-status","success");
  });
  await step("replace/delete/re-add and navigation clears typed key",async()=>{
   input(replacement);el("save-key").click();await idle();
   assert(el("api-key").value==="","replacement retained secret");
   visibleText("key-usage","3,13 ₽");
   status("connection-status","success");
   const deleteBefore=count("/api/settings/key","DELETE"),confirmBefore=confirmations.length;
   keyConsent=false;el("delete-key").click();await idle();
   assert(count("/api/settings/key","DELETE")===deleteBefore,"declined key deletion sent request");
   assert(confirmations.length===confirmBefore+1&&confirmations.at(-1).kind==="key"&&confirmations.at(-1).accepted===false,"key confirmation was not independently declined");
   keyConsent=true;el("delete-key").click();await idle();status("settings-status","success");
   assert(count("/api/settings/key","DELETE")===deleteBefore+1&&confirmations.length===confirmBefore+2&&confirmations.at(-1).kind==="key"&&confirmations.at(-1).accepted===true,"key deletion consent not observed");
   assert(el("check-key").disabled&&el("delete-key").disabled,"delete did not disable actions");
   input(key);el("save-key").click();await idle();el("check-key").click();await idle();
   status("connection-status","success");
   input(replacement);nav("prompt").click();await idle();assert(el("api-key").value==="","navigation retained secret input");
   nav("settings").click();await idle();assert(el("api-key").value==="","stored secret returned to browser");
  });
  await step("chat and schedule regressions",async()=>{
   el("chat-list").children[0].children[0].click();await idle();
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
   const confirmBefore=confirmations.length;
   probeConsent=false;el("llm-probe").click();await idle();
   assert(count("/api/settings/llm-probe","POST")===0,"declined payment still called provider");
   assert(confirmations.length===confirmBefore+1&&confirmations.at(-1).kind==="probe"&&confirmations.at(-1).accepted===false,"paid confirmation was not independently declined");
   probeConsent=true;const checkBefore=checks(),draft=el("tts").value;
   el("llm-probe").click();await idle();status("probe-status","pending");
   assert(confirmations.length===confirmBefore+2&&confirmations.at(-1).kind==="probe"&&confirmations.at(-1).accepted===true,"paid confirmation was not independently accepted");
   assert(el("llm-probe").disabled&&el("delete-key").disabled,"pending probe permits duplicate or key change");
   visibleText("probe-text","Ресторан открыт");
   assert(typeof releaseProbe==="function","partial output did not arrive before final");
   releaseProbe();releaseProbe=null;await idle();
   status("probe-status","success");visibleText("probe-text","24:00");visibleText("llm-usage","0,03 ₽");
   visibleText("key-usage","20,52 ₽");
   assert(count("/api/settings/llm-probe","POST")===1&&checks()===checkBefore,"unexpected duplicate or key check");
   assert(el("tts").value===draft&&!el("llm-probe").disabled,"draft lost or controls blocked");
  });
  await step("global prompt save and reload without model call",async()=>{
   nav("prompt").click();await idle();
   assert(el("prompt-text").value==="Первоначальный учебный промпт","prompt not loaded");
   el("prompt-text").value="Изменённый учебный промпт";
   el("prompt-text").dispatchEvent(new Event("input",{bubbles:true}));
   el("save-prompt").click();await idle();status("prompt-status","success");
   nav("settings").click();await idle();nav("prompt").click();await idle();
   assert(el("prompt-text").value==="Изменённый учебный промпт","saved prompt not restored");
   assert(el("prompt-realtime").value==="Инструкция голосового режима","saving sequential changed live prompt");
   assert(el("prompt-realtime-speech").textContent==="Озвучивание","missing speech instructions");
   el("prompt-realtime").value="Изменённый голосовой промпт";
   el("prompt-realtime").dispatchEvent(new Event("input",{bubbles:true}));
   el("save-prompt-realtime").click();await idle();status("prompt-status","success");
   nav("settings").click();await idle();nav("prompt").click();await idle();
   assert(el("prompt-realtime").value==="Изменённый голосовой промпт","live edit not restored");
   assert(el("prompt-text").value==="Изменённый учебный промпт","saving live changed sequential prompt");
   assert(count("/api/dialogs/turn","POST")===0,"prompt caused paid call");
  });
  await step("real dialog submit stream cost and isolation",async()=>{
   el("chat-list").children[0].children[0].click();await idle();
   const before=count("/api/dialogs/turn","POST");
   el("message").value="Завтра на четверых";
   el("message").dispatchEvent(new Event("input",{bubbles:true}));
   assert(!el("send").disabled,"typed message not enabled");
   el("composer").dispatchEvent(new Event("submit",{bubbles:true}));await idle();
   assert(count("/api/dialogs/turn","POST")===before+1,"message not sent exactly once");
   assert(el("message").value===""&&el("send").disabled&&el("new-chat").disabled,"pending turn not isolated");
   visibleText("messages","Уточните");
   visibleText("cost","0,01 ₽");
   assert(typeof releaseTurn==="function","partial text not received before completion");
   releaseTurn();releaseTurn=null;await idle();
   visibleText("messages","Уточните время визита.");visibleText("booking","Пятница");
   assert(!el("message").disabled,"composer not restored");
   const title=el("chat-title").textContent;
   el("new-chat").click();await idle();
   assert(el("chat-title").textContent==="Новый диалог"&&!el("messages").textContent.includes("Уточните время"),"new dialog reused state");
   assert(el("cost").textContent==="0,00 ₽","new dialog reused cost");
   el("chat-list").children[1].children[0].click();await idle();
   assert(el("chat-title").textContent===title,"old dialog not restored");
   visibleText("messages","Уточните время визита.");
   visibleText("cost","0,01 ₽");
  });
  await step("turn error and durable history, no automatic paid replay",async()=>{
   failTurn=true;
   const before=count("/api/dialogs/turn","POST");
   el("message").value="Ошибочная реплика";
   el("message").dispatchEvent(new Event("input",{bubbles:true}));
   el("composer").dispatchEvent(new Event("submit",{bubbles:true}));await idle();
   assert(typeof releaseTurn==="function","synthetic stream not dispatched");
   releaseTurn();releaseTurn=null;await idle();
   visibleText("notice","LLM_FORMAT");visibleText("messages","Ошибочная реплика");visibleText("messages","LLM_FORMAT");
   assert(!el("notice").textContent.includes("Проверьте подключение и API-ключ"),"non-key error misdiagnosed as credential failure");
   assert(count("/api/dialogs/turn","POST")===before+1&&!el("message").disabled,"error retried or controls stuck");
   failTurn=false;
  });
  for(const [code,reason,cost] of [
   ["KEY_MISSING","API-ключ не настроен.","0,00 ₽"],
   ["LLM_INVALID_KEY","Polza отклонила API-ключ.","неполный итог"]
  ]){
   await step("actual "+code+" error: guidance, persisted history, no replay",async()=>{
    el("new-chat").click();await idle();
    const before=count("/api/dialogs/turn","POST"),checksBefore=checks();
    turnKeyError=code;
    el("message").value="Проверка "+code;
    el("message").dispatchEvent(new Event("input",{bubbles:true}));
    el("composer").dispatchEvent(new Event("submit",{bubbles:true}));await idle();
    const guidance="Проверьте подключение и API-ключ в разделе «Настройки».";
    for(const id of ["notice","messages"]){
     visibleText(id,"Ошибка LLM");visibleText(id,code);visibleText(id,reason);visibleText(id,guidance);
     assert(!el(id).textContent.includes("Повторите отправку."),"unsafe resend recommendation");
    }
    visibleText("messages","Проверка "+code);visibleText("cost",cost);
    assert(el("message").value===""&&!el("message").disabled&&el("send").disabled,"error did not restore empty composer");
    assert(count("/api/dialogs/turn","POST")===before+1&&checks()===checksBefore,"unexpected replay or automatic provider check");
    nav("settings").click();await idle();
    assert(!el("settings").hidden,"settings inaccessible after key error");
    el("chat-list").children[0].children[0].click();await idle();
    visibleText("messages",code);visibleText("messages",reason);visibleText("messages",guidance);
    assert(count("/api/dialogs/turn","POST")===before+1&&checks()===checksBefore,"opening saved history repeated a paid request");
    turnKeyError=null;
   });
  }
  await step("booking proposal ID, explicit confirmation and authoritative restored reservation",async()=>{
   el("new-chat").click();await idle();
   bookingFlow=true;
   const before=count("/api/dialogs/turn","POST");
   async function submit(text){
    el("message").value=text;
    el("message").dispatchEvent(new Event("input",{bubbles:true}));
    el("composer").dispatchEvent(new Event("submit",{bubbles:true}));await idle();
    assert(typeof releaseTurn==="function","synthetic stream not dispatched");
    releaseTurn();releaseTurn=null;await idle();
   }
   await submit("Анна, завтра на четверых с 21 до 22");
   visibleText("booking-status","Ожидает подтверждения");visibleText("messages","Бронь ещё не создана");
   visibleText("booking","№ 2");visibleText("booking","Анна");
   nav("settings").click();await idle();el("chat-list").children[0].children[0].click();await idle();
   visibleText("booking-status","Ожидает подтверждения");
   await submit("Подтверждаю");
   visibleText("booking-status","Активная бронь №21");visibleText("booking","№ 2");
   visibleText("booking","Анна");visibleText("booking","21:00");visibleText("messages","Бронь №21 создана.");
   visibleText("cost","0,02 ₽");
   assert(count("/api/dialogs/turn","POST")===before+2,"duplicate or missing confirmation POST");
   el("new-chat").click();await idle();
   assert(!el("booking-status").textContent.includes("Активная бронь"),"new dialog reused confirmed reservation");
   el("chat-list").children[1].children[0].click();await idle();
   visibleText("booking-status","Активная бронь №21");visibleText("booking","№ 2");
   bookingFlow=false;
  });
  function selectFixtureDialog(id){
   const index=dialogs.findIndex(d=>d.id===id);
   assert(index>=0,"target dialog missing from fixture list");
   el("chat-list").children[index].children[0].click();
  }
  async function submitBookingText(text,dialogId,pendingStatus){
   el("message").value=text;
   el("message").dispatchEvent(new Event("input",{bubbles:true}));
   el("composer").dispatchEvent(new Event("submit",{bubbles:true}));await idle();
   assert(lastTurnDialogId===dialogId,"turn sent to wrong dialog");
   assert(typeof releaseTurn==="function","booking stream not dispatched");
   if(pendingStatus)visibleText("booking-status",pendingStatus);
   releaseTurn();releaseTurn=null;await idle();
   assert(!el("message").disabled,"composer stuck after booking turn");
  }
  function assertClearedBooking(id,phase){
   assert(el("booking-status").textContent==="Бронь №"+id+" отменена",
      phase+": actual status "+JSON.stringify(el("booking-status").textContent));
   visibleText("booking","Анна");
   const values=Array.from(el("booking").children).map(row=>row.children[1].textContent);
   assert(values.length===7&&values[0]==="Анна"&&values.slice(1).every(v=>v==="—"),
      phase+": stale booking fields "+JSON.stringify(values));
   visibleText("schedule-day","День не указан");
   assert(el("schedule").children.length===0,phase+": stale schedule");
  }
  await step("cancelled booking status and cleared slots restored without cross-dialog leakage",async()=>{
   bookingFlow=true;
   const booked=dialogs.find(d=>d.reservation?.reservation_id===21);
   assert(booked,"confirmed fixture reservation missing");
   const before=count("/api/dialogs/turn","POST");
   await submitBookingText("Отмени бронь",booked.id,"Активная бронь №21");
   assertClearedBooking(21,"immediately after cancellation");
   visibleText("messages","Бронь №21 отменена.");visibleText("cost","0,03 ₽");
   assert(booked.reservation===null&&booked.last_cancelled_reservation.reservation_id===21,"fixture did not persist cancellation");
   assert(dialogs[0].id===booked.id,"updated dialog did not move to top");
   assert(count("/api/dialogs/turn","POST")===before+1,"unexpected cancel retry");
   el("new-chat").click();await idle();
   assert(!el("booking-status").textContent.includes("отменена"),"new dialog reused cancelled reservation");
   assert(dialogs[1].id===booked.id,"server ordering after new dialog differs from contract");
   selectFixtureDialog(booked.id);await idle();
   assertClearedBooking(21,"after reopening exact dialog");
   visibleText("messages","Бронь №21 отменена.");visibleText("cost","0,03 ₽");
   assert(count("/api/dialogs/turn","POST")===before+1,"reopen caused paid call");
   bookingFlow=false;
  });
  await step("rebooking and cancellation committed despite final reply error",async()=>{
   bookingFlow=true;
   const booked=dialogs.find(d=>d.last_cancelled_reservation?.reservation_id===21);
   assert(booked,"cancelled fixture dialog missing");
   const before=count("/api/dialogs/turn","POST");
   await submitBookingText("Анна, завтра на четверых с 21 до 22",booked.id);
   visibleText("booking-status","Ожидает подтверждения");
   await submitBookingText("Подтверждаю",booked.id);
   visibleText("booking-status","Активная бронь №22");visibleText("booking","21:00");
   cancelReplyFailure=true;
   await submitBookingText("Отмени бронь",booked.id,"Активная бронь №22");
   cancelReplyFailure=false;
   assertClearedBooking(22,"after committed cancellation with final error");
   for(const id of ["notice","messages"]){
    visibleText(id,"BOOKING_CANCELLED_REPLY_FAILED");visibleText(id,"Бронь отменена");
    visibleText(id,"не повторяйте отмену");
   }
   visibleText("cost","0,06 ₽");
   el("new-chat").click();await idle();
   assert(!el("booking-status").textContent.includes("отменена"),"new dialog reused cancellation");
   selectFixtureDialog(booked.id);await idle();
   assertClearedBooking(22,"after reopening committed cancellation with error");
   visibleText("messages","не повторяйте отмену");visibleText("cost","0,06 ₽");
   assert(count("/api/dialogs/turn","POST")===before+3,"unexpected paid replay after cancellation error");
   bookingFlow=false;
  });
  await step("journal read on expansion, literal JSON, paging and error",async()=>{
   nav("settings").click();await idle();
   assert(!calls.some(x=>x.url.startsWith("/api/settings/journal?")),"closed journal loaded");
   el("journal-panel").open=true;el("journal-panel").dispatchEvent(new Event("toggle"));await idle();
   visibleText("journal-events","<b>literal text</b>");status("journal-status","success");
   assert(el("journal-events").children.length===0,"journal created HTML elements");
   visibleText("journal-status","Страница 1 из 3");visibleText("journal-status","Всего событий: 41");
   assert(el("journal-prev").disabled&&!el("journal-next").disabled,"first page boundaries");
   assert(el("journal-export").tagName==="A"&&el("journal-export").hasAttribute("href"),"export link missing");
   el("journal-next").click();await idle();
   visibleText("journal-events","second page");visibleText("journal-status","Страница 2 из 3");
   el("journal-last").click();await idle();visibleText("journal-events","last page");
   assert(el("journal-next").disabled&&el("journal-last").disabled,"last page boundaries");
   el("journal-page").value="1";el("journal-go").click();await idle();visibleText("journal-events","literal text");
   el("journal-next").click();await idle();el("journal-prev").click();await idle();visibleText("journal-events","literal text");
   el("journal-page").value="99";el("journal-go").click();await idle();status("journal-status","error");
   el("journal-last").click();await idle();el("journal-refresh").click();await idle();
   visibleText("journal-status","Страница 1 из 3");
   journalFail=true;el("journal-refresh").click();await idle();
   status("journal-status","error");assert(!el("journal-events").textContent,"stale journal shown after error");
   journalFail=false;el("journal-first").click();await idle();
   visibleText("journal-events","literal text");
   el("journal-panel").open=false;el("journal-panel").dispatchEvent(new Event("toggle"));
   assert(!el("journal-events").textContent,"journal retained after close");
  });
  await step("late journal response cannot reappear after navigation",async()=>{
   const beforeTurns=count("/api/dialogs/turn","POST");
   const beforeReads=count("/api/settings/journal?page=1","GET");
   assert(!el("settings").hidden&&el("chat").hidden,"scenario must start in settings");
   journalRelease=null;journalHold=true;
   el("journal-panel").open=true;
   // Native details emits its own toggle in a browser. The Node DOM
   // model has no native details behavior and needs an explicit event.
   if(typeof HTMLDetailsElement==="undefined")el("journal-panel").dispatchEvent(new Event("toggle"));
   await idle();
   assert(typeof journalRelease==="function","journal request not pending");
   assert(count("/api/settings/journal?page=1","GET")===beforeReads+1,"expected one pending journal read");
   status("journal-status","pending");
   const release=journalRelease;
   const target=dialogs[0];
   assert(target&&el("chat-list").children[0]&&!el("chat-list").children[0].children[0].disabled,"existing dialog navigation unavailable");
   // Chat is opened by selecting an existing dialog, not by a nonexistent
   // .pages button[data-view="chat"]. Use the same real control as the user.
   selectFixtureDialog(target.id);await idle();
   assert(el("settings").hidden&&!el("chat").hidden&&!el("context-panel").hidden,"navigation to existing dialog did not happen");
   assert(el("app-shell").dataset.view==="chat","wrong view after navigation");
   status("journal-status","idle");
   journalHold=false;release();await idle();
   assert(!el("journal-events").textContent,"late response repopulated closed settings");
   status("journal-status","idle");
   assert(el("journal-next").disabled,"late response enabled paging");
   assert(!el("journal-first").disabled&&!el("journal-refresh").disabled,"controls remained pending");
   // Positive control: the viewer still loads a fresh page on return.
   nav("settings").click();await idle();
   assert(!el("settings").hidden,"settings did not reopen");
   assert(count("/api/settings/journal?page=1","GET")===beforeReads+2,"fresh read missing on return");
   visibleText("journal-events","literal text");status("journal-status","success");
   assert(count("/api/dialogs/turn","POST")===beforeTurns,"navigation or journal read triggered a paid turn");
   el("journal-panel").open=false;
   if(typeof HTMLDetailsElement==="undefined")el("journal-panel").dispatchEvent(new Event("toggle"));
   await idle();
   assert(!el("journal-events").textContent,"journal retained after final close");
  });
  await step("journal clear requires confirmation and refreshes only journal",async()=>{
   const before=count("/api/settings/journal/clear","POST"),turns=count("/api/dialogs/turn","POST");
   el("journal-panel").open=true;
   if(typeof HTMLDetailsElement==="undefined")el("journal-panel").dispatchEvent(new Event("toggle"));
   await idle();visibleText("journal-events","literal text");
   const confirmBefore=confirmations.length,oldText=el("journal-events").textContent;
   const oldReads=calls.filter(x=>x.url.startsWith("/api/settings/journal?")).length;
   // Prior paid/key consent remains true; journal consent must stay false.
   assert(probeConsent===true&&keyConsent===true,"independent consent precondition");
   clearConsent=false;el("journal-clear").click();await idle();
   assert(confirmations.length===confirmBefore+1&&confirmations.at(-1).kind==="journal"&&confirmations.at(-1).accepted===false,"journal confirmation was not independently declined");
   assert(count("/api/settings/journal/clear","POST")===before,"cancel sent destructive request");
   assert(!journalCleared&&el("journal-events").textContent===oldText&&calls.filter(x=>x.url.startsWith("/api/settings/journal?")).length===oldReads,"decline changed journal or triggered refresh");
   status("journal-status","success");
   clearConsent=true;clearFail=true;el("journal-clear").click();await idle();
   assert(confirmations.length===confirmBefore+2&&confirmations.at(-1).kind==="journal"&&confirmations.at(-1).accepted===true,"failed clear did not request consent");
   assert(count("/api/settings/journal/clear","POST")===before+1&&!journalCleared,"failed clear was not isolated");
   status("journal-status","error");visibleText("journal-status","Очистка недоступна");
   clearFail=false;el("journal-clear").click();await idle();
   assert(confirmations.length===confirmBefore+3&&confirmations.at(-1).kind==="journal"&&confirmations.at(-1).accepted===true,"successful clear did not request consent again");
   status("journal-status","success");visibleText("journal-events","cleared");
   visibleText("journal-status","Всего событий: 1");
   assert(!el("journal-events").textContent.includes("literal text"),"old journal retained");
   assert(count("/api/settings/journal/clear","POST")===before+2,"unexpected clear count");
   assert(count("/api/dialogs/turn","POST")===turns,"clear triggered paid turn");
   el("journal-panel").open=false;
   if(typeof HTMLDetailsElement==="undefined")el("journal-panel").dispatchEvent(new Event("toggle"));
   await idle();
  });
  const micClick=async()=>{el("mic").click();await idle();};
  const typeDraft=text=>{el("message").value=text;el("message").dispatchEvent(new Event("input",{bubbles:true}));};
  const submitDraft=async()=>{el("composer").dispatchEvent(new Event("submit",{bubbles:true}));await idle();};
  const tracksReleased=()=>streams.every(s=>s.track.stopped);
  const newVoiceDialog=async()=>{el("new-chat").click();await idle();return dialogs[0].id;};
  await step("direct microphone, two editable fragments and one text turn",async()=>{
   const ident=await newVoiceDialog(),before=sttCalls.length,turnBefore=turnTexts.length,perm=permissionCount;
   assert(!el("mic").disabled&&el("send").disabled,"empty composer or mic wrong");
   assert(!el("start-session")&&!el("end-session")&&!el("session-state"),"redundant session controls remain");
   assert(permissionCount===perm&&sttCalls.length===before,"opening dialog requested audio");
   typeDraft("Мой текст");sttQueue=["первый фрагмент","второй фрагмент"];
   await micClick();assert(recorders.at(-1).state==="recording"&&!streams.at(-1).track.stopped,"capture did not begin");
   assert(sttCalls.length===before&&turnTexts.length===turnBefore,"record start made paid request");
   visibleText("voice-status","Записываю");
   await micClick();
   assert(el("message").value==="Мой текст первый фрагмент"&&sttCalls.length===before+1&&turnTexts.length===turnBefore,"first fragment not appended or LLM sent");
   assert(tracksReleased(),"microphone retained after first fragment");visibleText("cost","0,02 ₽");
   typeDraft("Исправленный первый");
   await micClick();await micClick();
   assert(el("message").value==="Исправленный первый второй фрагмент"&&sttCalls.length===before+2,"second fragment or edit lost");
   visibleText("cost","0,04 ₽");
   await submitDraft();
   assert(turnTexts.length===turnBefore+1&&turnTexts.at(-1).dialogId===ident&&turnTexts.at(-1).text==="Исправленный первый второй фрагмент","wrong final text or dialog");
   assert(sttCalls.length===before+2&&typeof releaseTurn==="function","ready fragments repeated or turn missing");
   releaseTurn();releaseTurn=null;await idle();
   visibleText("messages","Исправленный первый второй фрагмент");visibleText("cost","0,05 ₽");
   assert(tracksReleased()&&el("message").value==="","audio/draft retained after send");
   window.dispatchEvent(new Event("pagehide"));await idle();
   assert(!el("messages").textContent.includes("Мой текст первый фрагмент"),"uncorrected transcript became user turn");
  });
  await step("send during recording waits for recognition, including empty draft",async()=>{
   const ident=await newVoiceDialog(),before=sttCalls.length,turnBefore=turnTexts.length;
   sttQueue=["текст после остановки"];holdStt=true;releaseStt=null;
   await micClick();assert(!el("send").disabled,"send disabled during recording");
   await submitDraft();assert(sttCalls.length===before+1&&turnTexts.length===turnBefore&&typeof releaseStt==="function","turn did not wait for STT");
   assert(el("send").disabled&&el("mic").disabled&&tracksReleased(),"duplicate allowed or tracks retained");
   holdStt=false;releaseStt();releaseStt=null;await idle();
   assert(turnTexts.length===turnBefore+1&&turnTexts.at(-1).text==="текст после остановки"&&turnTexts.at(-1).dialogId===ident,"auto-submit incorrect");
   assert(typeof releaseTurn==="function","turn not dispatched");
   releaseTurn();releaseTurn=null;await idle();
   assert(sttCalls.length===before+1&&el("message").value==="","duplicate STT or draft retained");
  });
  await step("send while STT pending preserves edits and waits exactly once",async()=>{
   await newVoiceDialog();const before=sttCalls.length,turnBefore=turnTexts.length;
   sttQueue=["конец"];holdStt=true;releaseStt=null;
   typeDraft("начало");await micClick();await micClick();
   assert(typeof releaseStt==="function"&&sttCalls.length===before+1&&turnTexts.length===turnBefore,"STT not pending");
   typeDraft("исправлено");await submitDraft();await submitDraft();
   assert(turnTexts.length===turnBefore&&el("send").disabled,"pending send repeated or premature");
   holdStt=false;releaseStt();releaseStt=null;await idle();
   assert(turnTexts.length===turnBefore+1&&turnTexts.at(-1).text==="исправлено конец","pending edit or order lost");
   releaseTurn();releaseTurn=null;await idle();
  });
  await step("STT error and mismatched response retain draft, cost and no automatic turn",async()=>{
   await newVoiceDialog();const before=sttCalls.length,turnBefore=turnTexts.length;
   failStt=true;typeDraft("сохранить черновик");await micClick();await submitDraft();
   visibleText("voice-status","Ошибка STT");visibleText("voice-status","Проверьте подключение и API-ключ");
   assert(el("message").value==="сохранить черновик"&&turnTexts.length===turnBefore&&sttCalls.length===before+1,"error sent or lost draft");
   visibleText("cost","0,02 ₽");assert(tracksReleased()&&!el("mic").disabled,"error did not release recording");
   failStt=false;wrongSttId=true;await micClick();await submitDraft();
   visibleText("voice-status","Некорректный ответ");
   assert(el("message").value==="сохранить черновик"&&turnTexts.length===turnBefore&&sttCalls.length===before+2,"foreign response accepted");
   wrongSttId=false;
  });
  await step("permission denial, unsupported format, empty/oversized capture and recorder error are local",async()=>{
   await newVoiceDialog();const before=sttCalls.length,turnBefore=turnTexts.length,perm=permissionCount;
   typeDraft("ручной текст");denyMic=true;await micClick();denyMic=false;
   visibleText("voice-status","доступ к микрофону запрещён");
   unsupportedMedia=true;await micClick();unsupportedMedia=false;
   visibleText("voice-status","не поддерживает");assert(permissionCount===perm+1,"unsupported format requested permission");
   emptyCapture=true;await micClick();await micClick();emptyCapture=false;
   visibleText("voice-status","запись пуста");
   oversizeCapture=true;await micClick();await micClick();oversizeCapture=false;
   visibleText("voice-status","8 МиБ");
   await micClick();recorders.at(-1).onerror();await idle();
   visibleText("voice-status","запись прервана");
   assert(el("message").value==="ручной текст"&&sttCalls.length===before&&turnTexts.length===turnBefore&&tracksReleased(),"local capture failure leaked or sent");
   assert(!el("send").disabled,"text fallback blocked");
  });
  await step("pagehide and navigation discard unsent capture and stale permission",async()=>{
   await newVoiceDialog();const before=sttCalls.length,turnBefore=turnTexts.length;
   typeDraft("черновик");await micClick();window.dispatchEvent(new Event("pagehide"));await idle();
   assert(tracksReleased()&&sttCalls.length===before&&el("message").value==="черновик","pagehide sent audio or lost draft");
   await micClick();nav("settings").click();await idle();
   assert(tracksReleased()&&sttCalls.length===before&&!el("settings").hidden,"leaving chat failed to discard recording");
   selectFixtureDialog(dialogs[0].id);await idle();
   holdMic=true;releaseMic=null;await micClick();
   assert(typeof releaseMic==="function","permission not pending");
   el("new-chat").click();await idle();typeDraft("другой диалог");
   holdMic=false;releaseMic();releaseMic=null;await idle();
   assert(tracksReleased()&&sttCalls.length===before&&turnTexts.length===turnBefore&&el("message").value==="другой диалог","late microphone permission escaped old session");
   assert(!el("mic").disabled,"late permission left controls blocked");
  });
  await step("late STT after navigation or pagehide cannot leak text or auto-send",async()=>{
   const ident=await newVoiceDialog(),before=sttCalls.length,turnBefore=turnTexts.length;
   sttQueue=["старый голос"];holdStt=true;releaseStt=null;
   await micClick();await submitDraft();assert(typeof releaseStt==="function","STT not pending");
   el("new-chat").click();await idle();typeDraft("новый черновик");
   assert(el("mic").disabled&&el("send").disabled,"new paid call allowed while old recognition pending");
   holdStt=false;releaseStt();releaseStt=null;await idle();
   assert(el("message").value==="новый черновик"&&turnTexts.length===turnBefore&&sttCalls.length===before+1,"old STT leaked or auto-sent");
   assert(!el("send").disabled&&tracksReleased(),"controls not restored after stale response");
   assert(dialogs.find(d=>d.id===ident).turns.length===0,"old dialog turn created without consent");
   selectFixtureDialog(ident);await idle();visibleText("cost","0,02 ₽");
   sttQueue=["после завершения"];holdStt=true;releaseStt=null;
   typeDraft("сохранённый ввод");await micClick();await submitDraft();window.dispatchEvent(new Event("pagehide"));await idle();
   holdStt=false;releaseStt();releaseStt=null;await idle();
   assert(el("message").value==="сохранённый ввод"&&turnTexts.length===turnBefore&&sttCalls.length===before+2,"ended session accepted stale text or auto-sent");
   assert(tracksReleased(),"pagehide retained audio resources");
  });
  await step("overlength combined transcript is not truncated or sent; pagehide releases capture",async()=>{
   await newVoiceDialog();const before=sttCalls.length,turnBefore=turnTexts.length;
   typeDraft("я".repeat(3999));sttQueue=["два"];await micClick();await submitDraft();
   assert(el("message").value==="я".repeat(3999)+" два"&&el("send").disabled,"overflow silently truncated or send enabled");
   visibleText("voice-status","4000");assert(turnTexts.length===turnBefore&&sttCalls.length===before+1,"overlong text auto-sent");
   typeDraft("короткий");assert(!el("send").disabled,"edit did not restore send");
   await micClick();window.dispatchEvent(new Event("pagehide"));await idle();
   assert(tracksReleased()&&sttCalls.length===before+1&&turnTexts.length===turnBefore,"pagehide sent audio or retained microphone");
  });
  const setSpeech=async(model,voice)=>{
   nav("settings").click();await idle();select(model);
   el("voice").value=voice||"";el("voice").dispatchEvent(new Event("change",{bubbles:true}));
   el("save-models").click();await idle();status("models-status","success");
   assert(server.models.tts===model&&server.models.voice===(voice||null),"voice assignment not persisted");
   selectFixtureDialog(dialogs[0].id);await idle();
  };
  const makeSpeechTurn=async(text)=>{
   await newVoiceDialog();typeDraft(text);await submitDraft();
   assert(typeof releaseTurn==="function","turn not dispatched");
   releaseTurn();releaseTurn=null;await idle();
  };
  await step("TTS model candidate selection and off never synthesizes",async()=>{
   await setSpeech("mai","ru-RU-Lev:MAI-Voice-2-Flash");
   nav("settings").click();await idle();
   assert(el("voice").value==="ru-RU-Lev:MAI-Voice-2-Flash","voice selection not restored");
   assert(!Array.from(el("tts").children).some(option=>["flash","lite"].includes(option.value)),"retired models are selectable");
   select("off");assert(el("voice").disabled,"off did not disable voice");
   el("save-models").click();await idle();selectFixtureDialog(dialogs[0].id);await idle();
   const n=speechCalls.length;
   await makeSpeechTurn("Текст без озвучивания");
   assert(speechCalls.length===n&&!el("mic").disabled&&urls.size===0,"off requested speech");
  });
  await step("TTS text waits for speech, cost, mic lock and end release",async()=>{
   await setSpeech("mai","ru-RU-Masha:MAI-Voice-2-Flash");const n=speechCalls.length,turnBefore=turnTexts.length;
   holdSpeech=true;releaseSpeech=null;
   await makeSpeechTurn("Озвучить ответ");
   assert(!el("messages").children.at(-1).textContent.includes("Уточните время визита."),"answer released before audio");
   assert(speechCalls.length===n+1&&typeof releaseSpeech==="function"&&el("mic").disabled&&el("send").disabled,"speech not pending or controls unlocked");
   assert(players.length===0||players.every(p=>p.paused),"play started before response");
   holdSpeech=false;releaseSpeech();releaseSpeech=null;await idle();
   visibleText("messages","Уточните время визита.");
   assert(urls.size===1&&!players.at(-1).paused&&el("mic").disabled,"audio not playing or microphone enabled");
   visibleText("cost","0,03 ₽");visibleText("voice-status","Озвучиваю");
   players.at(-1).onended();await idle();
   assert(urls.size===0&&players.at(-1).paused&&!el("mic").disabled&&turnTexts.length===turnBefore+1,"end did not release audio or duplicate turn");
   const before=speechCalls.length;
   selectFixtureDialog(dialogs[0].id);await idle();assert(speechCalls.length===before,"history replayed speech");
  });
  await step("autoplay denial uses in-memory playback without another paid request",async()=>{
   await setSpeech("mai","ru-RU-Lev:MAI-Voice-2-Flash");const before=speechCalls.length;
   autoplayDenied=true;await makeSpeechTurn("Браузер блокирует автовоспроизведение");
   assert(!el("speech-play").hidden&&!el("speech-play").disabled&&urls.size===1,"manual playback not offered");
   autoplayDenied=false;el("speech-play").click();await idle();
   assert(!players.at(-1).paused&&el("speech-play").hidden&&speechCalls.length===before+1,"manual play repeated synthesis");
   el("speech-stop").click();await idle();
   assert(urls.size===0&&players.at(-1).paused&&!el("mic").disabled,"stop failed to release audio");
  });
  await step("TTS error and late response do not repeat or leak text/audio",async()=>{
   await setSpeech("mai","ru-RU-Masha:MAI-Voice-2-Flash");
   const n=speechCalls.length,turnBefore=turnTexts.length;
   speechFail=true;await makeSpeechTurn("Ошибка озвучки");speechFail=false;
   visibleText("voice-status","Ошибка TTS");visibleText("messages","Уточните время визита.");visibleText("cost","0,03 ₽");
   assert(urls.size===0&&!el("mic").disabled&&speechCalls.length===n+1&&turnTexts.length===turnBefore+1,"error retried or erased text");
   holdSpeech=true;releaseSpeech=null;await makeSpeechTurn("Поздний ответ");
   assert(typeof releaseSpeech==="function","speech not pending");
   el("new-chat").click();await idle();typeDraft("Новый черновик");
   assert(el("mic").disabled&&el("send").disabled,"new model call allowed during pending speech");
   holdSpeech=false;releaseSpeech();releaseSpeech=null;await idle();
   assert(urls.size===0&&el("message").value==="Новый черновик"&&!el("mic").disabled&&speechCalls.length===n+2,"late speech leaked");
   await makeSpeechTurn("Озвучивание перед выходом");
   assert(urls.size===1,"speech did not play");
   window.dispatchEvent(new Event("pagehide"));await idle();
   assert(urls.size===0&&players.at(-1).paused,"pagehide retained audio");
  });
  await step("stop exact generation, no automatic retry and restore controls",async()=>{
   el("new-chat").click();await idle();
   const before=turnTexts.length,stopBefore=count("/api/dialogs/turn/stop","POST"),speechBefore=speechCalls.length;
   el("message").value="Остановить этот запрос";
   el("message").dispatchEvent(new Event("input",{bubbles:true}));
   el("composer").dispatchEvent(new Event("submit",{bubbles:true}));await idle();
   assert(typeof releaseTurn==="function","turn not pending");
   assert(!el("generation-controls").hidden&&!el("stop-generation").disabled,"stop not accessible while pending");
   visibleText("generation-elapsed","Прошло");
   el("stop-generation").click();el("stop-generation").click();await idle();
   assert(count("/api/dialogs/turn/stop","POST")===stopBefore+1,"duplicate stop");
   assert(turnTexts.length===before+1&&speechCalls.length===speechBefore,"stop repeated generation or speech");
   assert(el("generation-controls").hidden&&el("stop-generation").disabled&&!el("message").disabled,"stop controls not reset");
   visibleText("messages","Генерация остановлена пользователем");
   visibleText("notice","Генерация остановлена пользователем");
  });
  await step("independent cascade and realtime selections survive navigation",async()=>{
   nav("settings").click();await idle();
   el("tts-provider").value="yandex";el("tts-provider").dispatchEvent(new Event("change"));
   el("yandex-voice").value="alena";
   el("live-provider").value="yandex";el("live-provider").dispatchEvent(new Event("change"));
   el("live-voice").value="filipp";
   el("save-live").click();await idle();
   assert(el("yandex-voice").value==="alena"&&el("tts-provider").value==="yandex","lost cascade draft");
   el("save-models").click();await idle();
   assert(server.models.llm_provider==="polza"&&server.models.stt_provider==="polza","changed Polza selections");
   assert(server.models.tts_provider==="yandex"&&server.models.yandex_voice==="alena","wrong TTS settings");
   assert(liveConfig.voice==="filipp"&&liveConfig.provider==="yandex","cascade overwrote realtime");
   el("chat-list").children[0].children[0].click();await idle();
  });
  await step("phone in composer switches live mode, locks text and preserves draft",async()=>{
   nav("settings").click();await idle();
   el("chat-list").children[0].children[0].click();await idle();
   typeDraft("Сохранённый черновик");
   const phone=el("live-toggle"),proto=window.LiveConversation.prototype;
   const start=proto.start,stop=proto.stop;
   assert(phone.parentElement===el("composer"),"phone must be beside message input");
   assert(Array.from(phone.children).some(c=>c.tagName.toLowerCase()==="svg"),"phone icon missing");
   const before=turnTexts.length;
   proto.start=async function(){this.active=true;this.update("Живой разговор включён");};
   proto.stop=async function(){this.active=false;this.update("Разговор завершён");};
   try{
    assert(!phone.disabled,"live mode should be available for Yandex");
    phone.click();await idle();
    assert(el("message").disabled&&el("mic").disabled&&el("send").disabled,"live must lock sequential input");
    assert(!phone.disabled&&phone.getAttribute("aria-pressed")==="true","hang up must remain available");
    assert(phone.getAttribute("aria-label")==="Завершить живой разговор","hang-up accessible label missing");
    el("composer").dispatchEvent(new Event("submit",{bubbles:true}));await idle();
    assert(turnTexts.length===before,"live mode submitted sequential request");
    phone.click();await idle();
    assert(!el("message").disabled&&!el("mic").disabled&&!el("send").disabled,"hang up must restore input");
    assert(el("message").value==="Сохранённый черновик","call erased draft");
    assert(phone.getAttribute("aria-pressed")==="false","phone did not return to idle");
    assert(phone.children.length>0,"state updates removed phone SVG");
   }finally{proto.start=start;proto.stop=stop;activeProvider="polza";}
  });
  await step("rename, cancel deletion, delete current and last dialog",async()=>{
   const actions=()=>el("chat-list").children[0].children;
   const oldConfirm=window.confirm,oldPrompt=window.prompt;
   try{
    window.prompt=()=>"  Столик в пятницу  ";
    actions()[1].click();await idle();
    assert(el("chat-title").textContent==="Столик в пятницу","title not updated");
    const before=dialogs.length;
    window.confirm=()=>false;
    actions()[2].click();await idle();
    assert(dialogs.length===before&&count("/api/dialogs/delete","POST")===0,"decline ignored");
    window.confirm=()=>true;
    for(let i=before;i>0;i--){
     actions()[2].click();await idle();
     assert(dialogs.length===i-1,"wrong dialog count");
     if(dialogs.length)assert(el("chat-title").textContent===dialogs[0].title,"wrong next dialog");
    }
    assert(el("message").disabled&&!el("new-chat").disabled,"empty state failed");
   }finally{window.confirm=oldConfirm;window.prompt=oldPrompt;}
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
