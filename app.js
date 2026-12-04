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
 function notice(text){byId("notice").textContent=text;}
 function openView(name){
 view=name;["chat","prompt","settings"].forEach(x=>byId(x).hidden=x!==name);
 byId("app-shell").dataset.view=name;
 byId("context-panel").hidden=name!=="chat";
 document.querySelectorAll("[data-view]").forEach(b=>b.setAttribute("aria-current",String(b.dataset.view===name)));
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
 document.querySelectorAll("[data-view]").forEach(b=>b.addEventListener("click",()=>openView(b.dataset.view)));
 input.addEventListener("input",()=>{send.disabled=!input.value.trim();});
 byId("composer").addEventListener("submit",e=>{e.preventDefault();notice("Макет: текст не отправлен в модель. Введённый текст сохранён в поле.");});
 byId("mic").addEventListener("click",()=>notice("Макет: микрофон не запрашивается. STT подключается на этапе 9."));
 byId("start-session").addEventListener("click",()=>{session=true;state="ready";byId("preview-state").value=state;byId("session-state").textContent="Сеанс начат (демо)";byId("start-session").disabled=true;byId("end-session").disabled=false;renderMessages();});
 byId("end-session").addEventListener("click",()=>{if(!session)return;resetSession();state="ended";byId("preview-state").value=state;byId("session-state").textContent="Разговор завершён (демо)";renderMessages();});
 byId("preview-state").addEventListener("change",e=>{state=e.target.value;renderMessages();});
 byId("tts").addEventListener("change",e=>{byId("voice").replaceChildren(node("option",e.target.value==="off"?"Озвучивание отключено":"Голоса уточняются при интеграции"));});
 selectChat(0);
})();
