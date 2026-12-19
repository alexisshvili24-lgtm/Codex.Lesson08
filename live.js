"use strict";
// Device-native audio keeps Firefox AEC on its native clock. Only the wire
// boundary converts 48 <-> 24 kHz. A stateful windowed-sinc FIR prevents aliasing
// and preserves phase across arbitrary capture/playback chunk boundaries.
window.LivePcmClock=class{
 constructor(from,to){
  if(from!==to&&from!==2*to&&to!==2*from)throw Error("Неподдерживаемое преобразование аудио.");
  this.same=from===to;this.step=from/to;
  this.samples=[];this.base=0;this.total=0;this.position=0;this.closed=false;
  const cutoff=Math.min(1,to/from)*0.9;
  this.kernels=[0,0.5].map(phase=>{
   const weights=[];
   for(let j=-15;j<=16;j++){
    const distance=j-phase;
    weights.push(Math.abs(distance)>=16?0:
     (distance===0?cutoff:Math.sin(Math.PI*cutoff*distance)/(Math.PI*distance))*
      (0.5+0.5*Math.cos(Math.PI*distance/16)));
   }
   const gain=weights.reduce((sum,value)=>sum+value,0);
   return weights.map(value=>value/gain);
  });
 }
 convert(samples){
  if(this.closed)throw Error("Аудиопоток уже завершён.");
  if(this.same)return samples;
  for(const sample of samples)this.samples.push(sample);
  this.total+=samples.length;
  return this.render(false);
 }
 flush(){
  if(this.closed)return new Float32Array(0);
  this.closed=true;
  return this.same?new Float32Array(0):this.render(true);
 }
 render(final){
  const output=[],limit=final?this.total:this.total-16;
  for(;this.position<limit;this.position+=this.step){
   const center=Math.floor(this.position),phase=Math.round((this.position-center)*2);
   const weights=this.kernels[phase];
   let value=0;
   for(let j=0;j<32;j++){
    const index=center-15+j;
    if(index>=0&&index<this.total)value+=this.samples[index-this.base]*weights[j];
   }
   output.push(value);
  }
  const keep=Math.max(0,Math.floor(this.position)-15);
  this.samples=this.samples.slice(keep-this.base);this.base=keep;
  return Float32Array.from(output);
 }
};
window.LiveConversation=class{
 constructor(update,dialog,cost){
  this.cost=cost;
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
 speakLocally(text,message){
  const synth=window.speechSynthesis;
  const voice=synth?.getVoices().find(v=>v.localService&&/^ru([-_]|$)/i.test(v.lang));
  if(!voice||!window.SpeechSynthesisUtterance){
   this.update(message+" Локальный русский голос недоступен.");
   return;
  }
  const utterance=new window.SpeechSynthesisUtterance(text);
  utterance.voice=voice;
  utterance.lang=voice.lang;
  this.localSpeech=utterance;
  utterance.onend=utterance.onerror=event=>{
   if(this.localSpeech!==utterance)return;
   this.localSpeech=null;
   this.update(event.type==="error"?message:"Говорите. Можно перебивать ответ голосом.");
  };
  this.update("Резервная озвучка локальным голосом.");
  synth.speak(utterance);
 }
 clearAudio(){
  if(this.localSpeech){
   this.localSpeech=null;
   window.speechSynthesis.cancel();
  }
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
 queueAudio(itemId,item,values){
  if(!values.length)return;
  const context=this.context,buffer=context.createBuffer(1,values.length,context.sampleRate);
  buffer.getChannelData(0).set(values);
  const source=context.createBufferSource();
  source.buffer=buffer;source.connect(context.destination);
  this.nextTime=Math.max(context.currentTime,this.nextTime||0);
  if(this.nextTime-context.currentTime>120)throw Error("Превышена очередь воспроизведения.");
  if(item.start===null)item.start=this.nextTime;
  item.duration+=buffer.duration;item.pending++;
  this.sources.add(source);source.onended=()=>{
   this.sources.delete(source);item.pending--;
   this.completePlayback(itemId,item);
  };
  source.start(this.nextTime);this.nextTime+=buffer.duration;
 }
 async stop(message="Разговор завершён."){
  this.epoch++;
  this.active=false;
  const socket=this.socket;
  this.socket=null;
  if(socket){
   socket.onopen=socket.onclose=socket.onmessage=socket.onerror=null;
   if(socket.readyState===WebSocket.OPEN&&this.cost){
    const stopped=this.epoch;
    socket.onmessage=event=>{
     if(this.epoch!==stopped)return;
     const data=JSON.parse(event.data);
     if(data.type==="cost")this.cost(data.dialog_id,data.costs);
    };
    socket.send(JSON.stringify({type:"finish"}));
    const timeout=setTimeout(()=>socket.close(),5000);
    socket.onclose=()=>clearTimeout(timeout);
   }else socket.close();
  }
  this.processor?.disconnect();
  this.input?.disconnect();
  this.processor=null;
  this.captureClock=null;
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
   // Keep capture, playback and AEC on the device's native audio clock.
   // Convert at the wire boundary only, not at the browser/device boundary.
   const context=new window.AudioContext({latencyHint:"interactive"});
   this.context=context;
   await context.resume();
   const stream=await navigator.mediaDevices.getUserMedia({audio:{
    channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true},video:false});
   if(epoch!==this.epoch){stream.getTracks().forEach(track=>track.stop());return;}
   this.stream=stream;
   if(![24000,44100,48000].includes(context.sampleRate)){
    throw Error("Для живого разговора нужна частота аудиоустройства 24, 44,1 или 48 кГц.");
   }
   // Yandex accepts 24 and 44.1 kHz input, but rejects native 48 kHz.
   const wireRate=context.sampleRate===48000?24000:context.sampleRate;
   this.captureClock=new window.LivePcmClock(context.sampleRate,wireRate);
   const capture=stream.getAudioTracks()[0]?.getSettings?.()||{};
   if(capture.echoCancellation===false)throw Error("Браузер отключил эхоподавление микрофона. Проверьте настройки аудио.");
   const url=new URL("/api/dialogs/live/"+dialogId,window.location.href);
   url.protocol=url.protocol==="https:"?"wss:":"ws:";
   const socket=new WebSocket(url);
   this.socket=socket;
   socket.onopen=()=>{
    if(epoch!==this.epoch)return;
    socket.send(JSON.stringify({type:"audio_config",sample_rate:wireRate,native_rate:context.sampleRate,
     capture_rate:capture.sampleRate??null,
     echo_cancellation:capture.echoCancellation??null,
     noise_suppression:capture.noiseSuppression??null,auto_gain_control:capture.autoGainControl??null}));
   };
   socket.onerror=()=>{if(epoch===this.epoch)this.stop("Не удалось подключиться к голосовой сессии.");};
   socket.onclose=()=>{if(epoch===this.epoch)this.stop("Сессия закрыта. Проверьте историю диалога.");};
   socket.onmessage=event=>{
    if(epoch!==this.epoch)return;
    try{
     const data=JSON.parse(event.data);
     if(data.type==="ready"){
      if(data.sample_rate!==wireRate)throw Error("Не совпадает частота голосовой сессии.");
      this.input=context.createMediaStreamSource(stream);
      this.processor=context.createScriptProcessor(4096,1,1);
      this.processor.onaudioprocess=audio=>{
       if(epoch!==this.epoch||socket.readyState!==WebSocket.OPEN)return;
       if(socket.bufferedAmount>240000){this.stop("Передача звука задержалась. Сессия закрыта.");return;}
       const samples=this.captureClock.convert(audio.inputBuffer.getChannelData(0));
       if(!samples.length)return;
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
      if(this.localSpeech)this.clearAudio();
      if(data.sample_rate!==wireRate)throw Error("Не совпадает частота ответа.");
      const bytes=Uint8Array.from(atob(data.audio),char=>char.charCodeAt(0));
      if(bytes.length%2)throw Error("Неверный формат аудио.");
      const values=new Float32Array(bytes.length/2);
      const view=new DataView(bytes.buffer);
      for(let i=0;i<values.length;i++)values[i]=view.getInt16(i*2,true)/32768;
      let item=this.playback.get(data.item_id);
      if(!item){
       item={turnId:data.turn_id,start:null,duration:0,pending:0,done:false,reported:false,
        clock:new window.LivePcmClock(wireRate,context.sampleRate)};
       this.playback.set(data.item_id,item);
      }
      this.queueAudio(data.item_id,item,item.clock.convert(values));
     }else if(data.type==="audio_done"){
      for(const [itemId,item] of this.playback){
       if(item.turnId===data.turn_id){
        this.queueAudio(itemId,item,item.clock.flush());
        item.done=true;this.completePlayback(itemId,item);
       }
      }
     }else if(data.type==="cost"){
      this.cost?.(data.dialog_id,data.costs);
     }else if(data.type==="dialog"){
      const displayed=this.dialog(data.data);
      if(displayed===true&&data.data.proposal){
       socket.send(JSON.stringify({type:"proposal_presented",proposal_id:data.data.proposal.id,turn_id:data.turn_id}));
      }
     }else if(data.type==="transcript"){
      this.update("Вы сказали — "+data.text);
     }else if(data.type==="notice"){
      if(data.fallback_text)this.speakLocally(data.fallback_text,data.message);
      else this.update(data.message);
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
