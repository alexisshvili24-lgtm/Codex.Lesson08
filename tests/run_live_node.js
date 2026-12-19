"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const path=require("node:path");
let socket,processor,trackStopped=false,sourceStopped=false,contextClosed=false,nativeRate=48000;
class Context{
 constructor(options){assert.equal(options?.sampleRate,undefined,"AEC graph must use the device native rate");this.sampleRate=nativeRate;this.currentTime=1;this.destination={};}
 async resume(){}
 async close(){contextClosed=true;}
 createMediaStreamSource(){return {connect(){},disconnect(){}};}
 createScriptProcessor(){processor={connect(){},disconnect(){}};return processor;}
 createBuffer(_,length,rate){assert.equal(rate,nativeRate);return {duration:length/rate,getChannelData:()=>new Float32Array(length)};}
 createBufferSource(){return {connect(){},start(){},stop(){sourceStopped=true;}};}
}
class Socket{
 static OPEN=1;
 constructor(){socket=this;this.readyState=1;this.bufferedAmount=0;this.sent=[];}
 send(data){this.sent.push(data);}
 close(){this.readyState=3;}
}
const track={stop(){trackStopped=true;},getSettings:()=>({echoCancellation:true,noiseSuppression:true,autoGainControl:true})};
const stream={getTracks:()=>[track],getAudioTracks:()=>[track]};
const context=vm.createContext({window:{AudioContext:Context,location:{href:"http://localhost:8768/"}},
 navigator:{mediaDevices:{getUserMedia:async()=>stream}},WebSocket:Socket,URL,console,
 Uint8Array,DataView,ArrayBuffer,atob:global.atob});
vm.runInContext(fs.readFileSync(path.join(__dirname,"../live.js"),"utf8"),context);
const Clock=context.window.LivePcmClock;
for(const [from,to] of [[48000,24000],[24000,48000]]){
 const signal=Float32Array.from({length:5000},(_,i)=>Math.sin(2*Math.PI*1000*i/from));
 const whole=new Clock(from,to),split=new Clock(from,to);
 const a=[...whole.convert(signal),...whole.flush()],b=[];
 for(let i=0;i<signal.length;i+=137)b.push(...split.convert(signal.subarray(i,i+137)));
 b.push(...split.flush());
 assert.equal(a.length,5000*to/from);
 assert.deepEqual(a,b,"streaming FIR must preserve phase across chunks");
 const rms=Math.sqrt(a.slice(100,-100).reduce((sum,x)=>sum+x*x,0)/(a.length-200));
 assert.ok(Math.abs(rms-Math.SQRT1_2)<0.02,"voice-band gain must be preserved");
}
const aliasInput=Float32Array.from({length:4800},(_,i)=>Math.sin(2*Math.PI*18000*i/48000));
const lowPass=new Clock(48000,24000);
const aliased=[...lowPass.convert(aliasInput),...lowPass.flush()].slice(100,-100);
assert.ok(Math.sqrt(aliased.reduce((sum,x)=>sum+x*x,0)/aliased.length)<0.02,"downsampling needs an anti-alias filter");
const native=new Clock(44100,44100),unchanged=new Float32Array([0.1,0.2]);
assert.equal(native.convert(unchanged),unchanged);
const pcm=Buffer.alloc(128).toString("base64");
(async()=>{
 const updates=[];
 let rendered=false;
 const live=new context.window.LiveConversation(text=>updates.push(text),()=>{rendered=true;return true;});
 await live.start("a".repeat(32));
 socket.onopen();
 const audioConfig=JSON.parse(socket.sent[0]);
 assert.equal(audioConfig.type,"audio_config");
 assert.equal(audioConfig.sample_rate,24000);
 assert.equal(audioConfig.native_rate,48000);
 assert.equal(audioConfig.echo_cancellation,true);
 const emit=data=>socket.onmessage({data:JSON.stringify(data)});
 emit({type:"ready",sample_rate:24000});
 processor.onaudioprocess({inputBuffer:{getChannelData:()=>new Float32Array(128).fill(0.5)}});
 assert.equal(socket.sent.length,2);
 assert.ok(Math.abs(new DataView(socket.sent[1]).getInt16(40,true)-16383)<3);
 emit({type:"dialog",turn_id:"offer-turn",data:{proposal:{id:"offer-1"}}});
 assert.ok(rendered,"proposal must render before its acknowledgement");
 assert.deepEqual(JSON.parse(socket.sent.at(-1)),{type:"proposal_presented",proposal_id:"offer-1",turn_id:"offer-turn"});
 emit({type:"audio",audio:pcm,sample_rate:24000,item_id:"audio1",turn_id:"turn1"});
 assert.equal(live.sources.size,1);
 processor.onaudioprocess({inputBuffer:{getChannelData:()=>new Float32Array(128).fill(0.25)}});
 assert.equal(socket.sent.filter(value=>value instanceof ArrayBuffer).length,2,"capture continues during playback");
 emit({type:"interrupted"});
 assert.equal(live.sources.size,0);
 assert.ok(sourceStopped);
 const interrupted=JSON.parse(socket.sent.at(-1));
 assert.equal(interrupted.type,"playback_interrupted");
 assert.equal(interrupted.item_id,"audio1");
 assert.equal(interrupted.turn_id,"turn1");
 assert.equal(interrupted.audio_end_ms,0);
 emit({type:"audio",audio:pcm,sample_rate:24000,item_id:"audio2",turn_id:"turn2"});
 emit({type:"audio_done",turn_id:"turn2"});
 assert.equal(JSON.parse(socket.sent.at(-1)).type,"playback_interrupted");
 for(const source of [...live.sources])source.onended();
 const completed=JSON.parse(socket.sent.at(-1));
 assert.equal(completed.type,"playback_completed");
 assert.equal(completed.item_id,"audio2");
 let local=null;
 context.window.SpeechSynthesisUtterance=class{constructor(text){this.text=text;}};
 context.window.speechSynthesis={
  getVoices:()=>[{localService:false,lang:"ru-RU"},{localService:true,lang:"ru-RU"}],
  speak:utterance=>{local=utterance;},
  cancel:()=>{local=null;}
 };
 emit({type:"notice",fallback_text:"Максимум 10 гостей.",message:"Нет звука"});
 assert.equal(local.text,"Максимум 10 гостей.");
 assert.equal(local.voice.localService,true);
 emit({type:"interrupted"});
 assert.equal(local,null);
 context.window.speechSynthesis.getVoices=()=>[];
 emit({type:"notice",fallback_text:"Максимум 10 гостей.",message:"Нет звука"});
 assert.match(updates.at(-1),/голос недоступен/);
 assert.equal(live.active,true);
 await live.stop();
 assert.ok(trackStopped&&contextClosed);
 assert.equal(live.active,false);
 nativeRate=44100;
 await live.start("b".repeat(32));
 socket.onopen();
 assert.equal(JSON.parse(socket.sent[0]).sample_rate,44100);
 emit({type:"ready",sample_rate:44100});
 emit({type:"audio",audio:pcm,sample_rate:44100,item_id:"audio3",turn_id:"turn3"});
 assert.equal(live.sources.size,1);
 await live.stop();
 nativeRate=48000;
 await live.start("c".repeat(32));
 socket.onopen();
 emit({type:"ready",sample_rate:44100});
 assert.equal(live.active,false,"rate mismatch must fail before capture");
 await live.stop();
 console.log("PASS native 48/44.1 kHz graph, streaming FIR phase/duration/anti-alias, continuous capture during playback, interruption and tail completion, rate mismatch and cleanup");
})().catch(error=>{console.error(error);process.exitCode=1;});
