/* Retro Atlas: each companion runs in an opaque-origin sandbox. Only its own
   progress and its own static assets cross the parent/guide message boundary. */
(() => {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const frame = $('guide-frame');
  const maxStore = 2 * 1024 * 1024;
  const channel = crypto.randomUUID();
  let activeGuide, guideBase, storageKey, progress = Object.create(null), pendingBackup;
  let fetches = 0;
  const assetWaiters = [];
  const isPreview = new URLSearchParams(location.search).get('preview') === '1';
  const storage = {
    get(key) { try { return localStorage.getItem(key); } catch { return null; } },
    set(key, value) { try { localStorage.setItem(key, value); return true; } catch { return false; } }
  };
  function report(message) { $('player-status').textContent = message; }
  function cleanProgress(input) {
    if (!input || typeof input !== 'object' || Array.isArray(input)) throw new Error('The progress data is not an object.');
    const result = Object.create(null);
    for (const [key, value] of Object.entries(input)) {
      if (key.length > 256 || typeof value !== 'string' || value.length > 512 * 1024) throw new Error('The backup contains an invalid progress value.');
      result[key] = value;
    }
    if (JSON.stringify(result).length > maxStore) throw new Error('This progress backup is too large.');
    return result;
  }
  function siteURL(path) {
    if (typeof path !== 'string' || !path || path.startsWith('/') || path.includes('\\')) throw new Error('The guide has an invalid file path.');
    const base = new URL('./', location.href), url = new URL(path, base);
    if (url.origin !== base.origin || !url.pathname.startsWith(base.pathname) || /(?:^|\/)\.\.(?:\/|$)/.test(decodeURIComponent(path))) throw new Error('The guide file is outside this library.');
    return url;
  }
  function releaseZIPURL(value, ownerOnly = false) {
    if (typeof value !== 'string' || !value.startsWith('https://github.com/')) return null;
    const match = /^https:\/\/github\.com\/([A-Za-z0-9][A-Za-z0-9-]{0,38})\/([A-Za-z0-9][A-Za-z0-9._-]{0,99})\/releases\/download\/([A-Za-z0-9][A-Za-z0-9._-]{0,119})\/([A-Za-z0-9][A-Za-z0-9._-]{0,160}\.zip)$/i.exec(value);
    if (!match || match.slice(1).some(segment => segment.includes('..')) || match[3].toLowerCase() === 'latest') return null;
    if (ownerOnly && (match[1] !== 'copperfieldmedia' || match[2] !== 'Retro-Atlas')) return null;
    return value;
  }

  function offlineURL(value) {
    const release = releaseZIPURL(value, true);
    return release ? new URL(release) : siteURL(value);
  }

  function bridgeSource() {
    // This script runs inside the sandbox. It cannot read the parent document.
    return `(${function bridge(channel, initial, quota) {
      'use strict';
      let data = Object.assign(Object.create(null), initial), serial = 0;
      const waiting = new Map();
      const send = (kind, values) => parent.postMessage(Object.assign({retroAtlas: channel, kind}, values), '*');
      const commit = (next) => {
        if (JSON.stringify(next).length > quota) throw new DOMException('Guide progress quota exceeded.', 'QuotaExceededError');
        data = next;
        send('storage', {values: data});
      };
      const api = {
        getItem(key) { key = String(key); return Object.prototype.hasOwnProperty.call(data,key) ? data[key] : null; },
        setItem(key, value) {
          key = String(key); value = String(value);
          if (key.length > 256 || value.length > 512 * 1024) throw new DOMException('Guide progress value is too large.', 'QuotaExceededError');
          const next = Object.assign(Object.create(null), data); next[key] = value; commit(next);
        },
        removeItem(key) { const next = Object.assign(Object.create(null), data); delete next[String(key)]; commit(next); },
        clear() { commit(Object.create(null)); },
        key(index) { return Object.keys(data)[Number(index)] ?? null; }
      };
      const proxy = new Proxy(api, {
        get(target, key) { if (key === 'length') return Object.keys(data).length; if (key in target) return target[key]; return data[key]; },
        set(target, key, value) { api.setItem(key, value); return true; },
        deleteProperty(target, key) { api.removeItem(key); return true; },
        ownKeys() { return Object.keys(data); },
        getOwnPropertyDescriptor(target, key) { if (Object.prototype.hasOwnProperty.call(data,key)) return {value:data[key],enumerable:true,configurable:true,writable:true}; }
      });
      Object.defineProperty(window, 'localStorage', {value:proxy});
      const nativeFetch = window.fetch.bind(window);
      window.fetch = function(input, options = {}) {
        const raw = input instanceof Request ? input.url : String(input);
        const url = new URL(raw, document.baseURI);
        if (url.protocol === 'data:' || url.protocol === 'blob:') return nativeFetch(input, options);
        if ((options.method || (input instanceof Request ? input.method : 'GET')).toUpperCase() !== 'GET') return Promise.reject(new TypeError('Companions may only read their own assets.'));
        return new Promise((resolve, reject) => {
          const id = ++serial;
          const timer = setTimeout(() => { waiting.delete(id); reject(new TypeError('Guide asset request timed out.')); }, 60000);
          waiting.set(id, {resolve,reject,timer});
          send('asset', {id, url:url.href});
        });
      };
      addEventListener('message', (event) => {
        if (event.source !== parent || event.data?.retroAtlas !== channel || event.data.kind !== 'asset-result') return;
        const message = event.data, request = waiting.get(message.id);
        if (!request) return;
        clearTimeout(request.timer); waiting.delete(message.id);
        if (message.error) request.reject(new TypeError(message.error));
        else request.resolve(new Response(message.buffer, {status:message.status, headers:message.headers}));
      });
      addEventListener('DOMContentLoaded', () => send('ready', {}), {once:true});
      addEventListener('click', (event) => {
        const link = event.target.closest?.('a[href]');
        if (!link || !event.isTrusted || link.hasAttribute('download')) return;
        try {
          const url = new URL(link.href,document.baseURI);
          if (/^https?:$/.test(url.protocol) && (link.target === '_blank' || url.origin !== new URL(document.baseURI).origin)) {
            event.preventDefault(); send('reference',{url:url.href});
          }
        } catch { /* Leave normal in-document links alone. */ }
      }, true);
    }.toString()})(${JSON.stringify(channel)},${JSON.stringify(progress).replace(/</g, '\\u003c')},${maxStore});`;
  }
  function isolatedHTML(source) {
    const origin = location.origin;
    // This reviewed owner edition bundles mGBA inside its inert HTML. Permit
    // WebAssembly compilation only for this pinned Ruby archive; JavaScript
    // eval, workers, network access and same-origin access remain unavailable.
    const rubyBattle = !isPreview && activeGuide?.community === false
      && activeGuide.id === 'pokemon-ruby'
      && activeGuide.entry === 'guides/pokemon-ruby/guide.txt'
      && activeGuide.ownerArchive?.format === 'ruby-cartridge'
      && activeGuide.ownerArchive.htmlSha256 === '2f3e65fca7824037bbc1e16692839e428c761935933c1330e8be4d255fcc6c80';
    const wasmPermission = rubyBattle ? " 'wasm-unsafe-eval'" : '';
    const csp = `default-src 'none'; script-src 'unsafe-inline'${wasmPermission} blob: ${origin}; style-src 'unsafe-inline' ${origin}; img-src data: blob: ${origin}; media-src data: blob: ${origin}; font-src data: blob: ${origin}; connect-src data: blob:; object-src 'none'; frame-src 'none'; worker-src 'none'; form-action 'none'; base-uri ${origin}`;
    const escapeAttribute = (str) => str.replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;');
    const prefix = `<meta http-equiv="Content-Security-Policy" content="${escapeAttribute(csp)}"><base href="${escapeAttribute(guideBase.href)}"><script>${bridgeSource()};(${installGuideAssetAdapters.toString()})();(${installMobileMapScrolling.toString()})();<\/script>`;
    // A contributor cannot replace the effective base URL or redirect using a meta element.
    source = source.replace(/<base\b[^>]*>/gi, '').replace(/<meta\b[^>]*http-equiv\s*=\s*["']?refresh\b[^>]*>/gi, '');
    // The trusted prefix MUST precede every byte of submitted markup. A regex
    // match for <head> could otherwise land in a comment or after an early script.
    // The HTML parser ignores the source's duplicate structural html/head tags.
    return '<!doctype html><html><head>' + prefix + '</head>' + source + '</html>';
  }
  async function handleAsset(message) {
    const reply = (value, transfer = []) => frame.contentWindow.postMessage({retroAtlas:channel, kind:'asset-result', id:message.id, ...value}, '*', transfer);
    if (!Number.isSafeInteger(message.id) || typeof message.url !== 'string') return;
    if (activeGuide.community || isPreview) { reply({error:'Community companions must have all assets embedded in their HTML.'}); return; }
    let acquired = false;
    try {
      const url = new URL(message.url);
      const decoded = decodeURIComponent(url.pathname);
      if (url.origin !== guideBase.origin || !url.pathname.startsWith(guideBase.pathname) || !decoded.startsWith(decodeURIComponent(guideBase.pathname)) || /(?:^|\/)\.\.(?:\/|$)/.test(decoded) || /%2f|%5c/i.test(url.pathname) || decoded.includes('\\') || url.username || url.password) throw new Error('This asset is outside the guide.');
      if (fetches >= 8) {
        if (assetWaiters.length >= 512) throw new Error('Too many queued guide assets.');
        await new Promise((resolve) => assetWaiters.push(resolve));
      }
      fetches++; acquired = true;
      const response = await fetch(url, {credentials:'omit',redirect:'error'});
      if (!response.ok) throw new Error(`Guide asset unavailable (${response.status}).`);
      const assetLimit = 16 * 1024 * 1024;
      if (Number(response.headers.get('content-length')) > assetLimit) throw new Error('Guide asset is too large.');
      const reader = response.body.getReader(), chunks = []; let size = 0;
      while (true) {
        const {done,value} = await reader.read();
        if (done) break;
        size += value.byteLength;
        if (size > assetLimit) { await reader.cancel(); throw new Error('Guide asset is too large.'); }
        chunks.push(value);
      }
      const bytes = new Uint8Array(size); let offset = 0;
      for (const chunk of chunks) { bytes.set(chunk,offset); offset += chunk.byteLength; }
      const buffer = bytes.buffer;
      reply({buffer,status:response.status,headers:{'content-type':response.headers.get('content-type') || 'application/octet-stream'}},[buffer]);
    } catch (error) { reply({error:error.message}); }
    finally { if (acquired) { fetches--; assetWaiters.shift()?.(); } }
  }
  addEventListener('message', (event) => {
    if (!activeGuide || event.source !== frame.contentWindow || event.origin !== 'null' || event.data?.retroAtlas !== channel) return;
    const message = event.data;
    if (message.kind === 'reference' && typeof message.url === 'string') {
      try {
        const url = new URL(message.url);
        if (!/^https?:$/.test(url.protocol) || url.username || url.password || url.href.length > 3000) return;
        $('source-domain').textContent = `This reference opens ${url.hostname} in a separate tab.`;
        $('source-link').href = url.href;
        if (!$('source-dialog').open) $('source-dialog').showModal();
      } catch { /* An invalid reference never navigates the library. */ }
      return;
    }
    if (message.kind === 'asset') { void handleAsset(message); return; }
    if (message.kind === 'storage') {
      try {
        progress = cleanProgress(message.values);
        report(isPreview ? 'Local preview. Progress is temporary and this file has not been published.' : storage.set(storageKey, JSON.stringify(progress)) ? 'Progress saved in this browser. Music and menu sounds are controlled inside the guide.' : 'Browser storage is unavailable. Use Save progress backup before leaving.');
      } catch { report('The guide tried to save more progress data than this browser player allows.'); }
    }
    if (message.kind === 'ready') {
      $('loading').hidden = true;
      frame.hidden = false;
      report(isPreview ? 'Local preview only. This file stays on your device and cannot access the library’s storage.' : 'Progress saves in this browser. Start music using the guide’s own music control.');
    }
  });
  $('hide-toolbar').addEventListener('click', () => { $('player-bar').hidden = true; $('player-status').hidden = true; $('show-toolbar').hidden = false; });
  $('show-toolbar').addEventListener('click', () => { $('player-bar').hidden = false; $('player-status').hidden = false; $('show-toolbar').hidden = true; });
  $('fullscreen').addEventListener('click', async () => {
    try { if (document.fullscreenElement) await document.exitFullscreen(); else await document.documentElement.requestFullscreen(); }
    catch { report('Fullscreen is unavailable in this browser. Hide bar gives the guide more room.'); }
  });
  $('backup').addEventListener('click', () => {
    if (!activeGuide) return;
    const payload = {format:'retro-atlas-progress',version:1,guideId:activeGuide.id,savedAt:new Date().toISOString(),values:progress};
    const url = URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)],{type:'application/json'}));
    const a = document.createElement('a'); a.href = url; a.download = `${activeGuide.id}-progress.json`; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
    report('Progress backup downloaded. Keep it to restore on another device.');
  });
  $('restore').addEventListener('change', async (event) => {
    const file = event.target.files[0]; event.target.value = '';
    if (!file || !activeGuide) return;
    try {
      if (file.size > maxStore * 2) throw new Error('This backup is too large.');
      const data = JSON.parse(await file.text());
      if (data.format !== 'retro-atlas-progress' || data.version !== 1 || data.guideId !== activeGuide.id) throw new Error('Choose a Retro Atlas progress backup for this exact guide.');
      pendingBackup = cleanProgress(data.values);
      $('restore-dialog').showModal();
    } catch (error) { report(error.message); }
  });
  $('restore-dialog').addEventListener('close', () => {
    if ($('restore-dialog').returnValue === 'restore' && pendingBackup) {
      if (storage.set(storageKey, JSON.stringify(pendingBackup))) location.reload();
      else report('Your browser did not allow the backup to be saved. Your current progress is unchanged.');
    }
    pendingBackup = null;
  });
  async function boot() {
    try {
      if (isPreview) {
        document.title = 'Local guide preview · Retro Atlas';
        $('guide-title').textContent = 'Preview a community submission';
        $('loading').querySelector('h2').textContent = 'Review the adventure before it goes live.';
        $('loading-message').textContent = 'Extract the submitted ZIP, then select its self-contained HTML file. The preview stays on this device, inside the isolated guide player. It does not approve or upload anything.';
        $('preview-picker').hidden = false;
        report('Only preview files you intend to review. Automated checks do not verify the guide’s accuracy or permissions.');
        $('preview-file').addEventListener('change', async (event) => {
          const file = event.target.files[0];
          if (!file) return;
          if (!/\.html?$/i.test(file.name) || file.size > 384 * 1024 * 1024) { report('Choose a self-contained HTML file no larger than 384 MiB.'); return; }
          activeGuide = {id:'local-preview',title:file.name,community:true};
          progress = Object.create(null);
          guideBase = new URL('guides/local-preview/', location.href);
          $('guide-title').textContent = `Local preview: ${file.name}`;
          frame.title = `Local preview of ${file.name}`;
          frame.srcdoc = isolatedHTML(await file.text());
          frame.hidden = false; $('loading').hidden = true;
        });
        return;
      }
      const id = new URLSearchParams(location.search).get('guide');
      if (!id || !/^[a-z0-9][a-z0-9-]{0,100}$/.test(id)) throw new Error('Choose a companion from the library to begin.');
      const response = await fetch('data/guides.json', {cache:'no-cache'});
      if (!response.ok) throw new Error('The library catalogue could not be loaded. Please try again.');
      const catalogue = await response.json();
      activeGuide = catalogue.guides.find((guide) => guide.id === id);
      if (!activeGuide) throw new Error('This guide is not in the published library. It may still be awaiting review.');
      if (activeGuide.availability === 'download') {
        const library = new URL('./', location.href);
        library.searchParams.set('guide', id);
        library.hash = `guide-${id}`;
        location.replace(library);
        return;
      }
      const entry = siteURL(activeGuide.entry);
      if (!entry.pathname.endsWith('.txt')) throw new Error('The guide does not have a supported isolated entry file.');
      guideBase = new URL('./', entry);
      storageKey = `retro-atlas-progress:${id}:v1`;
      try { progress = cleanProgress(JSON.parse(storage.get(storageKey) || '{}')); } catch { progress = Object.create(null); }
      document.title = `${activeGuide.title} · Retro Atlas`;
      $('guide-title').textContent = activeGuide.title;
      frame.title = `${activeGuide.title} interactive companion`;
      $('loading-message').textContent = `Opening ${activeGuide.title}. Your music and sound controls are inside the guide.`;
      if (activeGuide.download) { $('offline').href = offlineURL(activeGuide.download); $('offline').hidden = false; }
      const guideResponse = await fetch(entry, {credentials:'omit',redirect:'error'});
      if (!guideResponse.ok) throw new Error('The guide file could not be loaded. Please try again shortly.');
      const source = await guideResponse.text();
      frame.srcdoc = isolatedHTML(source);
      $('backup').disabled = false; $('restore').disabled = false;
      storage.set('retro-atlas:last-guide', JSON.stringify({id,title:activeGuide.title,opened:new Date().toISOString()}));
      setTimeout(() => { if (!$('loading').hidden) { frame.hidden = false; $('loading').hidden = true; report('Guide opened. If its artwork is still loading, allow a few moments.'); } }, 20000);
    } catch (error) {
      $('guide-title').textContent = 'Unable to open guide';
      $('loading').querySelector('h2').textContent = 'Let’s get you back to the library.';
      $('loading-message').textContent = error.message;
      report(error.message);
    }
  }
  void boot();
})();
