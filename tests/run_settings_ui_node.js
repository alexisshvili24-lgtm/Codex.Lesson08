/* Dependency-free DOM model for executing the actual app.js and shared
 * UI scenarios when a real browser is unavailable. Not a browser test.
 * Node built-ins only; accepts the JSON tree generated from actual HTML.
 */
"use strict";
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const root=path.resolve(__dirname,"..");
const fixturePath=process.argv[2];
if(!fixturePath)throw Error("Supply isolated DOM JSON fixture path");
class SimEvent{
 constructor(type,options={}){this.type=type;this.bubbles=!!options.bubbles;this.defaultPrevented=false;this.target=null;}
 preventDefault(){this.defaultPrevented=true;}
}
let doc;
class Element{
 constructor(tag,attrs={},children=[]){
  this.tagName=tag.toUpperCase();this.attributes={...attrs};this.dataset={};
  for(const [k,v] of Object.entries(attrs))if(k.startsWith("data-"))this.dataset[k.slice(5)]=v;
  this.className=attrs.class||"";this.id=attrs.id||"";this.type=attrs.type||"";
  this.hidden=Object.hasOwn(attrs,"hidden");this.disabled=Object.hasOwn(attrs,"disabled");
  this.children=[];this.parentElement=null;this.listeners={};this.scrollTop=0;this._text="";this._value=attrs.value||"";
  for(const child of children){
   if(Object.hasOwn(child,"text"))this._text+=child.text;
   else this.append(new Element(child.tag,child.attrs,child.children));
  }
  if(this.tagName==="SELECT"&&this.children.length)this._value=this.children[0].value;
 }
 get value(){return this._value;}
 set value(v){this._value=String(v);}
 get textContent(){return this._text+this.children.map(c=>c.textContent).join("");}
 set textContent(v){this._text=String(v);this.replaceChildren();}
 append(...items){for(const item of items){item.parentElement=this;this.children.push(item);}}
 replaceChildren(...items){for(const c of this.children)c.parentElement=null;this.children=[];this.append(...items);}
 setAttribute(k,v){this.attributes[k]=String(v);}
 getAttribute(k){return this.attributes[k]??null;}
 hasAttribute(k){return Object.hasOwn(this.attributes,k);}
 addEventListener(type,fn){(this.listeners[type]??=[]).push(fn);}
 dispatchEvent(event){
  if(!event.target)event.target=this;event.currentTarget=this;
  for(const fn of this.listeners[event.type]||[])fn(event);
  if(event.bubbles&&this.parentElement)this.parentElement.dispatchEvent(event);
  return !event.defaultPrevented;
 }
 click(){if(!this.disabled)this.dispatchEvent(new SimEvent("click",{bubbles:true}));}
 focus(){if(!this.disabled)doc.activeElement=this;}
 closest(selector){for(let e=this;e;e=e.parentElement)if(matches(e,selector))return e;return null;}
}
function matches(element,selector){
 if(selector===".history"||selector===".pages")return element.className.split(/\s+/).includes(selector.slice(1));
 if(selector==="[data-view]")return Object.hasOwn(element.dataset,"view");
 const m=/^\.pages button\[data-view(?:="([^"]+)")?\]$/.exec(selector);
 if(m)return element.tagName==="BUTTON"&&Object.hasOwn(element.dataset,"view")&&
  (!m[1]||element.dataset.view===m[1])&&!!element.parentElement?.closest(".pages");
 throw Error("Unexpected selector "+selector);
}
const tree=JSON.parse(fs.readFileSync(fixturePath,"utf8"));
const top=new Element(tree.tag,tree.attrs,tree.children);
function* walk(node){yield node;for(const c of node.children)yield* walk(c);}
doc={
 getElementById:id=>[...walk(top)].find(x=>x.id===id)||null,
 querySelectorAll:selector=>[...walk(top)].filter(x=>matches(x,selector)),
 querySelector:selector=>doc.querySelectorAll(selector)[0]||null,
 createElement:tag=>new Element(tag),createElementNS:(_,tag)=>new Element(tag),activeElement:null,
 body:[...walk(top)].find(x=>x.tagName==="BODY")
};
const windowListeners={};
const context=vm.createContext({document:doc,Event:SimEvent,URLSearchParams,TextEncoder,TextDecoder,
 Blob,AbortController,URL:{},navigator:{},isSecureContext:true,
 crypto:require("node:crypto").webcrypto,setTimeout,clearTimeout,console,
 addEventListener:(type,fn)=>{(windowListeners[type]??=[]).push(fn);},
 dispatchEvent:event=>{for(const fn of windowListeners[event.type]||[])fn(event);}
});
context.window=context;
const appPath=process.argv[3]||path.join(root,"app.js");
for(const filename of [path.join(root,"tests/settings_ui_fixture.js"),path.join(root,"live.js"),appPath]){
 vm.runInContext(fs.readFileSync(filename,"utf8"),context,{filename});
}
(async()=>{
 const passed=await context.runSettingsUIRegression();
 const out=doc.getElementById("ui-regression-result");
 if(!out)throw Error("Missing UI fixture result");
 console.log("DOM MODEL ONLY (no browser/network)");
 console.log(out.textContent);
 if(!passed||out.dataset.result!=="PASS")process.exitCode=1;
})().catch(error=>{console.error(error.message);process.exitCode=1;});
