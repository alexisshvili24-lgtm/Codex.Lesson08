"use strict";
(() => {
 const byId=id=>document.getElementById(id);
 const node=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;};
 const fields=["Имя","Гостей","День","Начало","Длительность","Окончание","Стол"];
 const weekdays=["Понедельник","Вторник","Среда","Четверг","Пятница","Суббота","Воскресенье"];
 let dialogs=[],activeDialog=null,view="chat",chatBusy=false,promptBusy=false,promptLoaded=false,scheduleRequest=0;
 const input=byId("message"),send=byId("send");
 const mic=byId("mic"),stopGeneration=byId("stop-generation");
 let generation=null;
 function generationControls(){
  byId("generation-controls").hidden=!generation;
  stopGeneration.disabled=!generation||generation.stopping||generation.terminal;
 }
 function generationClock(job){
  if(generation!==job)return;
  byId("generation-elapsed").textContent="Прошло "+Math.floor((Date.now()-job.started)/1000)+" с";
  job.clock=setTimeout(()=>generationClock(job),1000);
 }
 function endGeneration(job){
  clearTimeout(job.clock);clearTimeout(job.watchdog);
  if(generation===job){generation=null;generationControls();}
 }
 async function requestStop(){
  const job=generation;
  if(!job||job.stopping||job.terminal)return;
  job.stopping=true;generationControls();notice("Останавливаю генерацию…");
  const stopController=new AbortController();
  const timeout=setTimeout(()=>stopController.abort(),5000);
  try{
   const response=await fetch("/api/dialogs/turn/stop",{method:"POST",cache:"no-store",
    headers:{"Content-Type":"application/json"},signal:stopController.signal,
    body:JSON.stringify({dialog_id:job.dialogId,turn_id:job.turnId})});
   const payload=await response.json();
   if(!response.ok||!payload.ok||typeof payload.data?.requested!=="boolean")throw Error("Остановка не подтверждена.");
   if(generation===job&&!payload.data.requested){
    job.controller.abort();notice("Остановка не подтверждена сервером. Сверяю сохранённое состояние.");
   }
  }catch(error){
   if(generation===job){job.controller.abort();notice("Остановка не подтверждена сервером. Сверяю сохранённое состояние.");}
  }finally{clearTimeout(timeout);}
 }
 stopGeneration.addEventListener("click",requestStop);
 const dictation={epoch:0,capture:null,permission:null,pending:null};
 const MAX_AUDIO=8*1024*1024,MAX_RECORD_MS=120000;
 const speech={pending:null,player:null};
 const live=new window.LiveConversation(
  message=>{voiceMessage("idle",message);chatControls();},
  dialog=>{
   if(activeDialog?.id===dialog.id){
    dialogs=dialogs.map(item=>item.id===dialog.id?dialog:item);
    showDialog(dialog);
    return true;
   }
   return false;
  },(id,cost)=>{if(activeDialog?.id===id)updateVoiceCost(cost);});
 byId("live-toggle").addEventListener("click",async()=>{
  if(live.active){await live.stop();input.focus();return;}
  if(busy()||!activeDialog||dictation.capture||dictation.pending||speech.player||speech.pending)return;
  await live.start(activeDialog.id);
 });
 window.addEventListener("pagehide",()=>live.stop());
 const recordTypes=["audio/webm;codecs=opus","audio/ogg;codecs=opus","audio/mp4","audio/webm","audio/ogg","audio/wav"];
 const allowedAudio=new Set(["audio/webm","audio/ogg","audio/mp4","audio/wav"]);
 const navigationButtons=document.querySelectorAll(".pages button[data-view]");
 const dialogPaths={list:"/api/dialogs",create:"/api/dialogs",get:"/api/dialogs/get",rename:"/api/dialogs/rename",delete:"/api/dialogs/delete",prompt:"/api/prompt/editor"};
 function notice(text){byId("notice").textContent=text;}
 function busy(){return chatBusy||settingsBusy||promptBusy||providerBusy||live.active;}
 function chatControls(){
  const blocked=busy();
  byId("live-toggle").disabled=!live.active&&(blocked||!activeDialog||liveProvider!=="yandex"
   ||!!dictation.capture||!!dictation.pending||!!speech.player||!!speech.pending);
  const callLabel=live.active?"Завершить живой разговор":"Начать живой разговор с Яндексом";
  byId("live-toggle").setAttribute("aria-label",callLabel);
  byId("live-toggle").setAttribute("title",liveProvider!=="yandex"&&!live.active?
   "Выберите Яндекс в настройках для живого разговора":callLabel);
  byId("live-toggle").setAttribute("aria-pressed",String(live.active));
  generationControls();
  input.disabled=blocked||!activeDialog;
  input.placeholder=live.active?"Идёт живой разговор. Завершите звонок, чтобы написать сообщение.":"Напишите сообщение…";
  dictationControls(blocked);
  byId("new-chat").disabled=blocked;
  navigationButtons.forEach(b=>b.disabled=blocked);
  for(const row of byId("chat-list").children){
   for(const button of row.children)button.disabled=blocked||(button.dataset.action==="delete"&&audioInUse());
  }
  for(const field of promptFields){
   byId(field.input).disabled=blocked||!promptLoaded;
   byId(field.save).disabled=blocked||!promptLoaded||!byId(field.input).value.trim();
  }
 }
 async function dialogRequest(action,method="GET",body){
  const options={method,cache:"no-store"};
  if(body!==undefined){options.headers={"Content-Type":"application/json"};options.body=JSON.stringify(body);}
  const response=await fetch(dialogPaths[action],options);
  const payload=await response.json();
  if(!response.ok||!payload.ok)throw Error(payload.error?.message||"Сервер отклонил запрос.");
  return payload.data;
 }
 function openView(name){
  if(busy())return;
  const entering=view!==name;
  if(entering&&view==="chat"&&name!=="chat")invalidateDictation();
  if(entering&&name!=="settings")resetJournal();
  view=name;["chat","prompt","settings"].forEach(x=>byId(x).hidden=x!==name);
  byId("app-shell").dataset.view=name;byId("context-panel").hidden=name!=="chat";
  navigationButtons.forEach(b=>b.setAttribute("aria-current",String(b.dataset.view===name)));
  if(name==="settings"){if(entering||!settingsData)loadSettings();if(entering&&byId("journal-panel").open)loadJournal(1,true);}else{byId("api-key").value="";byId("yandex-key").value="";}
  if(name==="prompt"&&(entering||!promptLoaded))loadPrompt();
  renderList();const heading=byId(name+"-title");if(heading)heading.focus();
 }
 function audioInUse(){
  return !!(dictation.capture||dictation.pending||dictation.permission||speech.player||speech.pending);
 }
 function chatAction(d,action){
  const deleting=action==="delete";
  const label=deleting?"Удалить диалог":"Переименовать диалог";
  const button=node("button",undefined,"chat-action "+action+"-chat");
  button.type="button";
  button.dataset.action=action;
  button.title=label;
  button.setAttribute("aria-label",label+" «"+d.title+"»");
  button.disabled=busy()||(deleting&&audioInUse());
  const ns="http://www.w3.org/2000/svg";
  const icon=document.createElementNS(ns,"svg"),path=document.createElementNS(ns,"path");
  icon.setAttribute("viewBox","0 0 24 24");
  icon.setAttribute("aria-hidden","true");
  path.setAttribute("d",deleting
   ?"M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7"
   :"M4 16L16 4a2.8 2.8 0 0 1 4 4L8 20l-5 1zM14 6l4 4");
  icon.append(path);
  button.append(icon);
  button.addEventListener("click",()=>manageDialog(d,action));
  return button;
 }
 function renderList(){
  const list=byId("chat-list"),history=list.closest(".history"),scrollTop=history.scrollTop;
  list.replaceChildren();
  for(const d of dialogs){
   const row=node("div",undefined,"chat-row");
   const b=node("button",d.title,"chat-name");
   b.type="button";
   b.title=d.title;
   b.setAttribute("aria-current",String(view==="chat"&&d.id===activeDialog?.id));
   b.disabled=busy();
   b.addEventListener("click",()=>selectChat(d.id));
   row.append(b,chatAction(d,"rename"),chatAction(d,"delete"));
   list.append(row);
  }
  history.scrollTop=scrollTop;
 }
 async function manageDialog(d,action){
  if(busy()||(action==="delete"&&audioInUse()))return;
  const body={dialog_id:d.id};
  const index=dialogs.findIndex(item=>item.id===d.id);
  if(index<0)return;
  const status=byId("history-status");
  status.textContent="";
  if(action==="rename"){
   const value=window.prompt("Название диалога (до 200 символов)",d.title);
   if(value===null||value.trim()===d.title)return;
   body.title=value.trim();
   if(!body.title||Array.from(body.title).length>200){
    status.textContent="Введите название от 1 до 200 символов.";
    return;
   }
  }else{
   const question="Удалить диалог «"+d.title+"» вместе со всеми сообщениями? Восстановить переписку нельзя."
    +"\n\nЕсли есть активная бронь, она останется в расписании. Управлять ею из удалённого чата будет невозможно.";
   if(!window.confirm(question))return;
   body.confirmed=true;
  }
  chatBusy=true;
  chatControls();
  try{
   const saved=await dialogRequest(action,"POST",body);
   if(action==="rename"){
    d.title=saved.title;
    if(activeDialog?.id===d.id){
     activeDialog.title=saved.title;
     byId("chat-title").textContent=saved.title;
    }
    renderList();
    status.textContent="Название сохранено.";
   }else{
    dialogs.splice(index,1);
    status.textContent="Диалог удалён.";
    if(activeDialog?.id===d.id){
     invalidateDictation();
     input.value="";
     showDialog(null);
     notice("Выберите диалог или создайте новый.");
     const next=dialogs[index]||dialogs[index-1];
     if(next){
      showDialog(await dialogRequest("get","POST",{dialog_id:next.id}));
      notice("Готов к вводу.");
     }
    }else renderList();
   }
  }catch(error){status.textContent=error.message||"Не удалось обновить список диалогов.";}
  finally{
   chatBusy=false;
   chatControls();
   const rows=byId("chat-list").children;
   const focused=rows[Math.min(index,rows.length-1)];
   (focused?focused.children[0]:byId("new-chat")).focus();
  }
 }
 // The same formatter is used for the current error and restored history.
 function turnErrorText(code,message){
  const detail=typeof message==="string"&&message.trim()?message:"";
  if(code==="BOOKING_CREATED_REPLY_FAILED")return code+": Бронь создана, но ответ агента не завершён. Проверьте активную бронь в этом диалоге; не повторяйте создание.";
  if(code==="BOOKING_CANCELLED_REPLY_FAILED")return code+": Бронь отменена, но ответ агента не завершён. Проверьте сохранённое состояние диалога; не повторяйте отмену.";
  if(code==="TURN_STOPPED")return "Генерация остановлена пользователем. Возможное списание проверяйте по расходам.";
  if(code==="TURN_TIMEOUT"||code==="LLM_FIRST_RESPONSE_TIMEOUT"||code==="LLM_TIMEOUT")return detail||"Превышено время ожидания модели. Автоматического повтора нет.";
  if(code==="MCP_WRITE_UNKNOWN")return code+": Результат записи не подтверждён. Проверьте состояние брони; не повторяйте операцию.";
  if(code==="MCP_CANCEL_MISMATCH")return code+": "+(detail||"Названный день или время не совпадает с активной бронью. Отмена не выполнена.");
  if(code==="CANCEL_UNCLEAR")return code+": "+(detail||"Не удалось однозначно определить параметры отмены. Уточните команду «Отмени бронь», день и время при необходимости.");
  if(code==="CONFIRMATION_CHANGED"||code==="CONFIRMATION_EXPIRED"||code==="MCP_CONFIRMATION_CHANGED"||code==="MCP_CONFIRMATION_EXPIRED"||code==="MCP_AVAILABILITY_CHANGED"||code==="MCP_NO_AVAILABILITY"||code==="MCP_INVALID_TIME"){
   return code+": "+(detail||"Предложение изменилось или устарело.")+" Запросите новое предложение и подтвердите его.";
  }
  if(code==="KEY_MISSING"||code==="LLM_INVALID_KEY"){
   const reason=detail||(code==="KEY_MISSING"?"API-ключ не настроен.":"Polza отклонила API-ключ.");
   return "Ошибка LLM · "+code+": "+reason+" Проверьте подключение и API-ключ в разделе «Настройки».";
  }
  if(typeof code==="string"&&code){
   const stage=code.startsWith("LLM_")?"Ошибка LLM · ":code.startsWith("MCP_")?"Ошибка MCP · ":"";
   return stage+code+(detail?": "+detail:"");
  }
  return detail||"Откройте диалог повторно, чтобы проверить результат.";
 }
 function renderMessages(){
  const list=byId("messages");list.replaceChildren();
  if(!activeDialog||!activeDialog.turns.length)list.append(node("p",activeDialog?"Новый диалог. Напишите сообщение.":"Создайте новый диалог или откройте сохранённый.","muted"));
  for(const t of activeDialog?.turns||[]){
   const u=node("article",undefined,"message user");u.append(node("strong","Вы"),node("p",t.user_text));list.append(u);
   if(t.state==="completed"){
    const a=node("article",undefined,"message agent");a.append(node("strong","Агент"),node("p",t.reply_text));list.append(a);
   }else{
    const a=node("article",undefined,"message error");a.append(node("strong",t.state==="pending"?"Обработка ещё не подтверждена":"Ошибка обработки"),node("p",turnErrorText(t.error_code)));list.append(a);
   }
  }
  list.scrollTop=list.scrollHeight||0;
 }
 function chatView(){
  const d=activeDialog,actual=d?.reservation,offer=d?.proposal;
  const s=actual?{...actual,duration_hours:actual.end_hour-actual.start_hour}:d?.slots||{};
  const chosenId=actual?.table_id||offer?.arguments?.table_id;
  const knownTables={table_2:{number:1,capacity:2},table_4:{number:2,capacity:4},table_10:{number:3,capacity:10}};
  const fixedTable=knownTables[chosenId]||null;
  return {id:d?.id,status:actual?"Активная бронь №"+actual.reservation_id:offer?"Ожидает подтверждения":d?.availability_checked?"Доступность проверена · бронь не создана":d?.last_cancelled_reservation?"Бронь №"+d.last_cancelled_reservation.reservation_id+" отменена":"Нет новой брони",
    cost:costLabel(d?.costs),day:s.weekday==null?"":weekdays[s.weekday],guests:s.guests??null,
    start:s.start_hour??null,end:s.end_hour??null,checked:!actual&&!!d?.availability_checked,fixedTable,
    facts:[s.name,s.guests==null?null:String(s.guests),s.weekday==null?null:weekdays[s.weekday],
      s.start_hour==null?null:s.start_hour+":00",s.duration_hours==null?null:s.duration_hours+" ч",
      s.end_hour==null?null:s.end_hour+":00",null]};
 }
 function renderFacts(c, selected=null){
 selected=c.fixedTable||selected;
 const facts=byId("booking");facts.replaceChildren();
 fields.forEach((f,i)=>{const d=node("div");d.append(node("dt",f),node("dd",i===6?(selected?"№ "+selected.number+" · "+selected.capacity+" места":"—"):c.facts[i]||"—"));facts.append(d);});
 }
 function interval(start,end){return start+":00–"+end+":00";}
 async function renderContext(){
 const c=chatView(),requestId=++scheduleRequest;
 byId("booking-status").textContent=c.status;byId("cost").textContent=c.cost;
 renderLiveCost(activeDialog?.costs);
 renderFacts(c);
 byId("schedule-day").textContent=c.day||"День не указан";
 const s=byId("schedule"),caption=byId("schedule-caption");s.replaceChildren();
 caption.textContent=c.day?"Загружаю расписание…":"Расписание появится после уточнения дня.";
 if(!c.day)return;
 const weekday=weekdays.indexOf(c.day);
 const params=new URLSearchParams({weekday:String(weekday)});
 if(c.guests!==null)params.set("guests",String(c.guests));
 if(c.checked&&c.start!==null&&c.end!==null){params.set("start_hour",String(c.start));params.set("end_hour",String(c.end));}
 try{
 const response=await fetch("/api/schedule?"+params.toString(),{cache:"no-store"});
 if(!response.ok)throw new Error("Schedule HTTP error");
 const payload=await response.json();
 if(!payload.ok||payload.data.weekday!==weekday||!Array.isArray(payload.data.tables))throw new Error("Schedule response error");
 if(requestId!==scheduleRequest||activeDialog?.id!==c.id)return;
 const data=payload.data,selected=data.tables.find(t=>t.table_id===data.selected_table_id);
 renderFacts(c,selected);
 caption.textContent="12:00–24:00 · расписание из SQLite. ";
 if(!data.tables.length){s.append(node("p","Нет подходящих по вместимости столиков.","muted"));return;}
 for(const t of data.tables){
 const card=node("article",undefined,"table"),head=node("header");
 head.append(node("strong","Стол № "+t.number),node("small",t.capacity+" места"+(t===selected?" · подходит":"")));card.append(head);
 const slots=node("div",undefined,"slots");slots.setAttribute("aria-hidden","true");
 for(let h=data.open_hour;h<data.close_hour;h++){
 const busy=t.busy.some(b=>b.start_hour<=h&&h<b.end_hour);
 const chosen=t===selected&&data.start_hour<=h&&h<data.end_hour;
 slots.append(node("span",undefined,"slot"+(busy?" busy":chosen?" chosen":"")));
 }
 card.append(slots,node("small",t.busy.length?"Занят: "+t.busy.map(b=>interval(b.start_hour,b.end_hour)).join(", "):"Свободен 12:00–24:00"));
 if(t.available!==null)card.append(node("small",(t.available?"Свободен: ":"Недоступен: ")+interval(data.start_hour,data.end_hour)));
 s.append(card);
 }
 if(c.checked&&data.start_hour!==null&&data.selected_table_id===null&&c.guests!==null)s.append(node("p","Нет свободного подходящего столика на весь интервал.","muted"));
 }catch(error){
 if(requestId!==scheduleRequest||activeDialog?.id!==c.id)return;
 s.replaceChildren();renderFacts(c);
 caption.textContent="Не удалось загрузить расписание. Откройте диалог повторно. Доступность не подтверждена.";
 }
 }

 let sttProvider="polza",liveProvider="off",llmProvider="polza",providerBusy=false,routesLoaded=false;
 function showDialog(d){
  activeDialog=d;
  byId("chat-title").textContent=d?.title||"Диалоги";
  renderMessages();renderContext();renderList();chatControls();
 }
 async function loadDialogs(){
  if(busy())return;
  chatBusy=true;chatControls();
  try{
   dialogs=await dialogRequest("list");
   if(dialogs.length)showDialog(await dialogRequest("get","POST",{dialog_id:dialogs[0].id}));
   else showDialog(null);
   notice(dialogs.length?"Готов к вводу. Отправка текста вызывает платный API.":"Создайте новый диалог.");
  }catch(error){notice(error.message||"Не удалось загрузить диалоги.");}
  finally{chatBusy=false;chatControls();}
 }
 async function selectChat(id){
  if(busy())return;
  invalidateDictation();
  chatBusy=true;chatControls();
  try{
   const data=await dialogRequest("get","POST",{dialog_id:id});
   input.value="";
   // Switch only once the selected server snapshot is available.
   showDialog(data);
   notice("Готов к вводу. Отправка текста вызывает платный API.");
  }catch(error){notice(error.message);}
  finally{chatBusy=false;openView("chat");chatControls();}
 }
 async function createDialog(){
  if(busy())return;
  invalidateDictation();
  chatBusy=true;chatControls();
  try{
   const data=await dialogRequest("create","POST",{});
   dialogs.unshift(data);input.value="";showDialog(data);notice("Готов к вводу.");
  }catch(error){notice(error.message);}
  finally{chatBusy=false;openView("chat");chatControls();input.focus();}
 }
 const promptFields=[
  {mode:"sequential",input:"prompt-text",save:"save-prompt"},
  {mode:"realtime",input:"prompt-realtime",save:"save-prompt-realtime"}
 ];
 async function loadPrompt(){
  if(busy())return;
  promptBusy=true;promptLoaded=false;chatControls();
  setStatus("prompt-status","pending","Загружаю промпт…");
  try{
   const data=await dialogRequest("prompt");
   for(const field of promptFields)byId(field.input).value=data[field.mode];
   byId("prompt-sequential-rules").textContent=data.sequential_rules;
   byId("prompt-sequential-final").textContent=data.sequential_final;
   byId("prompt-realtime-rules").textContent=data.realtime_rules;
   byId("prompt-realtime-speech").textContent=data.realtime_speech;
   promptLoaded=true;
   setStatus("prompt-status","idle","Промпт загружен.");
  }catch(error){setStatus("prompt-status","error",error.message);}
  finally{promptBusy=false;chatControls();}
 }
 async function savePrompt(field){
  if(busy()||!promptLoaded)return;
  promptBusy=true;chatControls();setStatus("prompt-status","pending","Сохраняю промпт…");
  try{
   const data=await dialogRequest("prompt","PUT",{mode:field.mode,text:byId(field.input).value});
   byId(field.input).value=data.text;setStatus("prompt-status","success",field.mode==="realtime"?"Промпт Realtime сохранён.":"Промпт последовательного режима сохранён.");
  }catch(error){setStatus("prompt-status","error",error.message);}
  finally{promptBusy=false;chatControls();}
 }
 for(const field of promptFields){
  byId(field.save).addEventListener("click",()=>savePrompt(field));
  byId(field.input).addEventListener("input",chatControls);
 }
 async function submitTurn(){
  if(busy()||!activeDialog||dictation.capture||dictation.pending||speech.pending||speech.player||!input.value.trim()||input.value.length>4000)return;
  const text=input.value.trim(),ident=activeDialog.id,turn_id=crypto.randomUUID().replaceAll("-","");
  const job={dialogId:ident,turnId:turn_id,controller:new AbortController(),started:Date.now(),stopping:false,terminal:false};
  generation=job;generationClock(job);
  // Server owns the 90 s deadline; client allows a short cleanup grace.
  job.watchdog=setTimeout(()=>{if(generation===job&&!job.terminal){job.timedOut=true;job.controller.abort();}},95000);
  chatBusy=true;voiceMessage("idle","");chatControls();notice("Обрабатываю запрос…");
  let accepted=false,terminal=false,reportedError=null,ttsReady=false,ttsNotice=null,waitForSpeech=false;
  let completedDialog=null;
  const epoch=dictation.epoch;
  const list=byId("messages"),bubble=node("article",undefined,"message agent"),body=node("p","");
  const user=node("article",undefined,"message user");user.append(node("strong","Вы"),node("p",text));
  bubble.append(node("strong","Агент"),body);
  const dots=node("span",undefined,"dots");dots.setAttribute("aria-hidden","true");for(let i=0;i<3;i++)dots.append(node("i"));bubble.append(dots);
  list.append(user,bubble);
  list.scrollTop=list.scrollHeight||0;
  try{
   const response=await fetch("/api/dialogs/turn",{method:"POST",cache:"no-store",signal:job.controller.signal,headers:{"Content-Type":"application/json"},
    body:JSON.stringify({dialog_id:ident,turn_id,text,proposal_id:activeDialog.proposal?.id??null})});
   if(!response.ok){const payload=await response.json();throw Error(turnErrorText(payload.error?.code,payload.error?.message||"Реплика отклонена."));}
   if(!response.body||!response.headers.get("content-type")?.startsWith("application/x-ndjson"))throw Error("Сервер не вернул поток диалога.");
   const reader=response.body.getReader(),decoder=new TextDecoder("utf-8",{fatal:true});let buffer="";
   const eventLine=line=>{
    if(!line)return;
    if(terminal)throw Error("Лишнее событие после завершения.");
    const event=JSON.parse(line);
    if(activeDialog?.id!==ident)throw Error("Диалог изменился.");
    if(event.type==="accepted"){
     if(event.turn_id!==turn_id||accepted)throw Error("Некорректное подтверждение реплики.");
     accepted=true;input.value="";waitForSpeech=event.wait_for_tts===true;
    }else if(event.type==="status"||event.type==="reset"){
     if(event.type==="reset")body.textContent="";
     if(!job.stopping)notice(event.message);
    }else if(event.type==="text"){
     if(!waitForSpeech){body.textContent=event.text;list.scrollTop=list.scrollHeight||0;}
    }else if(event.type==="cost"){
     activeDialog.costs=event.dialog_cost;byId("cost").textContent=costLabel(event.dialog_cost);
     settingsData=null; // refresh aggregate after opening settings
    }else if(event.type==="result"){
     if(event.dialog.id!==ident||!accepted)throw Error("Ответ относится к другой реплике.");
     terminal=true;job.terminal=true;generationControls();ttsReady=event.tts_ready===true&&!job.stopping;ttsNotice=event.tts_notice;
     if(ttsReady&&waitForSpeech)completedDialog=event.dialog;
     else{showDialog(event.dialog);notice("Готов к вводу.");}
    }else if(event.type==="error"){
     terminal=true;job.terminal=true;generationControls();reportedError=turnErrorText(event.code,event.message);body.textContent="";
    }else throw Error("Неизвестный тип события диалога.");
   };
   try{
    while(true){
     const {value,done}=await reader.read();
     if(done){buffer+=decoder.decode();break;}
     buffer+=decoder.decode(value,{stream:true});
     if(buffer.length>2000000)throw Error("Слишком большой ответ диалога.");
     const parts=buffer.split("\n");buffer=parts.pop();
     for(const line of parts)eventLine(line);
    }
    if(buffer.trim())eventLine(buffer);
    if(!terminal)throw Error("Поток прерван. Повторно запрос автоматически не отправляется.");
   }finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
  }catch(error){
   reportedError=job.timedOut?"Превышено время ожидания. Сверьте сохранённое состояние; не повторяйте операцию вслепую.":
    job.stopping?"Остановка запрошена; результат не подтверждён. Сверьте сохранённое состояние и расходы.":error.message||"Неизвестный результат реплики.";
  }
  finally{
   job.terminal=true;endGeneration(job);
   // Reload durable server state, including costs after failures/disconnect.
   // Never retry the paid POST automatically or apply a late result elsewhere.
   try{
    const data=await dialogRequest("get","POST",{dialog_id:ident});
    if(activeDialog?.id===ident){
     if(data.turns.some(t=>t.turn_id===turn_id))input.value="";
     if(completedDialog)completedDialog=data;
     else showDialog(data);
    }
    dialogs=await dialogRequest("list");renderList();
   }catch(error){reportedError=(reportedError?reportedError+" ":"")+"Не удалось сверить сохранённую историю. Откройте диалог заново.";}
   if(reportedError)notice(reportedError);
   chatBusy=false;
   if(!reportedError&&ttsReady&&epoch===dictation.epoch&&activeDialog?.id===ident){
    requestSpeech({epoch,dialogId:ident,turnId:turn_id,reveal(){
     if(completedDialog){showDialog(completedDialog);completedDialog=null;notice("Готов к вводу.");}
    }});
   }else{
    if(completedDialog&&activeDialog?.id===ident)showDialog(completedDialog);
    if(!reportedError&&ttsNotice)voiceMessage("error","TTS: "+ttsNotice);
   }
   chatControls();input.focus();
  }
 }
 byId("new-chat").addEventListener("click",createDialog);
 navigationButtons.forEach(b=>b.addEventListener("click",()=>openView(b.dataset.view)));
 input.addEventListener("input",chatControls);
 // A fragment belongs to one dialog and one in-memory session. One active
 // recorder or paid recognition at a time; stop/submit never replays a fragment.
 function isCurrent(job){
  return job.epoch===dictation.epoch&&view==="chat"&&activeDialog?.id===job.dialogId;
 }
 function voiceMessage(state,message){setStatus("voice-status",state,message);}
 function isCurrentSpeech(){
  return !!((speech.pending&&isCurrent(speech.pending))||(speech.player&&isCurrent(speech.player.job)));
 }
 function releaseSpeech(){
  const p=speech.player;
  if(!p)return;
  speech.player=null;
  clearTimeout(p.timer);
  p.audio.onended=p.audio.onerror=null;
  try{p.audio.pause();p.audio.removeAttribute("src");p.audio.load();}catch{}
  window.URL.revokeObjectURL(p.url);
 }
 function finishSpeech(p,state,message){
  if(speech.player!==p)return;
  releaseSpeech();
  if(isCurrent(p.job))voiceMessage(state,message);
  chatControls();
 }
 async function playSpeech(p){
  if(speech.player!==p||!isCurrent(p.job))return;
  p.state="starting";chatControls();
  try{
   await p.audio.play();
   if(speech.player!==p||!isCurrent(p.job))return;
   p.state="playing";voiceMessage("pending","Озвучиваю ответ…");chatControls();
  }catch(error){
   if(speech.player!==p||!isCurrent(p.job))return;
   if(error.name==="NotAllowedError"){
    p.state="waiting";voiceMessage("idle","Браузер заблокировал автовоспроизведение. Нажмите «Воспроизвести ответ».");chatControls();
   }else finishSpeech(p,"error","Ошибка TTS: браузер не смог воспроизвести аудио. Текст ответа сохранён.");
  }
 }
 async function requestSpeech(job){
  speech.pending=job;voiceMessage("pending","Готовлю озвучивание…");chatControls();
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),210000);
  let audioBlob=null;
  try{
   const response=await fetch("/api/dialogs/tts",{method:"POST",cache:"no-store",
    headers:{"Content-Type":"application/json"},body:JSON.stringify({dialog_id:job.dialogId,turn_id:job.turnId}),
    signal:controller.signal});
   if(!response.ok){
    const payload=await response.json();
    throw Error((payload.error?.code||"TTS_HTTP_ERROR")+": "+(payload.error?.message||"Синтез не выполнен."));
   }
   const mime=response.headers.get("content-type")?.split(";")[0];
   if(!["audio/mpeg","audio/wav"].includes(mime)||response.headers.get("x-dialog-id")!==job.dialogId||
      response.headers.get("x-turn-id")!==job.turnId)throw Error("Некорректный аудиоответ.");
   const length=Number(response.headers.get("content-length"));
   if(!Number.isSafeInteger(length)||length<16||length>MAX_AUDIO)throw Error("Недопустимый размер аудио.");
   audioBlob=await response.blob();
   if(audioBlob.size!==length||audioBlob.type!==mime)throw Error("Некорректное аудио.");
   if(!isCurrent(job))return;
   const audio=new window.Audio(),url=window.URL.createObjectURL(audioBlob);
   const p={job,audio,url,state:"starting",timer:null};
   speech.player=p;
   audio.onended=()=>finishSpeech(p,"success","Ответ озвучен.");
   audio.onerror=()=>finishSpeech(p,"error","Ошибка TTS: не удалось воспроизвести аудио. Текст сохранён.");
   p.timer=setTimeout(()=>finishSpeech(p,"error","Ошибка TTS: срок хранения аудио в памяти истёк. Текст сохранён."),180000);
   audio.src=url;
   job.reveal();
   playSpeech(p);
   await refreshVoiceCost(job);
  }catch(error){
   if(isCurrent(job)){
    job.reveal();
    releaseSpeech();
    voiceMessage("error","Ошибка TTS: "+(error.name==="AbortError"?"Время ожидания истекло; результат неизвестен.":error.message||"Синтез не подтверждён.")+" Текст сохранён; автоматически повторять запрос не будем.");
    await refreshVoiceCost(job);
   }
  }finally{
   clearTimeout(timeout);audioBlob=null;
   if(speech.pending===job)speech.pending=null;
   if(view==="chat")settingsData=null;
   if(view==="settings"){if(!settingsBusy)setStatus("settings-status","idle","Озвучивание завершилось. Для актуальных расходов откройте настройки заново.");controls();}
   else chatControls();
  }
 }
 byId("speech-play").addEventListener("click",()=>{
  if(!byId("speech-play").disabled&&speech.player?.state==="waiting")playSpeech(speech.player);
 });
 byId("speech-stop").addEventListener("click",()=>{
  if(byId("speech-stop").disabled)return;
  // Cancel display/playback, not a potentially billable provider request.
  if(speech.pending&&isCurrent(speech.pending))speech.pending.reveal();
  dictation.epoch++;releaseSpeech();voiceMessage("idle","Озвучивание остановлено. Текст сохранён.");chatControls();
 });
 function dictationControls(blocked){
  const unavailable=blocked||!activeDialog||view!=="chat";
  const speaking=!!speech.pending||!!speech.player;
  const c=dictation.capture,p=dictation.pending;
  const recording=c?.phase==="recording",stopping=c?.phase==="stopping";
  const pendingHere=p&&isCurrent(p);
  mic.disabled=unavailable||speaking||!!dictation.permission||!!p||!!(c&&!recording);
  mic.setAttribute("aria-pressed",String(recording));
  mic.setAttribute("title",recording?"Остановить запись и распознать (платный STT)":"Записать фрагмент");
  const waiting=c?.phase==="permission"||(p&&!pendingHere);
  const queued=(stopping&&c.submit)||(pendingHere&&p.submit);
  send.disabled=unavailable||speaking||!!waiting||!!queued||(!recording&&!stopping&&!pendingHere&&(!input.value.trim()||input.value.length>4000));
  byId("speech-play").hidden=speech.player?.state!=="waiting";
  byId("speech-play").disabled=unavailable||speech.player?.state!=="waiting";
  byId("speech-stop").hidden=!isCurrentSpeech();
  byId("speech-stop").disabled=unavailable||!isCurrentSpeech();
 }
 function stopTracks(stream){
  if(stream)for(const track of stream.getTracks())track.stop();
 }
 function releaseCapture(c){
  clearTimeout(c.timer);clearTimeout(c.stopTimer);
  const recorder=c.recorder;
  if(recorder){
   recorder.ondataavailable=recorder.onstop=recorder.onerror=null;
   if(recorder.state!=="inactive"){try{recorder.stop();}catch{}}
  }
  stopTracks(c.stream);
  c.stream=null;c.recorder=null;c.chunks=[];c.bytes=0;
 }
 function discardCapture(c,message){
  if(dictation.capture!==c)return;
  dictation.capture=null;releaseCapture(c);
  if(isCurrent(c)&&message)voiceMessage("error",message);
  chatControls();
 }
 function invalidateDictation(ended=false){
  dictation.epoch++;
  releaseSpeech();
  if(dictation.capture){
   const c=dictation.capture;dictation.capture=null;releaseCapture(c);
  }
  // An in-flight HTTP request may already have incurred a cost. Keep its
  // lock until settlement, never replay it or apply its text to another epoch.
  if(dictation.pending)dictation.pending.submit=false;
  voiceMessage("idle",ended?"Разговор завершён. История сохранена. Незавершённое распознавание не вставит текст.":"");
 }
 function micFailure(error){
  if(error?.name==="NotAllowedError"||error?.name==="SecurityError")return "Ошибка STT: доступ к микрофону запрещён. Разрешите его в браузере или введите текст.";
  if(error?.name==="NotFoundError")return "Ошибка STT: микрофон не найден. Подключите устройство или введите текст.";
  return "Ошибка STT: не удалось начать запись. Проверьте микрофон или введите текст.";
 }
 async function startRecording(){
  if(busy()||view!=="chat"||!activeDialog||dictation.capture||dictation.permission||dictation.pending||speech.pending||speech.player)return;
  if(window.isSecureContext===false||!window.navigator?.mediaDevices?.getUserMedia||typeof window.MediaRecorder!=="function"){
   voiceMessage("error","Ошибка STT: запись недоступна. Используйте поддерживаемый браузер через localhost или HTTPS.");return;
  }
  const mime=typeof window.MediaRecorder.isTypeSupported==="function"?recordTypes.find(type=>window.MediaRecorder.isTypeSupported(type)):null;
  if(!mime){voiceMessage("error","Ошибка STT: браузер не поддерживает допустимый аудиоформат. Введите текст.");return;}
  const c={epoch:dictation.epoch,dialogId:activeDialog.id,yandex:sttProvider==="yandex",phase:"permission",chunks:[],bytes:0,submit:false,stream:null,recorder:null};
  dictation.capture=c;dictation.permission=c;
  voiceMessage("pending","Ожидаю разрешения на микрофон…");chatControls();
  try{
   const stream=await window.navigator.mediaDevices.getUserMedia({audio:true,video:false});
   if(dictation.capture!==c||!isCurrent(c)){stopTracks(stream);return;}
   c.stream=stream;
   const recorder=new window.MediaRecorder(stream,{mimeType:mime,audioBitsPerSecond:64000});
   c.recorder=recorder;
   c.mime=String(recorder.mimeType||mime).split(";")[0].toLowerCase();
   if(!allowedAudio.has(c.mime))throw Error("Unsupported recording format");
   recorder.ondataavailable=event=>{
    if(dictation.capture!==c||!isCurrent(c)||!event.data?.size)return;
    c.bytes+=event.data.size;
    if(c.bytes>MAX_AUDIO){discardCapture(c,"Ошибка STT: запись превышает 8 МиБ. Запишите более короткий фрагмент.");return;}
    c.chunks.push(event.data);
   };
   recorder.onerror=()=>discardCapture(c,"Ошибка STT: запись прервана. Запишите новый фрагмент.");
   recorder.onstop=()=>{
    if(dictation.capture!==c||!isCurrent(c)){releaseCapture(c);return;}
    if(c.phase!=="stopping"){discardCapture(c,"Ошибка STT: микрофон остановился. Запишите новый фрагмент.");return;}
    let audio;
    try{audio=new Blob(c.chunks,{type:c.mime});}
    catch{discardCapture(c,"Ошибка STT: не удалось собрать запись.");return;}
    dictation.capture=null;releaseCapture(c);
    if(!audio.size||audio.size>MAX_AUDIO){voiceMessage("error","Ошибка STT: запись пуста или слишком велика. Запишите новый фрагмент.");chatControls();return;}
    recognizeFragment(c,audio);
   };
   recorder.start(1000);
   c.phase="recording";
   c.timer=setTimeout(()=>{
    if(c.yandex)stopRecording();
    else discardCapture(c,"Ошибка STT: предел записи 2 минуты. Запишите более короткий фрагмент.");
   },c.yandex?29000:MAX_RECORD_MS);
   voiceMessage("pending","Записываю… Остановка отправит этот фрагмент в платный STT.");
  }catch(error){
   if(dictation.capture===c)discardCapture(c,micFailure(error));
  }finally{
   if(dictation.permission===c)dictation.permission=null;
   chatControls();
  }
 }
 function stopRecording(submit=false){
  const c=dictation.capture;
  if(!c||!isCurrent(c))return;
  if(c.phase==="stopping"){if(submit)c.submit=true;chatControls();return;}
  if(c.phase!=="recording")return;
  c.phase="stopping";c.submit=submit;
  clearTimeout(c.timer);
  voiceMessage("pending","Завершаю запись…");chatControls();
  c.stopTimer=setTimeout(()=>discardCapture(c,"Ошибка STT: запись не завершилась. Запишите новый фрагмент."),5000);
  try{c.recorder.stop();}catch{discardCapture(c,"Ошибка STT: не удалось завершить запись.");}
 }
 function updateVoiceCost(cost){
  renderLiveCost(cost);
  if(cost&&typeof cost==="object"){activeDialog.costs=cost;byId("cost").textContent=costLabel(cost);}
 }
 async function refreshVoiceCost(job){
  if(!isCurrent(job))return;
  try{
   const d=await dialogRequest("get","POST",{dialog_id:job.dialogId});
   if(isCurrent(job)&&d.id===job.dialogId)updateVoiceCost(d.costs);
  }catch{
   if(isCurrent(job))byId("cost").textContent="Итог не подтверждён · откройте диалог повторно";
  }
 }
 async function speechKitWav(blob){
  const decoding=new window.AudioContext();
  try{
   const decoded=await decoding.decodeAudioData(await blob.arrayBuffer());
   const frames=Math.min(Math.ceil(decoded.duration*16000),30*16000);
   if(!Number.isFinite(frames)||frames===0)throw Error("Запись пуста или повреждена.");
   const offline=new window.OfflineAudioContext(1,frames,16000);
   const source=offline.createBufferSource();
   source.buffer=decoded;source.connect(offline.destination);source.start();
   const samples=(await offline.startRendering()).getChannelData(0);
   const header=new DataView(new ArrayBuffer(44+frames*2));
   function label(offset,value){
    for(let i=0;i<value.length;i++)header.setUint8(offset+i,value.charCodeAt(i));
   }
   label(0,"RIFF");header.setUint32(4,36+frames*2,true);label(8,"WAVEfmt ");
   header.setUint32(16,16,true);header.setUint16(20,1,true);header.setUint16(22,1,true);
   header.setUint32(24,16000,true);header.setUint32(28,32000,true);
   header.setUint16(32,2,true);header.setUint16(34,16,true);
   label(36,"data");header.setUint32(40,frames*2,true);
   for(let i=0;i<frames;i++)header.setInt16(44+i*2,Math.max(-1,Math.min(1,samples[i]))*32767,true);
   return new Blob([header.buffer],{type:"audio/wav"});
  }finally{await decoding.close();}
 }
 async function recognizeFragment(c,audio){
  const job={epoch:c.epoch,dialogId:c.dialogId,submit:c.submit,fragmentId:crypto.randomUUID().replaceAll("-","")};
  dictation.pending=job;
  voiceMessage("pending","Распознаю речь…");chatControls();
  let success=false;
  const controller=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),250000);
  try{
   if(c.yandex)audio=await speechKitWav(audio);
   if(!isCurrent(job))return;
   const params=new URLSearchParams({dialog_id:job.dialogId,fragment_id:job.fragmentId});
   const response=await fetch("/api/dialogs/stt?"+params.toString(),{method:"POST",cache:"no-store",
    headers:{"Content-Type":audio.type},body:audio,signal:controller.signal});
   const payload=await response.json();
   if(!isCurrent(job))return;
   if(!response.ok||!payload.ok){
    const code=payload.error?.code||"STT_HTTP_ERROR";
    const guidance=code==="KEY_MISSING"||code==="STT_INVALID_KEY"?" Проверьте подключение и API-ключ в разделе «Настройки».":"";
    throw Error(code+": "+(payload.error?.message||"Распознавание не выполнено.")+guidance);
   }
   const data=payload.data;
   if(!data||data.dialog_id!==job.dialogId||data.fragment_id!==job.fragmentId||
      typeof data.text!=="string"||!data.text.trim()||data.text.length>4000||!data.dialog_cost)throw Error("Некорректный ответ распознавания.");
   updateVoiceCost(data.dialog_cost);
   // Append to the current editable draft, including edits made while STT
   // was pending. Never replace or normalize away user-entered text.
   const separator=input.value&&!/\s$/.test(input.value)?" ":"";
   input.value+=separator+data.text.trim();
   success=true;
   if(input.value.length>4000)voiceMessage("error","Текст превышает 4000 символов. Сократите его перед отправкой.");
   else voiceMessage("success","Фрагмент распознан. Текст можно исправить или дополнить.");
  }catch(error){
   if(isCurrent(job)){
    voiceMessage("error","Ошибка STT: "+(error.name==="AbortError"?"Время ожидания истекло; результат неизвестен.":error.message||"Нет подтверждённого результата.")+" Автоматического повторного запроса нет.");
    await refreshVoiceCost(job);
   }
  }finally{
   clearTimeout(timeout);audio=null;
   if(dictation.pending===job)dictation.pending=null;
   // Refresh settings on the next entry; no late text/status is applied.
   if(view==="chat")settingsData=null;
   if(view==="settings"){
    // Do not discard an unsaved settings draft on late completion.
    if(!settingsBusy)setStatus("settings-status","idle","Распознавание завершилось. Для актуальных расходов откройте настройки заново.");
    controls();
   }else chatControls();
   if(isCurrent(job)&&success&&job.submit&&input.value.length<=4000&&input.value.trim())submitTurn();
  }
 }
 function submitComposer(){
  if(busy()||!activeDialog||view!=="chat"||speech.pending||speech.player)return;
  const c=dictation.capture,p=dictation.pending;
  if(c){stopRecording(true);return;}
  if(p){
   if(isCurrent(p)){p.submit=true;voiceMessage("pending","Распознаю речь… Сообщение будет отправлено после успешного распознавания.");chatControls();}
   return;
  }
  if(input.value.length>4000){voiceMessage("error","Сократите текст до 4000 символов.");return;}
  submitTurn();
 }
 mic.addEventListener("click",()=>{
  if(mic.disabled)return;
  if(dictation.capture?.phase==="recording")stopRecording();else startRecording();
 });
  window.addEventListener?.("pagehide",()=>{invalidateDictation(true);chatControls();});
 byId("composer").addEventListener("submit",e=>{e.preventDefault();submitComposer();});
 let settingsData=null,settingsBusy=false;
 const settingsPaths={read:"/api/settings",key:"/api/settings/key",models:"/api/settings/models",check:"/api/settings/check"};
 const statusText={"absent":"Ключ не настроен.","configured":"Ключ сохранён защищённо: ••••••••","unavailable":"Сохранённый ключ недоступен. Проверьте защищённое хранилище."};
 function controls(){
  const blocked=settingsBusy||providerBusy||chatBusy||live.active||settingsData===null;
  byId("api-key").disabled=blocked;
  byId("save-key").disabled=blocked||!byId("api-key").value.trim();
  byId("delete-key").disabled=blocked||settingsData.key_state==="absent";
  byId("check-key").disabled=blocked||settingsData.key_state!=="configured";
  byId("llm-probe").disabled=blocked||llmProvider!=="polza"||!!dictation.pending||!!speech.pending||settingsData.key_state!=="configured";
  for(const id of ["stt","llm","tts","save-models"])byId(id).disabled=blocked;
  byId("voice").disabled=blocked||byId("tts").value==="off"||!voiceCandidates().length;
  pipelineControls(blocked||!routesLoaded);
  chatControls();
 }
 function voiceCandidates(){
  const item=settingsData?.catalog?.tts?.find(m=>m.id===byId("tts").value);
  return Array.isArray(item?.voices)?item.voices.filter(v=>typeof v==="string"):[];
 }
 function voiceState(selected=null){
  const voice=byId("voice"),candidates=voiceCandidates();
  const empty=node("option",byId("tts").value==="off"?"Озвучивание отключено":"Выберите голос");
  empty.value="";
  const options=candidates.map(v=>{const option=node("option",v);option.value=v;return option;});
  voice.replaceChildren(empty,...options);
  voice.value=candidates.includes(selected)?selected:"";
  voice.disabled=settingsBusy||chatBusy||!candidates.length||byId("tts").value==="off";
 }
 function rub(value){
  if(typeof value!=="string"||!/^\d+(?:\.\d+)?$/.test(value))return "—";
  const [whole,fraction=""]=value.split(".");
  let cents=BigInt(whole)*100n+BigInt((fraction+"00").slice(0,2));
  if((fraction+"000")[2]>="5")cents+=1n;
  return (cents/100n).toString()+","+(cents%100n).toString().padStart(2,"0")+" ₽";
 }
 function renderLiveCost(cost){
  const details=byId("live-cost"),r=cost?.realtime;
  details.hidden=!r;
  details.textContent=r?"Оценка Realtime · текст "+rub(r.realtime_text||"0")+" · звук "+rub(r.realtime_audio||"0")+
   (r.missing?" · без статистики ответов "+r.missing:""):"";
 }
 function costLabel(cost){
  if(!cost)return "—";
  const amount=rub(cost.total_rub);
  if(cost.unknown_count)return (amount==="—"||!/[1-9]/.test(cost.total_rub)?"":(Number(cost.estimated_rub)>0?"≈ ":"")+amount+" · ")+"неполный итог";
  if(cost.estimated_rub&&/[1-9]/.test(cost.estimated_rub))return "≈ "+amount;
  return amount;
 }
 function setStatus(id,state,message){
  const element=byId(id);
  element.dataset.state=state;
  element.textContent=message;
 }
 function checkedTime(value){return value.replace("T"," ")+" (время Екатеринбурга)";}
 function renderConnection(data){
  if(data.key_state==="configured"&&data.key_usage_stale){
   setStatus("connection-status","error","Не удалось подтвердить актуальность сведений Polza. Можно повторить проверку подключения.");
  }else if(data.key_state==="configured"&&data.checked_at){
   setStatus("connection-status","success","API-ключ действителен по последней успешной проверке: "+checkedTime(data.checked_at)+". Проверка ключа не подтверждает совместимость моделей.");
  }else if(data.key_state==="unavailable"){
   setStatus("connection-status","error","Проверка недоступна: не удалось прочитать защищённый ключ.");
  }else{
   setStatus("connection-status","idle",data.key_state==="absent"?"Подключение не настроено.":"Подключение ещё не проверено.");
  }
 }
 function renderKeyUsage(data){
  byId("key-usage").textContent=rub(data.key_usage_rub);
  const known=data.key_usage_rub!==null&&data.key_usage_rub!==undefined&&data.checked_at;
  const note=known?(data.key_usage_stale?"Последняя известная сумма (неактуальна), ":"Сведения Polza на ")+checkedTime(data.checked_at)+".":"Расход по ключу пока не подтверждён.";
  byId("usage-note").textContent=note+" Общий расход по ключу может включать другие приложения. Суммы по моделям относятся только к этому приложению.";
 }
 function renderSettings(data,action){
  settingsData=data;
  byId("key-state").textContent=statusText[data.key_state]||"Неизвестное состояние";
  // A key action must not discard an unsaved model selection.
  if(action==="read"||action==="models"){
   for(const id of ["stt","llm","tts"])byId(id).value=data.models[id];
   voiceState(data.models.voice);
  }
  if(action!=="models")renderConnection(data);
  if(action==="key"){setStatus("probe-status","idle","После изменения ключа требуется новая проверка совместимости.");byId("probe-text").textContent="";byId("probe-cost").textContent="";}
  // A different action must not make an unsuccessful key check look fresh.
  if(action!=="models"||byId("connection-status").dataset.state!=="error"){
   renderKeyUsage(data);
  }
  for(const id of ["stt","llm","tts"])byId(id+"-usage").textContent=costLabel(data.costs[id]);
 }
 function checkFailed(message){
  setStatus("connection-status","error","Подключение не подтверждено: "+message);
  if(settingsData){
   settingsData.key_usage_stale=true;
   renderKeyUsage(settingsData);
  }
 }
 async function settingsRequest(action,method="GET",body=undefined){
  if(settingsBusy||chatBusy||promptBusy)return false;
  const statusId=action==="models"?"models-status":action==="check"?"connection-status":"settings-status";
  settingsBusy=true;controls();
  setStatus(statusId,"pending",action==="check"?"Проверяю подключение к Polza…":"Выполняется запрос…");
  try{
   const options={method,cache:"no-store"};
   if(body!==undefined){options.headers={"Content-Type":"application/json"};options.body=JSON.stringify(body);}
   const response=await fetch(settingsPaths[action],options);
   const payload=await response.json();
   if(!response.ok||!payload.ok){
    const message=payload.error?.message||"Запрос не выполнен.";
    if(action==="check")checkFailed(message);else setStatus(statusId,"error",message);
    return false;
   }
   renderSettings(payload.data,action);
   if(action==="models"){
    sttProvider=byId("stt-provider").value;
    llmProvider=byId("llm-provider").value;
    showProvider(byId("provider").value);
   }
   if(action==="check"){
    if(payload.data.key_state!=="configured"||!payload.data.checked_at||payload.data.key_usage_stale){
     checkFailed("Сервер не подтвердил действительность ключа.");return false;
    }
    setStatus(statusId,"success","Подключение успешно. API-ключ действителен. Проверено: "+checkedTime(payload.data.checked_at)+". Проверка ключа не подтверждает совместимость моделей.");
   }else if(action==="models"){
    setStatus(statusId,"success","Назначения моделей сохранены.");
   }else if(action==="read"){
    setStatus(statusId,"idle","Настройки загружены.");
    setStatus("models-status","idle","Отображаются сохранённые назначения.");
   }else{
    setStatus(statusId,"success",method==="DELETE"?"API-ключ удалён.":"API-ключ сохранён. Сведения о расходах обновляются автоматически.");
   }
   return true;
  }catch(error){
   const message="Не удалось получить подтверждение от сервера. Повторите проверку или откройте настройки заново.";
   if(action==="check")checkFailed(message);else setStatus(statusId,"error",message);
   return false;
  }finally{settingsBusy=false;controls();}
 }
 function showProvider(provider){
  byId("yandex-settings").hidden=provider!=="yandex";
  byId("polza-connection").hidden=provider!=="polza";
  byId("polza-costs").hidden=provider!=="polza";
  byId("polza-probe").hidden=provider!=="polza"||llmProvider!=="polza";
 }
 const stages=["stt","llm","tts"];
 function pipelineControls(blocked){
  for(const role of stages){
   const menu=byId(role+"-provider"),yandex=menu.value==="yandex";
   menu.disabled=blocked;
   byId(role+"-polza").hidden=yandex;
   byId(role+"-yandex").hidden=!yandex;
   byId("yandex-"+role).disabled=blocked||!yandex;
   byId(role).disabled=blocked||yandex;
  }
  const speechKit=byId("tts-provider").value==="yandex";
  byId("voice-polza").hidden=speechKit;
  byId("voice-yandex").hidden=!speechKit;
  byId("yandex-voice").disabled=blocked||!speechKit;
  byId("save-models").disabled=blocked;
  byId("live-provider").disabled=byId("save-live").disabled=blocked;
  byId("live-model").disabled=byId("live-voice").disabled=blocked||byId("live-provider").value!=="yandex";
  byId("save-yandex").disabled=byId("provider").disabled=blocked;
 }
 function renderProvider(data,section="all"){
  if(section==="all"||section==="cascade"){
   for(const role of stages)byId(role+"-provider").value=data.routes?.[role]||data.active;
   sttProvider=byId("stt-provider").value;
   llmProvider=byId("llm-provider").value;
   byId("yandex-voice").value=data.voice||"";
   routesLoaded=true;
  }
  if(section==="all"||section==="live"){
   liveProvider=data.realtime?.provider||data.active;
   byId("live-provider").value=liveProvider;
   byId("live-model").value=data.realtime?.model||"speech-realtime-deepseek-v4-flash";
   byId("live-voice").value=data.realtime?.voice||"filipp";
  }
  if(section==="all"||section==="key"){
   byId("yandex-folder").value=data.folder_id||"";
   byId("yandex-key-state").textContent=data.key_saved?"Ключ сохранён защищённо.":"Ключ не настроен.";
  }
  byId("yandex-costs").textContent=[...stages,"realtime"].map(role=>role.toUpperCase()+" · "+costLabel(data.costs[role])).join(" / ");
  showProvider(byId("provider").value||"polza");
  chatControls();
 }
 async function providerRequest(path,body){
  let response;
  try{
   response=await fetch(path,{method:body?"PUT":"GET",cache:"no-store",
    ...(body?{headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}:{})});
  }catch{
   throw Error("Нет связи с локальным сервером. Запустите Start-Application.ps1 и откройте http://127.0.0.1:8768/.");
  }
  if(response.status===404||response.status===405){
   throw Error("Запущена другая версия приложения. Перезапустите сервер через Start-Application.ps1.");
  }
  const payload=await response.json();
  if(!response.ok||!payload.ok)throw Error(payload.error?.message||"Настройки провайдера недоступны.");
  return payload.data;
 }
 async function loadProvider(){
  try{renderProvider(await providerRequest("/api/settings/providers"));}
  catch(error){setStatus("settings-status","error",error.message);}
 }
 async function loadSettings(){
  routesLoaded=false;
  await loadProvider();
  await settingsRequest("read");
 }
 async function saveProvider(section){
  if(busy())return;
  providerBusy=true;
  controls();
  const status=section==="live"?"live-settings-status":"settings-status";
  try{
   if(section==="live"){
    const data={provider:byId("live-provider").value,model:byId("live-model").value,voice:byId("live-voice").value};
    renderProvider(await providerRequest("/api/settings/providers",data),"live");
    setStatus(status,"success","Настройки Realtime сохранены.");
   }else{
    const key=byId("yandex-key"),data={folder_id:byId("yandex-folder").value.trim()};
    if(key.value)data.api_key=key.value;
    renderProvider(await providerRequest("/api/settings/yandex",data),"key");
    key.value="";
    setStatus(status,"success","Подключение Яндекса сохранено.");
   }
  }catch(error){setStatus(status,"error",error.message);}
  finally{providerBusy=false;controls();}
 }
 byId("provider").addEventListener("change",()=>showProvider(byId("provider").value));
 byId("save-yandex").addEventListener("click",()=>saveProvider("key"));
 byId("save-live").addEventListener("click",()=>saveProvider("live"));
 for(const id of ["live-provider","live-voice","live-model",...stages.map(r=>r+"-provider"),"yandex-voice"]){
  byId(id).addEventListener("change",()=>{
   controls();
   const realtime=id.startsWith("live-");
   setStatus(realtime?"live-settings-status":"models-status","idle",realtime?"Сохраните изменения Realtime.":"Нажмите «Сохранить назначения».");
  });
 }
 byId("api-key").addEventListener("input",controls);
 byId("save-key").addEventListener("click",async()=>{
  const value=byId("api-key").value;
  if(!value)return;
  byId("api-key").value="";
  await settingsRequest("key","PUT",{api_key:value});
 });
 byId("delete-key").addEventListener("click",async()=>{
  if(!window.confirm("Удалить сохранённый ключ Polza? История расходов приложения останется."))return;
  byId("api-key").value="";
  await settingsRequest("key","DELETE");
 });
 byId("check-key").addEventListener("click",()=>settingsRequest("check","POST",{}));
 byId("save-models").addEventListener("click",()=>settingsRequest("models","PUT",{
  yandex_stt:byId("yandex-stt").value,yandex_llm:byId("yandex-llm").value,yandex_tts:byId("yandex-tts").value,
  stt_provider:byId("stt-provider").value,llm_provider:byId("llm-provider").value,
  tts_provider:byId("tts-provider").value,yandex_voice:byId("yandex-voice").value||null,
  stt:byId("stt").value,llm:byId("llm").value,tts:byId("tts").value,voice:byId("voice").value||null
 }));
 async function runLLMProbe(){
  if(busy()||speech.pending||dictation.pending||!settingsData||settingsData.key_state!=="configured")return;
  if(!window.confirm("Выполнить платную проверку DeepSeek? Два модельных запроса, при транспортной ошибке один повтор каждого. Расходы будут учтены в приложении."))return;
  settingsBusy=true;controls();
  setStatus("probe-status","pending","Подготавливаю проверку DeepSeek…");
  byId("probe-text").textContent="";byId("probe-cost").textContent="";
  let terminal=false;
  try{
   const probe_id=crypto.randomUUID().replaceAll("-","");
   const response=await fetch("/api/settings/llm-probe",{method:"POST",cache:"no-store",
    headers:{"Content-Type":"application/json"},body:JSON.stringify({confirm_paid:true,probe_id})});
   if(!response.ok){
    const body=await response.json();
    throw Error(body.error?.message||"Сервер отклонил проверку.");
   }
   if(!response.body||!response.headers.get("content-type")?.startsWith("application/x-ndjson"))throw Error("Сервер не вернул поток проверки.");
   const reader=response.body.getReader(),decoder=new TextDecoder("utf-8",{fatal:true});
   let buffer="";
   const eventLine=line=>{
    if(!line)return;
    if(terminal)throw Error("Лишнее событие после завершения проверки.");
    const event=JSON.parse(line);
    if(event.type==="status"||event.type==="reset"){
     if(event.type==="reset")byId("probe-text").textContent="";
     setStatus("probe-status","pending",event.message);
    }else if(event.type==="text"){
     byId("probe-text").textContent=event.text;
    }else if(event.type==="cost"){
     settingsData.costs.llm=event.totals;
     byId("llm-usage").textContent=costLabel(event.totals);
     byId("probe-cost").textContent="Последняя попытка: "+(event.cost.cost_status==="actual"?rub(event.cost.cost_rub):"стоимость неизвестна")+
      ". Всего по LLM в приложении: "+costLabel(event.totals)+".";
    }else if(event.type==="key_usage"){
     Object.assign(settingsData,{key_usage_rub:event.key_usage_rub,checked_at:event.checked_at,key_usage_stale:event.key_usage_stale});
     renderKeyUsage(settingsData);renderConnection(settingsData);
    }else if(event.type==="result"){
     terminal=true;
     byId("probe-text").textContent=event.text;
     setStatus("probe-status",event.all_costs_actual?"success":"error",
      "Tool Calling, MCP и JSON подтверждены; обновлений текста: "+event.text_updates+
      ", модельных попыток: "+event.calls+". "+(event.all_costs_actual?"Стоимость подтверждена.":"Не все расходы подтверждены, финансовый Gate открыт."));
    }else if(event.type==="error"){
     terminal=true;byId("probe-text").textContent="";
     setStatus("probe-status","error",event.code+": "+event.message);
    }else throw Error("Неизвестный тип события проверки.");
   };
   try{
    while(true){
     const {value,done}=await reader.read();
     if(done){buffer+=decoder.decode();break;}
     buffer+=decoder.decode(value,{stream:true});
     if(buffer.length>262144)throw Error("Слишком большой ответ проверки.");
     const parts=buffer.split("\n");buffer=parts.pop();
     for(const line of parts)eventLine(line);
    }
    if(buffer.trim())eventLine(buffer);
    if(!terminal)throw Error("Поток завершился без результата. Не повторяйте автоматически.");
   }finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
  }catch(error){
   byId("probe-text").textContent="";
   setStatus("probe-status","error","Проверка не подтверждена. "+(error.message||"Неизвестная ошибка.")+" При неизвестном результате сначала проверьте расходы.");
  }finally{settingsBusy=false;controls();}
 }
 byId("llm-probe").addEventListener("click",runLLMProbe);
 byId("tts").addEventListener("change",()=>{
  voiceState();
  setStatus("models-status","idle","Выбор изменён. Нажмите «Сохранить назначения».");
 });
 byId("voice").addEventListener("change",()=>setStatus("models-status","idle","Выбор изменён. Нажмите «Сохранить назначения»."));
 let journalSequence=0,journalPage=1,journalPages=0,journalSnapshot=null,journalBusy=false,journalClearing=false;
 function journalControls(){
  const busy=journalBusy||journalClearing;
  const ready=journalSnapshot!==null&&journalPages>0&&!busy;
  byId("journal-clear").disabled=busy;
  byId("journal-first").disabled=busy||(ready&&journalPage===1);
  byId("journal-refresh").disabled=busy;
  byId("journal-prev").disabled=!ready||journalPage<=1;
  byId("journal-next").disabled=!ready||journalPage>=journalPages;
  byId("journal-last").disabled=!ready||journalPage>=journalPages;
  byId("journal-go").disabled=!ready;
  const input=byId("journal-page");
  input.disabled=!ready;input.setAttribute("max",String(Math.max(1,journalPages)));
  input.value=String(journalPage);
 }
 function resetJournal(){
  journalSequence++;journalPage=1;journalPages=0;journalSnapshot=null;journalBusy=false;
  byId("journal-events").textContent="";
  setStatus("journal-status","idle","");
  journalControls();
 }
 async function loadJournal(number,fresh=false){
  if(view!=="settings"||!byId("journal-panel").open||journalBusy||journalClearing)return;
  if(fresh){journalSnapshot=null;journalPages=0;journalPage=1;number=1;}
  const sequence=++journalSequence;
  const params=new URLSearchParams({page:String(number)});
  if(journalSnapshot!==null)params.set("snapshot",String(journalSnapshot));
  journalBusy=true;byId("journal-events").textContent="";
  journalControls();setStatus("journal-status","pending","Читаю журнал…");
  try{
   const response=await fetch("/api/settings/journal?"+params.toString(),{cache:"no-store"});
   const payload=await response.json();
   if(sequence!==journalSequence)return;
   if(!response.ok||!payload.ok)throw Error(payload.error?.message||"Журнал недоступен.");
   const data=payload.data;
   if(!data||data.page!==number||!Array.isArray(data.events)||data.events.length>20||
      !Number.isSafeInteger(data.total_pages)||data.total_pages<0||
      !Number.isSafeInteger(data.total_events)||data.total_events<0||
      !Number.isSafeInteger(data.snapshot)||data.snapshot<0||
      (journalSnapshot!==null&&journalSnapshot!==data.snapshot)||
      number>Math.max(1,data.total_pages)||
      (data.total_pages===0&&(data.total_events!==0||data.events.length!==0))||
      (data.total_pages>0&&(!data.events.length||data.total_events<data.total_pages||data.events.length>data.total_events)))
    throw Error("Некорректная страница журнала.");
   journalPage=number;journalPages=data.total_pages;journalSnapshot=data.snapshot;
   byId("journal-events").textContent=data.events.map(event=>JSON.stringify(event,null,2)).join("\n\n");
   setStatus("journal-status","success",journalPages?
    "Страница "+journalPage+" из "+journalPages+" · Всего событий: "+data.total_events+" · На странице: "+data.events.length:
    "Журнал пуст. Всего событий: 0.");
  }catch(error){
   if(sequence!==journalSequence)return;
   journalPage=1;journalPages=0;journalSnapshot=null;
   setStatus("journal-status","error",error.message||"Не удалось прочитать журнал.");
  }finally{
   if(sequence===journalSequence){journalBusy=false;journalControls();}
  }
 }
 async function clearJournal(){
  if(journalBusy||journalClearing||view!=="settings"||!byId("journal-panel").open)return;
  if(!window.confirm("Удалить все прежние записи диагностического журнала? Диалоги, бронирования, настройки, ключ и расходы сохранятся. Отменить удаление нельзя."))return;
  journalClearing=true;journalControls();
  setStatus("journal-status","pending","Очищаю журнал…");
  let error=null;
  try{
   const response=await fetch("/api/settings/journal/clear",{method:"POST",headers:{"X-Journal-Clear":"confirm"},cache:"no-store"});
   const payload=await response.json();
   if(!response.ok||!payload.ok||payload.data?.cleared!==true)throw Error(payload.error?.message||"Очистка не подтверждена.");
  }catch(exc){error=exc;}
  finally{journalClearing=false;journalControls();}
  if(view!=="settings"||!byId("journal-panel").open)return;
  if(error){
   journalSequence++;journalSnapshot=null;journalPages=0;journalPage=1;
   byId("journal-events").textContent="";
   journalControls();setStatus("journal-status","error",error.message||"Не удалось подтвердить очистку. Обновите журнал.");
   return;
  }
  resetJournal();
  await loadJournal(1,true);
 }
 function goJournal(){
  if(byId("journal-go").disabled)return;
  const number=Number(byId("journal-page").value);
  if(!Number.isSafeInteger(number)||number<1||number>journalPages){
   setStatus("journal-status","error","Введите номер от 1 до "+journalPages+".");
   return;
  }
  loadJournal(number);
 }
 byId("journal-panel").addEventListener("toggle",()=>{
  if(byId("journal-panel").open)loadJournal(1,true);else resetJournal();
 });
 byId("journal-first").addEventListener("click",()=>loadJournal(1));
 byId("journal-refresh").addEventListener("click",()=>loadJournal(1,true));
 byId("journal-clear").addEventListener("click",clearJournal);
 byId("journal-prev").addEventListener("click",()=>{if(journalPage>1)loadJournal(journalPage-1);});
 byId("journal-next").addEventListener("click",()=>{if(journalPage<journalPages)loadJournal(journalPage+1);});
 byId("journal-last").addEventListener("click",()=>{if(journalPages>0)loadJournal(journalPages);});
 byId("journal-go").addEventListener("click",goJournal);
 byId("journal-page").addEventListener("keydown",event=>{if(event.key==="Enter"){event.preventDefault();goJournal();}});
 chatControls();loadProvider().finally(loadDialogs);
})();
