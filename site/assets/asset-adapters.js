/* Serialize this function into the opaque iframe after its fetch broker and
   before the companion's own JavaScript. No parent DOM access is required. */
function installGuideAssetAdapters() {
  'use strict';
  if (window.__retroAssetAdaptersInstalled) return;
  Object.defineProperty(window, '__retroAssetAdaptersInstalled', {value:true});

  const imageDescriptor = Object.getOwnPropertyDescriptor(HTMLImageElement.prototype, 'src');
  const mediaDescriptor = Object.getOwnPropertyDescriptor(HTMLMediaElement.prototype, 'src');
  const nativeSetAttribute = Element.prototype.setAttribute;
  const nativeSetAttributeNS = Element.prototype.setAttributeNS;
  const nativeRemoveAttribute = Element.prototype.removeAttribute;
  const nativePlay = HTMLMediaElement.prototype.play;
  const nativePause = HTMLMediaElement.prototype.pause;
  const nativeLoad = HTMLMediaElement.prototype.load;
  const nativeImageDecode = HTMLImageElement.prototype.decode;
  const NativeAudio = window.Audio;
  const states = new WeakMap();
  const backgroundStates = new WeakMap();
  const cache = new Map();
  const queued = [];
  const pendingMutations = [];
  const ownSourceMutations = new WeakSet();
  let observer = null, processingMutations = false, drainScheduled = false;
  const memoryLimit = 48 * 1024 * 1024;
  let cachedBytes = 0, active = 0, completed = 0, tick = 0;

  function trimCache() {
    if (cachedBytes <= memoryLimit) return;
    const disposable = [...cache.values()].filter(entry => entry.url && entry.refs === 0).sort((a,b) => a.used-b.used);
    for (const entry of disposable) {
      if (cachedBytes <= memoryLimit) break;
      cache.delete(entry.key);
      cachedBytes -= entry.bytes;
      URL.revokeObjectURL(entry.url);
    }
  }
  function pump() {
    queued.sort((a,b) => a.priority-b.priority);
    while (active < 6 && queued.length) {
      const job = queued.shift();
      active++;
      Promise.resolve().then(job.run).then(job.resolve,job.reject).finally(() => { active--; pump(); });
    }
  }
  function schedule(run, isMedia) {
    return new Promise((resolve,reject) => { queued.push({run,resolve,reject,priority:isMedia?0:1}); pump(); });
  }
  function resolveSource(value) {
    const url = new URL(String(value),document.baseURI);
    if (url.protocol === 'blob:' || url.protocol === 'data:') return null;
    if (url.origin !== new URL(document.baseURI).origin || !/^https?:$/.test(url.protocol)) return null;
    const fragment = url.hash;
    url.hash = '';
    return {key:url.href,fragment};
  }
  function acquire(source,isMedia) {
    let entry = cache.get(source.key);
    if (!entry) {
      entry = {key:source.key,refs:0,used:++tick,url:null,bytes:0,promise:null};
      cache.set(entry.key,entry);
      entry.promise = schedule(async () => {
        // window.fetch is the already-installed, path-restricted parent broker.
        const response = await window.fetch(entry.key,{credentials:'omit'});
        if (!response.ok) throw new Error('Guide asset could not be loaded.');
        const blob = await response.blob();
        entry.url = URL.createObjectURL(blob);
        entry.bytes = blob.size;
        cachedBytes += blob.size;
        completed++;
        trimCache();
        return entry.url;
      },isMedia).catch(error => { cache.delete(entry.key); throw error; });
    }
    entry.refs++;
    entry.used = ++tick;
    let released = false;
    return {
      promise:entry.promise.then(url => url+source.fragment),
      release() {
        if (released) return;
        released = true;
        entry.refs = Math.max(0,entry.refs-1);
        entry.used = ++tick;
        trimCache();
      }
    };
  }
  function getState(element) {
    let state = states.get(element);
    if (!state) {
      state = {generation:0,playGeneration:0,requested:null,pending:null,release:null,start:null,source:null,reflected:null};
      states.set(element,state);
    }
    return state;
  }
  function forgetSource(state) {
    state.generation++;
    state.playGeneration++;
    if (state.release) { state.release(); state.release=null; }
    state.pending = null;
    state.start = null;
  }
  const lazyImages = typeof IntersectionObserver === 'function' ? new IntersectionObserver(entries => {
    for (const entry of entries) if (entry.isIntersecting) {
      lazyImages.unobserve(entry.target);
      const state = states.get(entry.target);
      if (state?.start) state.start();
    }
  },{rootMargin:'400px'}) : null;

  function flushMutations(records = []) {
    pendingMutations.push(...records,...(observer?.takeRecords() || []));
    if (processingMutations) return;
    processingMutations = true;
    try {
      while (pendingMutations.length) {
        adaptMutations(pendingMutations.splice(0));
        pendingMutations.push(...(observer?.takeRecords() || []));
      }
    } finally { processingMutations = false; }
  }
  function writeNativeSource(element,write) {
    // Keep author mutations in order, and identify our own reflected writes by
    // their actual MutationRecords rather than by comparing source strings.
    // An author may intentionally write the same old src while a swap loads.
    pendingMutations.push(...(observer?.takeRecords() || []));
    write();
    const records=observer?.takeRecords() || [];
    for (const record of records) if (record.type === 'attributes' && record.attributeName === 'src' && record.target === element) ownSourceMutations.add(record);
    pendingMutations.push(...records);
    if (!processingMutations && pendingMutations.length && !drainScheduled) {
      drainScheduled = true;
      Promise.resolve().then(() => { drainScheduled=false; flushMutations(); });
    }
  }

  function setSource(element,value,descriptor,isMedia) {
    // Earlier native attribute writes must be observed before this later
    // property/setAttribute request becomes authoritative.
    if (!processingMutations) flushMutations();
    const raw = String(value);
    let source;
    try { source = resolveSource(raw); } catch { source = null; }
    const state = getState(element);
    if (lazyImages && !isMedia) lazyImages.unobserve(element);
    forgetSource(state);
    state.requested = raw;
    state.source = source;
    // A setter can run immediately after innerHTML/append, before the observer
    // sees that insertion. Keep the old reflected attribute as a known baseline
    // while the newer requested source is waiting for the broker.
    state.reflected = element.getAttribute('src');
    if (!source || !raw) {
      writeNativeSource(element,() => descriptor.set.call(element,raw));
      state.reflected = element.getAttribute('src');
      return;
    }
    const generation = state.generation;
    if (isMedia) nativePause.call(element);
    let start;
    const started = new Promise(resolve => { start=resolve; });
    state.start = () => { state.start=null; start(); };
    state.pending = started.then(async () => {
      if (generation !== state.generation) return;
      const handle = acquire(source,isMedia);
      state.release = handle.release;
      try {
        const blobURL = await handle.promise;
        // A native attribute change queued before this response is a newer
        // request even if its observer callback has not run yet.
        flushMutations();
        if (generation !== state.generation) { handle.release(); return; }
        if (!isMedia) {
          // Once loaded, the image holds its decoded pixels. The object URL can
          // then be evicted without tainting its canvas/WebGL origin.
          const release = () => {
            element.removeEventListener('load',release);
            element.removeEventListener('error',release);
            handle.release();
            if (generation === state.generation) state.release=null;
          };
          element.addEventListener('load',release);
          element.addEventListener('error',release);
        } else {
          // Detached one-shot effects must not retain every audio Blob forever.
          // Playing/paused looping tracks remain pinned until replaced.
          const release = () => {
            element.removeEventListener('ended',release);
            element.removeEventListener('error',release);
            handle.release();
            if (generation === state.generation) state.release=null;
          };
          element.addEventListener('ended',release);
          element.addEventListener('error',release);
        }
        writeNativeSource(element,() => descriptor.set.call(element,blobURL));
        state.reflected = element.getAttribute('src');
      } catch (error) {
        handle.release();
        if (generation === state.generation) {
          state.release=null;
          element.dispatchEvent(new Event('error'));
          throw error;
        }
      }
    });
    // Image setters have no Promise consumer. Attach a rejection handler while
    // leaving the original rejecting promise available to media.play().
    state.pending.catch(() => {});
    if (!isMedia && element.loading === 'lazy' && element.isConnected && lazyImages) {
      writeNativeSource(element,() => nativeRemoveAttribute.call(element,'src'));
      state.reflected = element.getAttribute('src');
      lazyImages.observe(element);
    } else state.start();
  }

  function installSourceProperty(prototype,descriptor,isMedia) {
    Object.defineProperty(prototype,'src',{
      configurable:descriptor.configurable,enumerable:descriptor.enumerable,
      get() {
        const state=states.get(this);
        if (state?.source && state.requested) return new URL(state.requested,document.baseURI).href;
        return descriptor.get.call(this);
      },
      set(value) { setSource(this,value,descriptor,isMedia); }
    });
    prototype.setAttribute = function(name,value) {
      if (String(name).toLowerCase() === 'src') { setSource(this,value,descriptor,isMedia); return; }
      return nativeSetAttribute.call(this,name,value);
    };
    prototype.setAttributeNS = function(namespace,name,value) {
      if ((namespace === null || namespace === '') && String(name).toLowerCase() === 'src') {
        setSource(this,value,descriptor,isMedia); return;
      }
      return nativeSetAttributeNS.call(this,namespace,name,value);
    };
  }
  installSourceProperty(HTMLImageElement.prototype,imageDescriptor,false);
  installSourceProperty(HTMLMediaElement.prototype,mediaDescriptor,true);
  if (nativeImageDecode) HTMLImageElement.prototype.decode = function() {
    const state=states.get(this);
    if (!state?.pending) return nativeImageDecode.call(this);
    if (state.start) { lazyImages?.unobserve(this); state.start(); }
    return state.pending.then(() => nativeImageDecode.call(this));
  };

  HTMLMediaElement.prototype.play = function() {
    const state=states.get(this);
    if (!state?.pending) return nativePlay.call(this);
    const sourceGeneration=state.generation, playGeneration=state.playGeneration;
    return state.pending.then(() => {
      if (state.generation !== sourceGeneration || state.playGeneration !== playGeneration) {
        throw new DOMException('Playback was cancelled while its asset loaded.','AbortError');
      }
      return nativePlay.call(this);
    });
  };
  HTMLMediaElement.prototype.pause = function() {
    const state=states.get(this);
    if (state) state.playGeneration++;
    return nativePause.call(this);
  };
  HTMLMediaElement.prototype.load = function() {
    const state=states.get(this);
    if (!state?.pending) return nativeLoad.call(this);
    const generation=state.generation;
    state.pending.then(() => { if (generation === state.generation) nativeLoad.call(this); }).catch(() => {});
  };
  function AudioWithBroker(source) {
    const element=new NativeAudio();
    if (source !== undefined) element.src=source;
    return element;
  }
  AudioWithBroker.prototype=NativeAudio.prototype;
  Object.setPrototypeOf(AudioWithBroker,NativeAudio);
  window.Audio=AudioWithBroker;

  function forgetBackground(element, restore) {
    const state=backgroundStates.get(element);
    if (!state) return;
    backgroundStates.delete(element);
    for (const handle of state.handles) handle.release();
    // A detached page can be inserted again later. Restore its original URL
    // before the unpinned Blob is eligible for eviction from the shared cache.
    if (restore && state.applied && element.style.getPropertyValue('background-image') === state.applied) {
      element.style.setProperty('background-image',state.requested,state.priority);
    }
  }
  function adaptInlineBackground(element) {
    if (!element.style || !element.isConnected) return;
    const value=element.style.getPropertyValue('background-image');
    const previous=backgroundStates.get(element);
    if (previous && (value === previous.requested || value === previous.applied)) return;
    forgetBackground(element,false);
    if (!value || !/url\(/i.test(value)) return;
    // CSSOM supplies the browser-parsed inline value. Replace only its image
    // URLs, preserving gradients, crop coordinates and every other property.
    const matches=[];
    const pattern=/url\(\s*(?:"((?:\\.|[^"\\])*)"|'((?:\\.|[^'\\])*)'|([^)]*))\s*\)/gi;
    let match;
    while ((match=pattern.exec(value))) {
      const raw=(match[1] ?? match[2] ?? match[3]).trim();
      // Escaped CSS identifiers need a full CSS decoder; leave those untouched
      // rather than reinterpret them as a different URL.
      if (raw.includes('\\')) continue;
      let source;
      try { source=resolveSource(raw); } catch { source=null; }
      if (source) matches.push({start:match.index,end:pattern.lastIndex,source});
    }
    if (!matches.length) return;
    const state={requested:value,applied:null,priority:element.style.getPropertyPriority('background-image'),
      handles:matches.map(match => acquire(match.source,false))};
    backgroundStates.set(element,state);
    Promise.all(state.handles.map(handle => handle.promise)).then(urls => {
      if (backgroundStates.get(element) !== state || !element.isConnected) return;
      let rewritten='',position=0;
      matches.forEach((match,index) => {
        rewritten+=value.slice(position,match.start)+'url('+JSON.stringify(urls[index])+')';
        position=match.end;
      });
      rewritten+=value.slice(position);
      element.style.setProperty('background-image',rewritten,state.priority);
      state.applied=element.style.getPropertyValue('background-image');
      // Backgrounds have no load event, so keep the Blob pinned while the
      // element uses it. Style replacement/removal releases the same handle.
    }).catch(() => {
      if (backgroundStates.get(element) === state) {
        for (const handle of state.handles) handle.release();
      }
    });
  }
  function adaptMarkupElement(element,sourceMutation = false,nativeSource = null) {
    adaptInlineBackground(element);
    const isImage=element instanceof HTMLImageElement, isMedia=element instanceof HTMLMediaElement;
    if (!isImage && !isMedia) return;
    const state=states.get(element);
    const raw=sourceMutation?nativeSource:element.getAttribute('src');
    if (state && raw === state.reflected && !sourceMutation) {
      // Child-list/style records must not restore stale markup over a newer
      // property/setAttribute request. Native src mutation records remain
      // authoritative even when they deliberately repeat this old value.
      if (isImage && state.start && element.isConnected) {
        if (element.loading === 'lazy' && lazyImages) lazyImages.observe(element);
        else state.start();
      }
      return;
    }
    if (!raw) {
      if (state) {
        if (isImage && lazyImages) lazyImages.unobserve(element);
        forgetSource(state);
        state.requested=raw;state.source=null;state.reflected=raw;
      }
      return;
    }
    if (!state && /^(?:data|blob):/i.test(raw)) return;
    setSource(element,raw,isMedia?mediaDescriptor:imageDescriptor,isMedia);
  }
  function adaptMutations(records) {
    // Snapshot the final author value before processing this batch. Lazy
    // adaptation may remove src, so later records must not read that removal
    // as if it were the author's last request. Only the latest src record for
    // an element needs to be applied; child-list/style work remains separate.
    const sources = new Map();
    for (const record of records) if (record.type === 'attributes' && record.attributeName === 'src' && !ownSourceMutations.has(record)) {
      sources.set(record.target,{record,value:record.target.getAttribute('src')});
    }
    for (const record of records) {
      if (record.type === 'attributes') {
        if (ownSourceMutations.has(record)) continue;
        if (record.attributeName === 'src') {
          const source=sources.get(record.target);
          if (source?.record === record) adaptMarkupElement(record.target,true,source.value);
        } else adaptMarkupElement(record.target);
        continue;
      }
      for (const node of record.addedNodes) if (node.nodeType === Node.ELEMENT_NODE) {
        adaptMarkupElement(node);
        node.querySelectorAll('img,audio[src],video[src],[style]').forEach(element => adaptMarkupElement(element));
      }
      for (const node of record.removedNodes) if (node.nodeType === Node.ELEMENT_NODE && !node.isConnected) {
        forgetBackground(node,true);
        node.querySelectorAll('[style]').forEach(element => forgetBackground(element,true));
        // Avoid retaining discarded book pages in IntersectionObserver.
        if (lazyImages) {
          if (node instanceof HTMLImageElement) lazyImages.unobserve(node);
          node.querySelectorAll('img').forEach(image => lazyImages.unobserve(image));
        }
      }
    }
  }
  observer=new MutationObserver(flushMutations);
  observer.observe(document.documentElement,{subtree:true,childList:true,attributes:true,attributeFilter:['src','style']});
  document.querySelectorAll('img[src],audio[src],video[src],[style]').forEach(element => adaptMarkupElement(element));
  // Debug counters only; this object exposes no parent state or credentials.
  Object.defineProperty(window,'__retroAssetAdapterInfo', {value:Object.freeze({
    get cachedBytes(){return cachedBytes;},get cachedAssets(){return cache.size;},
    get queued(){return queued.length;},get active(){return active;},get completed(){return completed;}
  })});
}
