/* This function is serialized into the isolated guide by player.js. */
function installMobileMapScrolling() {
  'use strict';
  if (!matchMedia('(pointer: coarse)').matches) return;

  const surfaces = '.oot-map,.rom-view,.rom-viewport,.map-viewport,.map-stage,.a3d-viewport';
  const style = document.createElement('style');
  style.textContent = [
    '[data-ra-touch-map]:not([data-ra-map-active]),',
    '[data-ra-touch-map]:not([data-ra-map-active]) :where(*) {touch-action:pan-y pinch-zoom!important}',
    '[data-ra-touch-map][data-ra-map-active]{touch-action:none!important}',
    'button[data-ra-map-control]{position:absolute;z-index:100;inset:.5rem .5rem auto auto;',
    'display:inline-flex;align-items:center;justify-content:center;box-sizing:border-box;min-height:44px;',
    'padding:.45rem .75rem;border:1px solid #aab8cb;border-radius:.5rem;background:#111b29;color:#fff;',
    'font:600 .875rem/1.25 system-ui,sans-serif;cursor:pointer;touch-action:manipulation!important}',
    'button[data-ra-map-control="done"]{position:fixed;z-index:2147483647;',
    'inset:auto auto max(1rem,env(safe-area-inset-bottom)) 50%;transform:translateX(-50%);white-space:nowrap}',
    'button[data-ra-map-control]:focus-visible{outline:3px solid #f1c06f;outline-offset:2px}',
    'button[data-ra-map-control][hidden]{display:none!important}',
    // The Zelda welcome cards have a 490px minimum height on phones.
    // The player's toolbar can leave less than that inside the iframe.
    '.welcome-shade{grid-template-rows:minmax(0,1fr)}',
    '.welcome-shade>.welcome[role="dialog"]{min-height:0!important;max-height:100%!important;',
    'overflow-y:auto!important;overscroll-behavior-y:contain}',
    // Zelda keeps the document fixed: the workspace must own vertical scrolling.
    '#app > .shell > main.workspace#main-content{min-height:0;overflow-y:auto!important;}'
  ].join('');
  document.head.append(style);

  let active = null;
  const mounted = new WeakMap();
  const mapFor = (node) => node?.closest?.('[data-ra-touch-map]');
  const done = document.createElement('button');
  done.type = 'button';
  done.dataset.raMapControl = 'done';
  done.textContent = 'Done moving map';
  done.hidden = true;

  function stop(restoreFocus = false) {
    if (!active) return;
    const start = mounted.get(active);
    active.removeAttribute('data-ra-map-active');
    if (start) {
      start.hidden = false;
      if (restoreFocus && start.isConnected) start.focus({preventScroll:true});
    }
    active = null;
    done.hidden = true;
  }
  function showDone() {
    (document.fullscreenElement || document.body).append(done);
    done.hidden = false;
  }
  function prepare(map) {
    if (mounted.has(map) || map.parentElement?.closest(surfaces)) return;
    map.dataset.raTouchMap = '';
    const start = document.createElement('button');
    start.type = 'button';
    start.dataset.raMapControl = 'start';
    start.textContent = 'Move map';
    start.setAttribute('aria-label', 'Move map. Otherwise swipe to scroll the page.');
    mounted.set(map,start);
    map.append(start);
    start.addEventListener('click', (event) => {
      event.stopPropagation();
      stop();
      active = map;
      map.dataset.raMapActive = '';
      start.hidden = true;
      showDone();
      if (!event.detail) done.focus({preventScroll:true});
    });
  }
  function scan(node) {
    if (node.nodeType !== Node.ELEMENT_NODE) return;
    if (node.matches(surfaces)) prepare(node);
    node.querySelectorAll(surfaces).forEach(prepare);
  }
  // Prevent map pointer capture in reading mode, without cancelling normal
  // browser scrolling or ordinary button and marker click events.
  function allowPageSwipe(event) {
    if (event.pointerType !== 'touch' || event.target.closest?.('[data-ra-map-control]')) return;
    const map = mapFor(event.target);
    if (map && map !== active) event.stopImmediatePropagation();
    else if (event.type === 'pointerdown' && active && !map) stop();
  }
  for (const type of ['pointerdown','pointermove','pointerup']) {
    document.addEventListener(type, allowPageSwipe, {capture:true, passive:true});
  }
  done.addEventListener('click', (event) => {
    event.stopPropagation();
    stop(!event.detail);
  });
  document.addEventListener('keydown', (event) => {
    if (active && event.key === 'Escape') stop(true);
  });
  document.addEventListener('fullscreenchange', () => {
    if (active && document.fullscreenElement?.contains(active)) showDone();
    else stop();
  });
  document.addEventListener('DOMContentLoaded', () => {
    scan(document.body);
    new MutationObserver((records) => {
      if (active && !active.isConnected) stop();
      for (const record of records) {
        if (record.type === 'attributes') {
          if (active && !active.getClientRects().length) stop();
        } else {
          for (const node of record.addedNodes) scan(node);
          const map = mapFor(record.target);
          const button = map && mounted.get(map);
          if (button && button.parentNode !== map) map.append(button);
        }
      }
    }).observe(document.body,{childList:true,subtree:true,attributes:true,attributeFilter:['hidden']});
  },{once:true});
}
