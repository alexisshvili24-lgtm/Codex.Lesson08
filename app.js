"use strict";
(() => {
 const byId = id => document.getElementById(id);
 const node = (tag, text, cls) => {const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;};
 const fields=["Имя","Гостей","День","Начало","Длительность","Окончание","Стол"];
 const empty=()=>({title:"Новый диалог",messages:[],facts:[],status:"Нет бронирования",cost:"0,00 ₽",day:"",guests:null,table:null});
 const chats=[
 {title:"Столик на среду",messages:[["agent","Здравствуйте! Когда вы хотели бы посетить ресторан?"],["user","В среду, на четверых, с 18:00 до 20:00. Андрей."],["agent","Учебный пример: параметры визита указаны. Актуальное расписание загружается справа."]],facts:["Андрей","4","Среда","18:00","2 часа","20:00","—"],status:"Учебный пример · без брони",cost:"0,02 ₽",day:"Среда",guests:4,table:null,start:18,end:20},
 {title:"Ужин на выходных",messages:[["agent","Ваше бронирование отменено. Хотите выбрать другой день?"]],facts:["Мария"],status:"Отменено",cost:"0,01 ₽",day:"",guests:null,table:null},
 {title:"Большая компания",messages:[["user","Нас восемь человек, хотим в пятницу."],["agent","Уточните, пожалуйста, время и длительность визита."]],facts:["—","8","Пятница"],status:"Уточнение параметров",cost:"0,04 ₽",day:"Пятница",guests:8,table:null}
 ];
 let active=0, view="chat", session=false, state="ready", scheduleRequest=0;
 const input=byId("message"),send=byId("send");
 const navigationButtons=document.querySelectorAll(".pages button[data-view]");
 function notice(text){byId("notice").textContent=text;}
 function openView(name){
 const entering=view!==name;
 view=name;["chat","prompt","settings"].forEach(x=>byId(x).hidden=x!==name);
 byId("app-shell").dataset.view=name;
 byId("context-panel").hidden=name!=="chat";
 navigationButtons.forEach(b=>b.setAttribute("aria-current",String(b.dataset.view===name)));
 if(name==="settings"){if(entering||!settingsData)loadSettings();}else byId("api-key").value="";
 renderList();const heading=byId(name+"-title");if(heading)heading.focus();
 }
 function renderList(){
 const list=byId("chat-list"),history=list.closest(".history"),scrollTop=history.scrollTop;list.replaceChildren();
 chats.forEach((c,i)=>{const b=node("button",c.title);b.type="button";b.setAttribute("aria-current",String(view==="chat"&&i===active));b.addEventListener("click",()=>selectChat(i));list.append(b);});
 history.scrollTop=scrollTop;
 }
 function renderMessages(){
 const list=byId("messages");list.replaceChildren();
 if(!chats[active].messages.length)list.append(node("p","Новый диалог. Напишите сообщение или начните голосовой сеанс.","muted"));
 for(const [role,text] of chats[active].messages){const m=node("article",undefined,"message "+role);m.append(node("strong",role==="user"?"Вы":"Агент"),node("p",text));list.append(m);}
 const labels={recording:"Записываю…",stt:"Распознаю речь…",llm:"Обрабатываю запрос…",mcp:"Проверяю расписание…",reply:"Подготавливаю ответ…",tts:"Озвучиваю ответ…",ended:"Разговор завершён",error:"Ошибка LLM: не удалось получить ответ модели. Проверьте подключение и API-ключ в разделе «Настройки»."};
 if(state!=="ready"){const m=node("article",undefined,"message "+(state==="error"?"error":"agent"));m.append(node("strong","Пример статуса"),node("span",labels[state]));if(["stt","llm","mcp","reply","tts"].includes(state)){const dots=node("span",undefined,"dots");dots.setAttribute("aria-hidden","true");for(let i=0;i<3;i++)dots.append(node("i"));m.append(dots);}list.append(m);}
 }
 const weekdays=["Понедельник","Вторник","Среда","Четверг","Пятница","Суббота","Воскресенье"];
 function renderFacts(c, selected=null){
 const facts=byId("booking");facts.replaceChildren();
 fields.forEach((f,i)=>{const d=node("div");d.append(node("dt",f),node("dd",i===6?(selected?"№ "+selected.number+" · "+selected.capacity+" места":"—"):c.facts[i]||"—"));facts.append(d);});
 }
 function interval(start,end){return start+":00–"+end+":00";}
 async function renderContext(){
 const c=chats[active],requestId=++scheduleRequest;
 byId("booking-status").textContent=c.status;byId("cost").textContent=c.cost;
 renderFacts(c);
 byId("schedule-day").textContent=c.day||"День не указан";
 const s=byId("schedule"),caption=byId("schedule-caption");s.replaceChildren();
 caption.textContent=c.day?"Загружаю расписание…":"Расписание появится после уточнения дня.";
 if(!c.day)return;
 const weekday=weekdays.indexOf(c.day);
 const params=new URLSearchParams({weekday:String(weekday)});
 if(c.guests!==null)params.set("guests",String(c.guests));
 if(c.start!==undefined&&c.end!==undefined){params.set("start_hour",String(c.start));params.set("end_hour",String(c.end));}
 try{
 const response=await fetch("/api/schedule?"+params.toString(),{cache:"no-store"});
 if(!response.ok)throw new Error("Schedule HTTP error");
 const payload=await response.json();
 if(!payload.ok||payload.data.weekday!==weekday||!Array.isArray(payload.data.tables))throw new Error("Schedule response error");
 if(requestId!==scheduleRequest||chats[active]!==c)return;
 const data=payload.data,selected=data.tables.find(t=>t.table_id===data.selected_table_id);
 renderFacts(c,selected);
 caption.textContent="12:00–24:00 · расписание из SQLite. Диалог — пример.";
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
 if(data.start_hour!==null&&data.selected_table_id===null&&c.guests!==null)s.append(node("p","Нет свободного подходящего столика на весь интервал.","muted"));
 }catch(error){
 if(requestId!==scheduleRequest||chats[active]!==c)return;
 s.replaceChildren();renderFacts(c);
 caption.textContent="Не удалось загрузить расписание. Откройте диалог повторно. Доступность не подтверждена.";
 }
 }
 function resetSession(){session=false;state="ready";byId("preview-state").value=state;byId("session-state").textContent="Голосовой сеанс не начат";byId("start-session").disabled=false;byId("end-session").disabled=true;input.value="";send.disabled=true;notice("Макет: реальные запросы и запись звука отключены.");}
 function selectChat(i){active=i;resetSession();byId("chat-title").textContent=chats[i].title;renderContext();renderMessages();openView("chat");}
 byId("new-chat").addEventListener("click",()=>{chats.unshift(empty());selectChat(0);byId("chat-list").closest(".history").scrollTop=0;input.focus();});
 navigationButtons.forEach(b=>b.addEventListener("click",()=>openView(b.dataset.view)));
 input.addEventListener("input",()=>{send.disabled=!input.value.trim();});
 byId("composer").addEventListener("submit",e=>{e.preventDefault();notice("Макет: текст не отправлен в модель. Введённый текст сохранён в поле.");});
 byId("mic").addEventListener("click",()=>notice("Макет: микрофон не запрашивается. STT подключается на этапе 9."));
 byId("start-session").addEventListener("click",()=>{session=true;state="ready";byId("preview-state").value=state;byId("session-state").textContent="Сеанс начат (демо)";byId("start-session").disabled=true;byId("end-session").disabled=false;renderMessages();});
 byId("end-session").addEventListener("click",()=>{if(!session)return;resetSession();state="ended";byId("preview-state").value=state;byId("session-state").textContent="Разговор завершён (демо)";renderMessages();});
 byId("preview-state").addEventListener("change",e=>{state=e.target.value;renderMessages();});
 let settingsData=null,settingsBusy=false;
 const settingsPaths={read:"/api/settings",key:"/api/settings/key",models:"/api/settings/models",check:"/api/settings/check"};
 const statusText={"absent":"Ключ не настроен.","configured":"Ключ сохранён защищённо: ••••••••","unavailable":"Сохранённый ключ недоступен. Проверьте защищённое хранилище."};
 function controls(){
  const blocked=settingsBusy||settingsData===null;
  byId("api-key").disabled=blocked;
  byId("save-key").disabled=blocked||!byId("api-key").value.trim();
  byId("delete-key").disabled=blocked||settingsData.key_state==="absent";
  byId("check-key").disabled=blocked||settingsData.key_state!=="configured";
  byId("llm-probe").disabled=blocked||settingsData.key_state!=="configured";
  for(const id of ["stt","llm","tts","save-models"])byId(id).disabled=blocked;
 }
 function voiceState(){
  byId("voice").replaceChildren(node("option",byId("tts").value==="off"?"Озвучивание отключено":"Голоса будут проверены на этапе TTS"));
 }
 function rub(value){
  if(typeof value!=="string"||!/^\d+(?:\.\d+)?$/.test(value))return "—";
  const [whole,fraction=""]=value.split(".");
  let cents=BigInt(whole)*100n+BigInt((fraction+"00").slice(0,2));
  if((fraction+"000")[2]>="5")cents+=1n;
  return (cents/100n).toString()+","+(cents%100n).toString().padStart(2,"0")+" ₽";
 }
 function costLabel(cost){
  if(!cost)return "—";
  const amount=rub(cost.total_rub);
  if(cost.unknown_count)return (amount==="—"?"":amount+" · ")+"неполный итог";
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
  if(data.key_state==="configured"&&data.checked_at){
   setStatus("connection-status","success","API-ключ действителен по последней успешной проверке: "+checkedTime(data.checked_at)+". Проверка ключа не подтверждает совместимость моделей.");
  }else if(data.key_state==="unavailable"){
   setStatus("connection-status","error","Проверка недоступна: не удалось прочитать защищённый ключ.");
  }else{
   setStatus("connection-status","idle",data.key_state==="absent"?"Подключение не настроено.":"Подключение ещё не проверено.");
  }
 }
 function renderSettings(data,action){
  settingsData=data;
  byId("key-state").textContent=statusText[data.key_state]||"Неизвестное состояние";
  // A key action must not discard an unsaved model selection.
  if(action==="read"||action==="models"){
   for(const id of ["stt","llm","tts"])byId(id).value=data.models[id];
   voiceState();
  }
  if(action!=="models")renderConnection(data);
  if(action==="key"){setStatus("probe-status","idle","После изменения ключа требуется новая проверка совместимости.");byId("probe-text").textContent="";byId("probe-cost").textContent="";}
  // A different action must not make an unsuccessful key check look fresh.
  if(action!=="models"||byId("connection-status").dataset.state!=="error"){
   byId("key-usage").textContent=rub(data.key_usage_rub);
   byId("usage-note").textContent=data.checked_at?"Сведения Polza на "+checkedTime(data.checked_at)+". Общий расход по ключу может включать другие приложения. Суммы по моделям относятся только к этому приложению и сохранённым назначениям.":"Расход по ключу ещё не подтверждён. Нажмите «Проверить подключение». Суммы по моделям относятся только к этому приложению.";
  }
  for(const id of ["stt","llm","tts"])byId(id+"-usage").textContent=costLabel(data.costs[id]);
 }
 function checkFailed(message){
  setStatus("connection-status","error","Подключение не подтверждено: "+message);
  byId("key-usage").textContent="—";
  byId("usage-note").textContent="Проверка не подтверждена; прежняя сумма не считается актуальной.";
 }
 async function settingsRequest(action,method="GET",body=undefined){
  if(settingsBusy)return false;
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
   if(action==="check"){
    if(payload.data.key_state!=="configured"||!payload.data.checked_at){
     checkFailed("Сервер не подтвердил действительность ключа.");return false;
    }
    setStatus(statusId,"success","Подключение успешно. API-ключ действителен. Проверено: "+checkedTime(payload.data.checked_at)+". Проверка ключа не подтверждает совместимость моделей.");
   }else if(action==="models"){
    setStatus(statusId,"success","Назначения моделей сохранены.");
   }else if(action==="read"){
    setStatus(statusId,"idle","Настройки загружены.");
    setStatus("models-status","idle","Отображаются сохранённые назначения.");
   }else{
    setStatus(statusId,"success",method==="DELETE"?"API-ключ удалён.":"API-ключ сохранён. Для проверки нажмите «Проверить подключение».");
   }
   return true;
  }catch(error){
   const message="Не удалось получить подтверждение от сервера. Повторите проверку или откройте настройки заново.";
   if(action==="check")checkFailed(message);else setStatus(statusId,"error",message);
   return false;
  }finally{settingsBusy=false;controls();}
 }
 function loadSettings(){settingsRequest("read");}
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
  stt:byId("stt").value,llm:byId("llm").value,tts:byId("tts").value,voice:null
 }));
 async function runLLMProbe(){
  if(settingsBusy||!settingsData||settingsData.key_state!=="configured")return;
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
      ". Всего по LLM в приложении: "+costLabel(event.totals)+". Общий расход по ключу обновляется отдельной проверкой подключения.";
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
 selectChat(0);
})();
