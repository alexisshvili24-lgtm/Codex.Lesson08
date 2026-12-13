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
  model_calls_enabled:true
 });
 const server=initial(), calls=[];
 const zero=()=>({actual_rub:"0",estimated_rub:"0",total_rub:"0",unknown_count:0,count:0});
 const emptySlots=()=>({name:null,guests:null,weekday:null,day_offset:null,start_hour:null,end_hour:null,duration_hours:null});
 const dialogs=[{id:"a".repeat(32),title:"Столик на среду",slots:{...emptySlots(),weekday:2,day_offset:1,guests:4,start_hour:18,end_hour:20,duration_hours:2},
  availability_checked:true,reservation:null,costs:zero(),turns:[{turn_id:"b".repeat(32),user_text:"Столик на среду",reply_text:"Учебная синтетическая реплика",state:"completed",error_code:null}]}];
 let prompt="Первоначальный учебный промпт",releaseTurn=null,failTurn=false,turnKeyError=null,bookingFlow=false;
 let cancelReplyFailure=false,nextReservationId=21,lastTurnDialogId=null;
 let failCheck=false, failTransport=false, pending=null, holdCheck=false, failModels=false, consent=true, releaseProbe=null;
 let journalFail=false,journalRelease=null,journalHold=false;
 const copy=v=>JSON.parse(JSON.stringify(v));
 const reply=(ok,data)=>({ok,json:async()=>ok?{ok:true,data:copy(data)}:{ok:false,error:{message:data}}});
 window.fetch=async (url,options={})=>{
  const method=options.method||"GET";
  calls.push({url,method});
  if(url.startsWith("/api/settings/journal?")&&method==="GET"){
   const offset=Number(new URLSearchParams(url.split("?")[1]).get("offset"));
   if(journalHold)await new Promise(resolve=>{journalRelease=resolve;});
   if(journalFail)return reply(false,"Журнал недоступен.");
   return reply(true,{offset,events:[{component:"fixture",request:{text:offset?"second page":"<b>literal text</b>"}}],next_offset:offset?null:20});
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
  if(url==="/api/dialogs/get"&&method==="POST"){
   const d=dialogs.find(x=>x.id===JSON.parse(options.body).dialog_id);
   return d?reply(true,d):reply(false,"Диалог не найден.");
  }
  if(url==="/api/prompt"&&method==="GET")return reply(true,{text:prompt});
  if(url==="/api/prompt"&&method==="PUT"){
   prompt=JSON.parse(options.body).text;return reply(true,{text:prompt});
  }
  if(url==="/api/dialogs/turn"&&method==="POST"){
   const data=JSON.parse(options.body),d=dialogs.find(x=>x.id===data.dialog_id);
   if(!d||!data.text||!data.turn_id)throw Error("Invalid dialog POST");
   const confirming=bookingFlow&&data.text==="Подтверждаю";
   const cancelling=bookingFlow&&data.text==="Отмени бронь";
   if(cancelling&&!d.reservation)throw Error("No active reservation to cancel");
   if(bookingFlow&&confirming&&(!d.proposal||data.proposal_id!==d.proposal.id))throw Error("Missing exact proposal ID");
   if(bookingFlow&&!confirming&&data.proposal_id!==null)throw Error("New dialog reused an old proposal ID");
   const t={turn_id:data.turn_id,user_text:data.text,reply_text:null,state:"pending",error_code:null};
   d.turns.push(t);if(d.title==="Новый диалог")d.title=data.text.slice(0,80);
   // Match the real store: list is ordered by most recently updated dialog.
   dialogs.splice(dialogs.indexOf(d),1);dialogs.unshift(d);lastTurnDialogId=d.id;
   let index=0;
   const packet=event=>({done:false,value:new TextEncoder().encode(JSON.stringify(event)+"\n")});
   return {ok:true,headers:{get:()=>"application/x-ndjson"},body:{getReader:()=>({
    async read(){
     switch(index++){
      case 0:return packet({type:"accepted",turn_id:data.turn_id});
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
       const n=bookingFlow?d.costs.count+1:1,amount=(n/100).toFixed(2);
       d.costs={...zero(),actual_rub:amount,total_rub:amount,count:n};
       return packet({type:"cost",dialog_cost:copy(d.costs),totals:copy(d.costs)});
      case 3:
       if(turnKeyError==="LLM_INVALID_KEY"){
        t.state="error";t.error_code=turnKeyError;index=5;
        return packet({type:"error",code:turnKeyError,message:"Polza отклонила API-ключ."});
       }
       return packet({type:"text",text:"Уточните"});
      case 4:await new Promise(resolve=>{releaseTurn=resolve;});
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
       return packet({type:"result",dialog:copy(d),text_updates:2});
      default:return {done:true};
     }
    },cancel:async()=>{},releaseLock:()=>{}
   })}};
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
  await step("global prompt save and reload without model call",async()=>{
   nav("prompt").click();await idle();
   assert(el("prompt-text").value==="Первоначальный учебный промпт","prompt not loaded");
   el("prompt-text").value="Изменённый учебный промпт";
   el("prompt-text").dispatchEvent(new Event("input",{bubbles:true}));
   el("save-prompt").click();await idle();status("prompt-status","success");
   nav("settings").click();await idle();nav("prompt").click();await idle();
   assert(el("prompt-text").value==="Изменённый учебный промпт","saved prompt not restored");
   assert(count("/api/dialogs/turn","POST")===0,"prompt caused paid call");
  });
  await step("real dialog submit stream cost and isolation",async()=>{
   el("chat-list").children[0].click();await idle();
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
   el("chat-list").children[1].click();await idle();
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
    el("chat-list").children[0].click();await idle();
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
   nav("settings").click();await idle();el("chat-list").children[0].click();await idle();
   visibleText("booking-status","Ожидает подтверждения");
   await submit("Подтверждаю");
   visibleText("booking-status","Активная бронь №21");visibleText("booking","№ 2");
   visibleText("booking","Анна");visibleText("booking","21:00");visibleText("messages","Бронь №21 создана.");
   visibleText("cost","0,02 ₽");
   assert(count("/api/dialogs/turn","POST")===before+2,"duplicate or missing confirmation POST");
   el("new-chat").click();await idle();
   assert(!el("booking-status").textContent.includes("Активная бронь"),"new dialog reused confirmed reservation");
   el("chat-list").children[1].click();await idle();
   visibleText("booking-status","Активная бронь №21");visibleText("booking","№ 2");
   bookingFlow=false;
  });
  function selectFixtureDialog(id){
   const index=dialogs.findIndex(d=>d.id===id);
   assert(index>=0,"target dialog missing from fixture list");
   el("chat-list").children[index].click();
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
   el("journal-next").click();await idle();
   visibleText("journal-events","second page");assert(el("journal-next").disabled,"end cursor still enabled");
   journalFail=true;el("journal-refresh").click();await idle();
   status("journal-status","error");assert(!el("journal-events").textContent,"stale journal shown after error");
   journalFail=false;el("journal-first").click();await idle();
   visibleText("journal-events","literal text");
   el("journal-panel").open=false;el("journal-panel").dispatchEvent(new Event("toggle"));
   assert(!el("journal-events").textContent,"journal retained after close");
  });
  await step("late journal response cannot reappear after navigation",async()=>{
   const beforeTurns=count("/api/dialogs/turn","POST");
   const beforeReads=count("/api/settings/journal?offset=0","GET");
   assert(!el("settings").hidden&&el("chat").hidden,"scenario must start in settings");
   journalRelease=null;journalHold=true;
   el("journal-panel").open=true;
   // Native details emits its own toggle in a browser. The Node DOM
   // model has no native details behavior and needs an explicit event.
   if(typeof HTMLDetailsElement==="undefined")el("journal-panel").dispatchEvent(new Event("toggle"));
   await idle();
   assert(typeof journalRelease==="function","journal request not pending");
   assert(count("/api/settings/journal?offset=0","GET")===beforeReads+1,"expected one pending journal read");
   status("journal-status","pending");
   const release=journalRelease;
   const target=dialogs[0];
   assert(target&&el("chat-list").children[0]&&!el("chat-list").children[0].disabled,"existing dialog navigation unavailable");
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
   assert(count("/api/settings/journal?offset=0","GET")===beforeReads+2,"fresh read missing on return");
   visibleText("journal-events","literal text");status("journal-status","success");
   assert(count("/api/dialogs/turn","POST")===beforeTurns,"navigation or journal read triggered a paid turn");
   el("journal-panel").open=false;
   if(typeof HTMLDetailsElement==="undefined")el("journal-panel").dispatchEvent(new Event("toggle"));
   await idle();
   assert(!el("journal-events").textContent,"journal retained after final close");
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
