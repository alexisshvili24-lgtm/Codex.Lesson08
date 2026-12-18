"use strict";
window.LiveConversation=class{
 constructor(update,dialog){
  this.update=update;
  this.dialog=dialog;
  this.socket=null;
  this.context=null;
  this.stream=null;
  this.sources=new Set();
  this.playback=new Map();
  this.epoch=0;
  this.active=false;
 }
 clearAudio(){
  for(const [itemId,item] of this.playback){
   if(item.reported)continue;
   item.reported=true;
   if(this.socket?.readyState===WebSocket.OPEN){
    const played=Math.max(0,Math.min((this.context?.currentTime||0)-item.start,item.duration));
    this.socket.send(JSON.stringify({type:"playback_interrupted",item_id:itemId,
     turn_id:item.turnId,audio_end_ms:Math.floor(played*1000)}));
   }
  }
  for(const source of this.sources){try{source.stop();}catch{}}
  this.sources.clear();
  this.playback.clear();
  this.nextTime=0;
 }
 completePlayback(itemId,item){
  if(!item.done||item.pending||item.reported)return;
  item.reported=true;
  if(this.socket?.readyState===WebSocket.OPEN){
   this.socket.send(JSON.stringify({type:"playback_completed",item_id:itemId,turn_id:item.turnId}));
  }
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
      if(this.nextTime-context.currentTime>120)throw Error("Превышена очередь воспроизведения.");
      let item=this.playback.get(data.item_id);
      if(!item){
       item={turnId:data.turn_id,start:this.nextTime,duration:0,pending:0,done:false,reported:false};
       this.playback.set(data.item_id,item);
      }
      item.duration+=samples.duration;item.pending++;
      this.sources.add(source);source.onended=()=>{
       this.sources.delete(source);item.pending--;
       this.completePlayback(data.item_id,item);
      };
      source.start(this.nextTime);this.nextTime+=samples.duration;
     }else if(data.type==="audio_done"){
      for(const [itemId,item] of this.playback){
       if(item.turnId===data.turn_id){item.done=true;this.completePlayback(itemId,item);}
      }
     }else if(data.type==="dialog"){
      this.dialog(data.data);
     }else if(data.type==="transcript"){
      this.update("Вы сказали — "+data.text);
     }else if(data.type==="notice"){
      this.update(data.message);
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
