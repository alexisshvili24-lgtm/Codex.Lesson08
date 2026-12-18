"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const path=require("node:path");
let socket,processor,trackStopped=false,sourceStopped=false,contextClosed=false;
class Context{
 constructor(){this.sampleRate=24000;this.currentTime=1;this.destination={};}
 async resume(){}
 async close(){contextClosed=true;}
 createMediaStreamSource(){return {connect(){},disconnect(){}};}
 createScriptProcessor(){processor={connect(){},disconnect(){}};return processor;}
 createBuffer(_,length){return {duration:length/24000,getChannelData:()=>new Float32Array(length)};}
 createBufferSource(){return {connect(){},start(){},stop(){sourceStopped=true;}};}
}
class Socket{
 static OPEN=1;
 constructor(){socket=this;this.readyState=1;this.bufferedAmount=0;this.sent=[];}
 send(data){this.sent.push(data);}
 close(){this.readyState=3;}
}
const stream={getTracks:()=>[{stop(){trackStopped=true;}}]};
const context=vm.createContext({window:{AudioContext:Context,location:{href:"http://localhost:8768/"}},
 navigator:{mediaDevices:{getUserMedia:async()=>stream}},WebSocket:Socket,URL,console,
 Uint8Array,DataView,ArrayBuffer,atob:global.atob});
vm.runInContext(fs.readFileSync(path.join(__dirname,"../live.js"),"utf8"),context);
(async()=>{
 const updates=[];
 const live=new context.window.LiveConversation(text=>updates.push(text),()=>{});
 await live.start("a".repeat(32));
 const emit=data=>socket.onmessage({data:JSON.stringify(data)});
 emit({type:"ready"});
 processor.onaudioprocess({inputBuffer:{getChannelData:()=>new Float32Array([0.5,-0.5])}});
 assert.equal(socket.sent.length,1);
 assert.equal(new DataView(socket.sent[0]).getInt16(0,true),16383);
 emit({type:"audio",audio:"AAAAAA==",item_id:"audio1",turn_id:"turn1"});
 assert.equal(live.sources.size,1);
 emit({type:"interrupted"});
 assert.equal(live.sources.size,0);
 assert.ok(sourceStopped);
 const interrupted=JSON.parse(socket.sent.at(-1));
 assert.equal(interrupted.type,"playback_interrupted");
 assert.equal(interrupted.item_id,"audio1");
 assert.equal(interrupted.turn_id,"turn1");
 assert.equal(interrupted.audio_end_ms,0);
 emit({type:"audio",audio:"AAAAAA==",item_id:"audio2",turn_id:"turn2"});
 const source=[...live.sources][0];
 emit({type:"audio_done",turn_id:"turn2"});
 assert.equal(JSON.parse(socket.sent.at(-1)).type,"playback_interrupted");
 source.onended();
 const completed=JSON.parse(socket.sent.at(-1));
 assert.equal(completed.type,"playback_completed");
 assert.equal(completed.item_id,"audio2");
 await live.stop();
 assert.ok(trackStopped&&contextClosed);
 assert.equal(live.active,false);
 console.log("PASS continuous capture, PCM transmission, interruption clears playback, stop releases microphone");
})().catch(error=>{console.error(error);process.exitCode=1;});
