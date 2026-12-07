/* Execute the actual iframe adapter with controlled DOM mutation delivery and
   broker responses. This reproduces the browser race without network access. */
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import vm from 'node:vm';

const source=await readFile(new URL('../site/assets/asset-adapters.js',import.meta.url),'utf8');
const base='https://example.test/guides/addams/';
const gallery='assets/gallery.png',crypt='assets/crypt.png',stairs='assets/stairs.png';
const animated='assets/bat.webp',still='assets/bat.png';

function environment(){
  const records=[],requests=[],blobs=new Map(),roots=[],intersections=new Set();
  let observer,intersectionCallback,sequence=0;
  function mutation(target,record){if(target.isConnected)records.push({target,...record});}
  class Element extends EventTarget{
    constructor(){super();this.nodeType=1;this.isConnected=false;this.attrs=new Map();this.children=[];
      this.style={getPropertyValue:()=>'',getPropertyPriority:()=>'',setProperty(){}};}
    getAttribute(name){return this.attrs.get(name)??null;}
    setAttribute(name,value){this.attrs.set(name,String(value));mutation(this,{type:'attributes',attributeName:name});}
    setAttributeNS(_namespace,name,value){Element.prototype.setAttribute.call(this,name,value);}
    removeAttribute(name){this.attrs.delete(name);mutation(this,{type:'attributes',attributeName:name});}
    querySelectorAll(){return this.children.flatMap(child=>[child,...child.querySelectorAll()]);}
  }
  class ImageElement extends Element{
    constructor(){super();this.loading='eager';}
    get src(){const value=this.getAttribute('src');return value===null?'':new URL(value,base).href;}
    set src(value){Element.prototype.setAttribute.call(this,'src',value);}
    decode(){return Promise.resolve();}
  }
  class MediaElement extends Element{
    constructor(){super();this.playCount=0;this.pauseCount=0;this.loadCount=0;}
    get src(){const value=this.getAttribute('src');return value===null?'':new URL(value,base).href;}
    set src(value){Element.prototype.setAttribute.call(this,'src',value);}
    play(){this.playCount++;return Promise.resolve();}
    pause(){this.pauseCount++;}
    load(){this.loadCount++;}
  }
  class NativeAudio extends MediaElement{}
  class AssetURL extends URL{
    static createObjectURL(blob){const url='blob:fixture-'+(++sequence);blobs.set(url,blob);return url;}
    static revokeObjectURL(url){blobs.delete(url);}
  }
  const document={baseURI:base,documentElement:{},querySelectorAll:()=>roots};
  const context={document,Element,HTMLImageElement:ImageElement,HTMLMediaElement:MediaElement,
    Audio:NativeAudio,Node:{ELEMENT_NODE:1},URL:AssetURL,Event,DOMException,Blob,
    MutationObserver:class{constructor(callback){observer=callback;}observe(){}takeRecords(){return records.splice(0);}},
    IntersectionObserver:class{constructor(callback){intersectionCallback=callback;}observe(el){intersections.add(el);}unobserve(el){intersections.delete(el);}},
    fetch(url){return new Promise(resolve=>requests.push({url,resolve,responded:false}));}
  };
  context.window=context;
  vm.runInNewContext(source+'\ninstallGuideAssetAdapters();',context,{timeout:1000});
  function append(element){element.isConnected=true;roots.push(element);records.push({type:'childList',addedNodes:[element],removedNodes:[]});}
  function flush(){let count=0;while(records.length){assert.ok(count++<30,'Mutation observer did not settle');observer(records.splice(0));}}
  async function settle(){for(let i=0;i<5;i++){await new Promise(resolve=>setImmediate(resolve));flush();}}
  function requested(path){return requests.filter(request=>request.url===new URL(path,base).href);}
  function reply(path){const pending=requested(path).filter(request=>!request.responded);assert.ok(pending.length,'Expected a broker request for '+path);
    for(const request of pending){request.responded=true;request.resolve({ok:true,blob:async()=>new Blob([path],{type:path.endsWith('.ogg')?'audio/ogg':'image/png'})});}}
  async function respond(path){await settle();reply(path);await settle();}
  async function pixels(element){const url=element.getAttribute('src');assert.ok(blobs.has(url),'Expected broker Blob src, received '+url);return blobs.get(url).text();}
  function markup(path,{lazy=false,media=false}={}){const el=media?new MediaElement():new ImageElement();el.loading=lazy?'lazy':'eager';Element.prototype.setAttribute.call(el,'src',path);append(el);return el;}
  function nativeAttribute(element,value){if(value===null)Element.prototype.removeAttribute.call(element,'src');else Element.prototype.setAttribute.call(element,'src',value);}
  function intersect(element){assert.ok(intersections.has(element),'Expected lazy image to be observed');intersectionCallback([{target:element,isIntersecting:true}]);}
  function styleMutation(element){records.push({type:'attributes',attributeName:'style',target:element});}
  return{context,ImageElement,MediaElement,markup,append,flush,settle,requested,respond,reply,pixels,nativeAttribute,intersect,styleMutation};
}

const checks=[];
async function check(label,run){await run();checks.push(label);}

