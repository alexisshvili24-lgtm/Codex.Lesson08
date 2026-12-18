"use strict";
window.LiveConversation=class{
 constructor(update,dialog){
  this.update=update;
  this.dialog=dialog;
  this.socket=null;
  this.context=null;
  this.stream=null;
  this.sources=new Set();
  this.epoch=0;
  this.active=false;
 }
 clearAudio(){
  for(const source of this.sources){try{source.stop();}catch{}}
  this.sources.clear();
  this.nextTime=0;
 }
 async stop(message="Разговор завершён."){
  this.epoch++;
  this.active=false;
  const socket=this.socket;
  this.socket=null;
  if(socket){socket.onclose=socket.onmessage=socket.onerror=null;socket.close();}
  this.processor?.disconnect();
  this.input?.disconnect();
  this.processor=null;
  this.input=null;
  this.stream?.getTracks().forEach(track=>track.stop());
  this.stream=null;
  this.clearAudio();
  const context=this.context;
  this.context=null;
  if(context)await context.close().catch(()=>{});
  this.update(message);
 }
 async start(dialogId){
  const epoch=++this.epoch;
  this.active=true;
  this.update("Подключаю живой разговор…");
  try{
   const context=new window.AudioContext({sampleRate:24000});
   this.context=context;
   await context.resume();
   const stream=await navigator.mediaDevices.getUserMedia({audio:{
    channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true},video:false});
   if(epoch!==this.epoch){stream.getTracks().forEach(track=>track.stop());return;}
   this.stream=stream;
   if(context.sampleRate!==24000)throw Error("Браузер не поддерживает аудио 24 кГц.");
   const url=new URL("/api/dialogs/live/"+dialogId,window.location.href);
   url.protocol=url.protocol==="https:"?"wss:":"ws:";
   const socket=new WebSocket(url);
   this.socket=socket;
   socket.onerror=()=>{if(epoch===this.epoch)this.stop("Не удалось подключиться к голосовой сессии.");};
   socket.onclose=()=>{if(epoch===this.epoch)this.stop("Сессия закрыта. Проверьте историю диалога.");};
   socket.onmessage=event=>{
    if(epoch!==this.epoch)return;
    try{
     const data=JSON.parse(event.data);
     if(data.type==="ready"){
      this.input=context.createMediaStreamSource(stream);
      this.processor=context.createScriptProcessor(4096,1,1);
      this.processor.onaudioprocess=audio=>{
       if(epoch!==this.epoch||socket.readyState!==WebSocket.OPEN)return;
       if(socket.bufferedAmount>240000){this.stop("Передача звука задержалась. Сессия закрыта.");return;}
       const samples=audio.inputBuffer.getChannelData(0);
       const buffer=new ArrayBuffer(samples.length*2),view=new DataView(buffer);
       for(let i=0;i<samples.length;i++){
        view.setInt16(i*2,Math.max(-1,Math.min(1,samples[i]))*32767,true);
       }
       socket.send(buffer);
      };
      this.input.connect(this.processor);
      this.processor.connect(context.destination);
      this.update("Говорите. Можно перебивать ответ голосом.");
     }else if(data.type==="interrupted"){
      this.clearAudio();
      this.update("Слушаю…");
     }else if(data.type==="audio"){
      const bytes=Uint8Array.from(atob(data.audio),char=>char.charCodeAt(0));
      if(bytes.length%2)throw Error("Неверный формат аудио.");
      const samples=context.createBuffer(1,bytes.length/2,24000),values=samples.getChannelData(0);
      const view=new DataView(bytes.buffer);
      for(let i=0;i<values.length;i++)values[i]=view.getInt16(i*2,true)/32768;
      const source=context.createBufferSource();
      source.buffer=samples;source.connect(context.destination);
      this.nextTime=Math.max(context.currentTime,this.nextTime||0);
      if(this.nextTime-context.currentTime>30)throw Error("Превышена очередь воспроизведения.");
      this.sources.add(source);source.onended=()=>this.sources.delete(source);
      source.start(this.nextTime);this.nextTime+=samples.duration;
     }else if(data.type==="dialog"){
      this.dialog(data.data);
     }else if(data.type==="transcript"){
      this.update("Вы сказали — "+data.text);
     }else if(data.type==="error"){
      this.stop(data.message);
     }
    }catch{this.stop("Не удалось обработать ответ голосовой сессии.");}
   };
  }catch(error){
   if(epoch===this.epoch)await this.stop(error.name==="NotAllowedError"?
    "Разрешите доступ к микрофону.":error.message||"Не удалось начать разговор.");
  }
 }
};