await check('property replacement before childList/style delivery keeps the latest scene',async()=>{
  const t=environment(),image=t.markup(gallery);image.src=crypt;t.styleMutation(image);t.flush();
  await t.respond(crypt);assert.equal(await t.pixels(image),crypt);assert.equal(t.requested(gallery).length,0);
  assert.equal(image.src,new URL(crypt,base).href);
});
await check('setAttribute and setAttributeNS replacement before childList delivery',async()=>{
  for(const setter of [(image)=>image.setAttribute('src',crypt),(image)=>image.setAttributeNS(null,'src',crypt)]){
    const t=environment(),image=t.markup(gallery);setter(image);t.flush();await t.respond(crypt);
    assert.equal(await t.pixels(image),crypt);assert.equal(t.requested(gallery).length,0);
  }
});
await check('rapid replacement and an older broker reply cannot restore stale artwork',async()=>{
  const t=environment(),image=t.markup(gallery);image.src=crypt;t.flush();await t.settle();
  image.src=stairs;t.flush();await t.respond(stairs);assert.equal(await t.pixels(image),stairs);
  await t.respond(crypt);assert.equal(await t.pixels(image),stairs);
});
await check('genuine native attribute updates override pending and already applied sources',async()=>{
  const t=environment(),image=t.markup(gallery);image.src=crypt;t.flush();await t.settle();
  t.nativeAttribute(image,stairs);t.flush();await t.respond(stairs);await t.respond(crypt);
  assert.equal(await t.pixels(image),stairs);
  t.nativeAttribute(image,gallery);t.flush();await t.respond(gallery);assert.equal(await t.pixels(image),gallery);
});
await check('same-value native writes and logical setters retain their actual order',async()=>{
  for(const media of [false,true]){
    const t=environment(),image=t.markup(gallery,{media});image.src=crypt;await t.settle();
    t.nativeAttribute(image,gallery);t.flush();await t.respond(gallery);await t.respond(crypt);
    assert.equal(await t.pixels(image),gallery,'Later same-value native write must win');
    const u=environment(),other=u.markup(gallery,{media});u.nativeAttribute(other,gallery);other.src=crypt;u.flush();
    await u.respond(crypt);assert.equal(await u.pixels(other),crypt,'Later logical setter must win');
    assert.equal(u.requested(gallery).length,0);
  }
});
await check('a queued native change takes precedence over a completing broker response',async()=>{
  const t=environment(),image=t.markup(gallery);image.src=crypt;t.flush();await t.settle();
  t.nativeAttribute(image,gallery);t.reply(crypt);await t.settle();await t.respond(gallery);
  assert.equal(await t.pixels(image),gallery);
});
await check('native src removal or data replacement cancels the outstanding source',async()=>{
  for(const replacement of [null,'data:image/png;base64,c3RpbGw=']){
    const t=environment(),image=t.markup(gallery);image.src=crypt;t.flush();await t.settle();
    t.nativeAttribute(image,replacement);t.flush();await t.respond(crypt);
    assert.equal(image.getAttribute('src'),replacement);
  }
});
await check('lazy still/animation changes retain the latest choice before and after visibility',async()=>{
  const t=environment(),image=t.markup(animated,{lazy:true});image.src=still;t.flush();await t.settle();
  assert.equal(t.requested(animated).length,0);assert.equal(t.requested(still).length,0);
  t.intersect(image);await t.respond(still);assert.equal(await t.pixels(image),still);
  image.src=animated;t.flush();t.intersect(image);await t.respond(animated);assert.equal(await t.pixels(image),animated);
  image.src=still;t.flush();t.intersect(image);await t.settle();assert.equal(await t.pixels(image),still);
});
await check('a genuine native lazy src update replaces its not-yet-started request',async()=>{
  const t=environment(),image=t.markup(animated,{lazy:true});image.src=animated;t.flush();
  t.nativeAttribute(image,still);t.flush();t.intersect(image);await t.respond(still);
  assert.equal(await t.pixels(image),still);assert.equal(t.requested(animated).length,0);
});
await check('lazy insertion and multiple native mutations in one batch keep the final source',async()=>{
  const t=environment(),image=t.markup(gallery,{lazy:true});t.nativeAttribute(image,crypt);t.flush();t.intersect(image);
  await t.respond(crypt);assert.equal(await t.pixels(image),crypt);
  const u=environment(),other=u.markup(gallery,{lazy:true});other.src=gallery;u.flush();
  u.nativeAttribute(other,stairs);u.nativeAttribute(other,crypt);u.flush();u.intersect(other);
  await u.respond(crypt);assert.equal(await u.pixels(other),crypt);assert.equal(u.requested(stairs).length,0);
});
await check('media childList delivery and stale replies preserve playback cancellation',async()=>{
  const t=environment(),audio=t.markup('assets/old.ogg',{media:true});audio.src='assets/first.ogg';t.flush();await t.settle();
  const firstPlay=audio.play().then(()=>null,error=>error.name);
  audio.src='assets/second.ogg';const latestPlay=audio.play();t.styleMutation(audio);t.flush();
  await t.respond('assets/second.ogg');await latestPlay;await t.respond('assets/first.ogg');
  assert.equal(await firstPlay,'AbortError');assert.equal(audio.playCount,1);assert.equal(await t.pixels(audio),'assets/second.ogg');
  assert.equal(t.requested('assets/old.ogg').length,0);
});
await check('ordinary inserted markup is still brokered once',async()=>{
  const t=environment(),image=t.markup(gallery);t.flush();await t.respond(gallery);
  assert.equal(await t.pixels(image),gallery);t.styleMutation(image);t.flush();await t.settle();
  assert.equal(t.requested(gallery).length,1);
});

console.log(JSON.stringify({status:'passed',checks},null,2));
