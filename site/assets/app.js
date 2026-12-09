'use strict';

(() => {
  const REPOSITORY = 'copperfieldmedia/Retro-Atlas';
  const REPO_URL = `https://github.com/${REPOSITORY}`;
  const STORAGE_KEY = 'retro-atlas:shelf:v1';
  const LAST_GUIDE_KEY = 'retro-atlas:last-guide';
  const DOWNLOAD_CACHE_KEY = 'retro-atlas:downloads:v1';
  const DOWNLOAD_CACHE_AGE = 15 * 60 * 1000;
  const page = document.body.dataset.page;
  const $ = (selector, context = document) => context.querySelector(selector);
  const $$ = (selector, context = document) => [...context.querySelectorAll(selector)];
  let toastTimer;

  function notify(message) {
    const toast = $('#toast');
    if (!toast) return;
    toast.textContent = message;
    toast.classList.add('visible');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove('visible'), 2600);
  }

  function readStorage(key, fallback) {
    try {
      const data = localStorage.getItem(key);
      return data ? JSON.parse(data) : fallback;
    } catch (_) { return fallback; }
  }

  function writeStorage(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); return true; }
    catch (_) { return false; }
  }

  function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function icon(name) {
    const paths = {
      bookmark: ['M6 4h12v17l-6-4-6 4V4Z'],
      download: ['M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5'],
      book: ['M3 4h5c2.5 0 4 1.5 4 4 0-2.5 1.5-4 4-4h5v15h-5c-2.5 0-4 1-4 3 0-2-1.5-3-4-3H3V4Z', 'M12 8v14']
    };
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('aria-hidden', 'true');
    for (const d of paths[name] || paths.book) {
      const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
      path.setAttribute('d', d);
      svg.append(path);
    }
    return svg;
  }

  // Catalogue paths are served from this project. Do not give untrusted metadata
  // a javascript: link or the ability to load tracking pixels from another host.
  function assetURL(value, allowRepository = false) {
    if (typeof value !== 'string' || !value.trim()) return null;
    try {
      const url = new URL(value, document.baseURI);
      if (url.origin === location.origin && /^https?:$/.test(url.protocol)) return url.href;
      if (allowRepository && url.protocol === 'https:' && url.hostname === 'github.com' && url.pathname.startsWith(`/${REPOSITORY}/`)) return url.href;
    } catch (_) {}
    return null;
  }

  function releaseZIPURL(value, ownerOnly = false) {
    if (typeof value !== 'string' || !value.startsWith('https://github.com/')) return null;
    const match = /^https:\/\/github\.com\/([A-Za-z0-9][A-Za-z0-9-]{0,38})\/([A-Za-z0-9][A-Za-z0-9._-]{0,99})\/releases\/download\/([A-Za-z0-9][A-Za-z0-9._-]{0,119})\/([A-Za-z0-9][A-Za-z0-9._-]{0,160}\.zip)$/i.exec(value);
    if (!match || match.slice(1).some(segment => segment.includes('..')) || match[3].toLowerCase() === 'latest') return null;
    if (ownerOnly && (match[1] !== 'copperfieldmedia' || match[2] !== 'Retro-Atlas')) return null;
    return value;
  }

  function offlineURL(guide) {
    const contributor = guide.community === true && guide.downloadSource === 'contributor';
    return releaseZIPURL(guide.download, !contributor) || (contributor ? null : assetURL(guide.download));
  }

  function playerURL(id) {
    const url = new URL('./play.html', document.baseURI);
    url.searchParams.set('guide', id);
    return url.href;
  }

  function recordOpened(id) { writeStorage(LAST_GUIDE_KEY, { id, opened: new Date().toISOString() }); }

  function shortPlatform(platform) {
    return String(platform || 'Classic games')
      .replace('Mega Drive / Genesis', 'Mega Drive')
      .replace('Super Nintendo Entertainment System', 'SNES')
      .replace('Nintendo Entertainment System', 'NES');
  }

  function formatSize(bytes) {
    const number = Number(bytes);
    return Number.isFinite(number) && number > 0 ? `${(number / 1_000_000).toLocaleString('en-GB', {minimumFractionDigits:1, maximumFractionDigits:1})} MB` : 'ZIP';
  }

  function guideUpdateDate(guide) {
    for (const value of [guide.updated, guide.added]) {
      if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) continue;
      const date = new Date(`${value}T00:00:00Z`);
      if (!Number.isFinite(date.getTime()) || date.toISOString().slice(0, 10) !== value) continue;
      return { value, label: date.toLocaleDateString('en-GB', {
        day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC'
      }) };
    }
    return null;
  }

  function setupLibrary() {
    let guides = [];
    let platform = 'all';
    let savedOnly = false;
    let loading = false;
    let showcaseIds = [];
    let landingCard = new URLSearchParams(location.search).get('guide');
    const downloadCounts = new Map();
    let downloadsLoading = true;
    const stored = readStorage(STORAGE_KEY, []);
    let saved = new Set(Array.isArray(stored) ? stored.filter(value => typeof value === 'string') : []);

    function validDownloadCount(record) {
      return record && Number.isSafeInteger(record.count) && record.count >= 0
        && Number.isSafeInteger(record.updatedAt) && record.updatedAt > 0
        && record.updatedAt <= Date.now() + 60_000;
    }

    function guideDownloadURLs(guide) {
      return [...new Set([guide?.download, ...(Array.isArray(guide?.previousDownloads) ? guide.previousDownloads : [])]
        .map(value => releaseZIPURL(value, true)).filter(Boolean))];
    }

    function paintDownloadCount(node) {
      const guide = guides.find(item => item.id === node.dataset.downloadCount);
      const urls = guideDownloadURLs(guide);
      const baseline = Number.isSafeInteger(guide?.downloadBaseline) && guide.downloadBaseline > 0
        ? guide.downloadBaseline : 0;
      const records = urls.map(url => downloadCounts.get(url)).filter(validDownloadCount);
      const total = records.reduce((sum, item) => sum + item.count, baseline);
      const complete = records.length === urls.length && (urls.length > 0 || baseline > 0);
      if (Number.isSafeInteger(total) && (complete || baseline > 0)) {
        const number = total.toLocaleString('en-GB');
        node.textContent = complete ? `${number} ${total === 1 ? 'download' : 'downloads'}` : `${number}+ downloads`;
        if (records.length && complete) {
          const updated = new Date(Math.min(...records.map(item => item.updatedAt))).toLocaleString('en-GB');
          node.title = `Total offline downloads. Last checked ${updated}.`;
        } else {
          node.title = complete ? 'Total offline downloads.' : 'Known offline downloads. The complete total is temporarily unavailable.';
        }
      } else {
        node.textContent = downloadsLoading ? 'Checking downloads…' : 'Downloads unavailable';
        node.title = 'Download counts are temporarily unavailable. You can still open and download this guide.';
      }
    }

    function paintDownloadCounts() {
      $$('[data-download-count]', $('#guide-grid')).forEach(paintDownloadCount);
    }

    async function loadDownloadCounts() {
      const urls = new Set(guides.flatMap(guideDownloadURLs));
      const cached = readStorage(DOWNLOAD_CACHE_KEY, null);
      for (const url of urls) {
        const record = cached?.counts?.[url];
        if (validDownloadCount(record)) downloadCounts.set(url, record);
      }
      paintDownloadCounts();
      const now = Date.now();
      const fresh = [...urls].every(url => {
        const record = downloadCounts.get(url);
        return validDownloadCount(record) && now - record.updatedAt < DOWNLOAD_CACHE_AGE;
      });
      const coolingDown = Number.isSafeInteger(cached?.retryAfter)
        && cached.retryAfter > now && cached.retryAfter <= now + 2 * 60 * 1000;
      if (!urls.size || fresh || coolingDown) {
        downloadsLoading = false;
        paintDownloadCounts();
        return;
      }

      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 12_000);
      const found = new Set();
      let failed = false;
      try {
        // One metadata request normally covers every card. Older releases are
        // paginated only when a current guide's exact ZIP has not been found.
        for (let pageNumber = 1; pageNumber <= 10; pageNumber += 1) {
          const response = await fetch(`https://api.github.com/repos/${REPOSITORY}/releases?per_page=100&page=${pageNumber}`, {
            credentials: 'omit', referrerPolicy: 'no-referrer', redirect: 'error',
            cache: 'no-cache', signal: controller.signal,
            headers: { Accept: 'application/vnd.github+json' }
          });
          if (!response.ok) throw new Error('Download counts unavailable');
          const releases = await response.json();
          if (!Array.isArray(releases)) throw new Error('Invalid release metadata');
          for (const release of releases) {
            if (!release || release.draft || !Array.isArray(release.assets)) continue;
            for (const asset of release.assets) {
              if (!asset || asset.state !== 'uploaded' || !urls.has(asset.browser_download_url)
                || !Number.isSafeInteger(asset.download_count) || asset.download_count < 0) continue;
              downloadCounts.set(asset.browser_download_url, { count: asset.download_count, updatedAt: Date.now() });
              found.add(asset.browser_download_url);
            }
          }
          if (found.size === urls.size || releases.length < 100) break;
        }
        failed = found.size < urls.size;
      } catch (_) {
        failed = true; // Retain any verified cached or partially refreshed counts.
      } finally {
        clearTimeout(timeout);
        downloadsLoading = false;
        writeStorage(DOWNLOAD_CACHE_KEY, {
          counts: Object.fromEntries([...downloadCounts].filter(([url]) => urls.has(url))),
          retryAfter: failed ? Date.now() + 2 * 60 * 1000 : 0
        });
        paintDownloadCounts();
      }
    }

    function updateSavedCount() { $('#saved-count').textContent = String(saved.size); }

    function saveGuide(id, button) {
      const wasSaved = saved.has(id);
      if (wasSaved) saved.delete(id); else saved.add(id);
      const persisted = writeStorage(STORAGE_KEY, [...saved]);
      button.setAttribute('aria-pressed', String(saved.has(id)));
      const title = guides.find(guide => guide.id === id)?.title || 'Guide';
      button.setAttribute('aria-label', `${saved.has(id) ? 'Remove' : 'Save'} ${title} ${saved.has(id) ? 'from' : 'to'} your shelf`);
      updateSavedCount();
      notify(persisted ? (wasSaved ? 'Removed from your shelf' : 'Saved to your shelf') : 'Shelf updated for this visit; browser storage is unavailable.');
      if (savedOnly) render();
    }

    function card(guide) {
      const article = element('article', 'guide-card');
      article.dataset.guide = guide.id;
      if (guide.coverStyle === 'character') article.dataset.coverStyle = 'character';
      if (guide.coverRendering === 'pixelated') article.dataset.coverRendering = 'pixelated';
      const online = guide.availability === 'showcase';
      const play = online ? playerURL(guide.id) : null;
      article.id = `guide-${guide.id}`;
      article.dataset.availability = online ? 'showcase' : 'download';
      article.tabIndex = -1;
      const art = element(online ? 'a' : 'div', 'card-art');
      if (online) {
        art.href = play;
        art.setAttribute('aria-label', `Play ${guide.title} online`);
        art.addEventListener('click', () => recordOpened(guide.id));
      }
      const imageURL = assetURL(guide.cover);
      const initials = String(guide.title || '?').split(/\s+/).slice(0, 2).map(word => word[0]).join('');
      if (imageURL) {
        const image = element('img');
        image.src = imageURL;
        image.alt = '';
        image.loading = 'lazy';
        image.decoding = 'async';
        image.width = guide.coverWidth || 720;
        image.height = guide.coverHeight || 400;
        image.addEventListener('error', () => image.replaceWith(element('span', 'art-placeholder', initials)), { once: true });
        art.append(image);
      } else art.append(element('span', 'art-placeholder', initials));
      art.append(element('span', 'card-platform', shortPlatform(guide.platform).toUpperCase()));
      article.append(art);

      const bookmark = element('button', 'bookmark-button');
      bookmark.type = 'button';
      bookmark.setAttribute('aria-pressed', String(saved.has(guide.id)));
      bookmark.setAttribute('aria-label', `${saved.has(guide.id) ? 'Remove' : 'Save'} ${guide.title} ${saved.has(guide.id) ? 'from' : 'to'} your shelf`);
      bookmark.append(icon('bookmark'));
      bookmark.addEventListener('click', () => saveGuide(guide.id, bookmark));
      article.append(bookmark);

      const body = element('div', 'card-body');
      const kicker = element('p', 'card-kicker');
      kicker.append(element('span', '', guide.genre || 'Interactive companion'));
      kicker.append(element('span', 'availability-badge', online ? 'Showcase' : 'Download only'));
      if (guide.year) kicker.append(element('span', 'sep', '·'), element('span', '', String(guide.year)));
      body.append(kicker);
      const heading = element('h3');
      if (online) {
        const titleLink = element('a', '', guide.title);
        titleLink.href = play;
        titleLink.addEventListener('click', () => recordOpened(guide.id));
        heading.append(titleLink);
      } else heading.textContent = guide.title;
      body.append(heading, element('p', 'card-description', guide.description || 'An interactive companion for your next playthrough.'));
      if (Array.isArray(guide.features) && guide.features.length) {
        const features = element('ul', 'card-features');
        for (const feature of guide.features.slice(0, 4)) features.append(element('li', '', String(feature)));
        body.append(features);
      }
      const author = element('p', 'card-author', `By ${guide.author || 'Retro Atlas'}`);
      if (guide.community) author.append(element('span', 'community-mark', 'Community'));
      body.append(author);
      const metadata = element('div', 'card-meta');
      const updated = guideUpdateDate(guide);
      if (updated) {
        const updatedRow = element('p', 'card-updated', 'Last updated ');
        const date = element('time', '', updated.label);
        date.dateTime = updated.value;
        updatedRow.append(date);
        metadata.append(updatedRow);
      }
      const countRow = element('p', 'card-download-count');
      const count = element('span');
      count.dataset.downloadCount = guide.id;
      paintDownloadCount(count);
      countRow.append(icon('download'), count);
      if (guide.downloadSource !== 'contributor') metadata.append(countRow);
      body.append(metadata);
      article.append(body);
      const footer = element('div', 'card-footer');
      if (online) {
        const open = element('a', 'open-guide', 'Play online');
        open.href = play;
        open.prepend(icon('book'));
        open.addEventListener('click', () => recordOpened(guide.id));
        footer.append(open);
      }
      const downloadURL = offlineURL(guide);
      if (downloadURL) {
        const download = element('a', 'download-guide');
        download.href = downloadURL;
        download.rel = 'noopener noreferrer';
        download.setAttribute('download', '');
        download.setAttribute('aria-label', `Download ZIP for ${guide.title}`);
        download.title = `Download offline edition${guide.sizeBytes ? ` · ${formatSize(guide.sizeBytes)}` : ''}`;
        download.append(icon('download'), element('span', '', 'Download ZIP'));
        if (!online && guide.sizeBytes) download.append(element('small', 'download-size', formatSize(guide.sizeBytes)));
        footer.append(download);
        if (guide.community && guide.downloadSource === 'contributor') {
          const source = element('a', 'contributor-link', 'Contributor repository');
          source.href = 'https://github.com' + new URL(downloadURL).pathname.split('/').slice(0, 3).join('/');
          source.rel = 'noopener noreferrer';
          footer.append(source);
        }
      }
      article.append(footer);
      return article;
    }

    function render() {
      const search = $('#guide-search').value.trim().toLocaleLowerCase();
      const genre = $('#genre-filter').value;
      const order = $('#sort-order').value;
      let matches = guides.filter(guide => {
        const haystack = [guide.title, guide.subtitle, guide.platform, guide.genre, guide.author, guide.description, ...(guide.features || [])].filter(Boolean).join(' ').toLocaleLowerCase();
        return (platform === 'all' || guide.platform === platform)
          && (genre === 'all' || guide.genre === genre)
          && (!savedOnly || saved.has(guide.id))
          && (!search || haystack.includes(search));
      });
      if (order === 'featured') {
        const rank = new Map(showcaseIds.map((id, index) => [id, index]));
        matches.sort((a, b) => (rank.get(a.id) ?? Infinity) - (rank.get(b.id) ?? Infinity));
      }
      if (order === 'title') matches.sort((a, b) => a.title.localeCompare(b.title));
      if (order === 'newest') matches.sort((a, b) => (Date.parse(b.added) || 0) - (Date.parse(a.added) || 0));
      $('#guide-grid').replaceChildren(...matches.map(card));
      $('#guide-grid').setAttribute('aria-busy', 'false');
      $('#empty-state').hidden = matches.length > 0 || loading;
      $('#results-count').textContent = `${matches.length} ${matches.length === 1 ? 'companion' : 'companions'}${savedOnly ? ' on your shelf' : ' to explore'}${search ? ` matching “${$('#guide-search').value.trim()}”` : ''}`;
    }

    function populateFilters() {
      const filters = $('#platform-filters');
      filters.replaceChildren();
      for (const value of ['all', ...new Set(guides.map(guide => guide.platform).filter(Boolean))]) {
        const button = element('button', `filter-chip${value === platform ? ' active' : ''}`, value === 'all' ? 'All systems' : shortPlatform(value));
        button.type = 'button';
        button.dataset.platform = value;
        button.setAttribute('aria-pressed', String(value === platform));
        button.addEventListener('click', () => {
          platform = value;
          $$('[data-platform]', filters).forEach(chip => {
            const active = chip.dataset.platform === value;
            chip.classList.toggle('active', active);
            chip.setAttribute('aria-pressed', String(active));
          });
          render();
        });
        filters.append(button);
      }
      const genres = $('#genre-filter');
      const previous = genres.value;
      genres.replaceChildren();
      const all = element('option', '', 'All genres'); all.value = 'all'; genres.append(all);
      for (const genre of [...new Set(guides.map(guide => guide.genre).filter(Boolean))].sort()) {
        const option = element('option', '', genre); option.value = genre; genres.append(option);
      }
      if ([...genres.options].some(option => option.value === previous)) genres.value = previous;
    }

    function populateFeatured(featuredId) {
      const featured = guides.find(guide => guide.id === featuredId && guide.availability === 'showcase') || guides.find(guide => guide.availability === 'showcase');
      if (!featured) return;
      const imageURL = assetURL(featured.hero || featured.cover);
      if (imageURL) $('#featured-image').src = imageURL;
      $('#featured-platform').textContent = shortPlatform(featured.platform);
      $('#featured-kicker').textContent = featured.subtitle || featured.edition || 'THE INTERACTIVE COMPANION';
      $('#featured-title').textContent = featured.title;
      const updated = guideUpdateDate(featured);
      const updatedRow = $('#featured-updated');
      updatedRow.hidden = !updated;
      if (updated) {
        const date = $('time', updatedRow);
        date.dateTime = updated.value;
        date.textContent = updated.label;
      }
      const link = $('#featured-link');
      link.textContent = 'Step inside the companion';
      link.href = playerURL(featured.id);
      link.addEventListener('click', () => recordOpened(featured.id));
      const lastValue = readStorage(LAST_GUIDE_KEY, null);
      const lastId = typeof lastValue === 'string' ? lastValue : lastValue?.id;
      const last = guides.find(guide => guide.id === lastId);
      if (last && last.availability === 'showcase') {
        const resume = $('#continue-link');
        resume.hidden = false;
        resume.textContent = `Return to ${last.title}`;
        resume.href = playerURL(last.id);
      }
    }

    async function load() {
      if (loading) return;
      loading = true;
      $('#catalogue-error').hidden = true;
      $('#empty-state').hidden = true;
      $('#results-count').textContent = 'Opening the library…';
      $('#guide-grid').setAttribute('aria-busy', 'true');
      try {
        const response = await fetch('./data/guides.json', { cache: 'no-cache' });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const data = await response.json();
        const items = Array.isArray(data) ? data : data.guides;
        if (!Array.isArray(items)) throw new Error('Invalid catalogue');
        guides = items.filter(guide => guide && typeof guide.id === 'string' && typeof guide.title === 'string');
        showcaseIds = Array.isArray(data.onlineGuideIds) ? data.onlineGuideIds : [];
        $('#total-count').textContent = String(guides.length);
        populateFilters();
        populateFeatured(data.featuredGuideId);
        $('#surprise-me').disabled = !guides.some(guide => guide.availability === 'showcase');
        loading = false;
        render();
        if (landingCard) {
          const card = document.getElementById(`guide-${landingCard}`);
          if (card) {
            card.focus({preventScroll: true});
            card.scrollIntoView({block: 'start'});
          }
          landingCard = null;
        }
        void loadDownloadCounts();
      } catch (_) {
        loading = false;
        $('#catalogue-error').hidden = false;
        $('#guide-grid').setAttribute('aria-busy', 'false');
        $('#results-count').textContent = 'The catalogue is temporarily unavailable.';
      }
    }

    $('#guide-search').addEventListener('input', render);
    $('#genre-filter').addEventListener('change', render);
    $('#sort-order').addEventListener('change', render);
    $('#saved-filter').addEventListener('click', event => {
      savedOnly = !savedOnly;
      event.currentTarget.setAttribute('aria-pressed', String(savedOnly));
      render();
    });
    $('#reset-filters').addEventListener('click', () => {
      $('#guide-search').value = '';
      $('#genre-filter').value = 'all';
      $('#sort-order').value = 'featured';
      platform = 'all'; savedOnly = false;
      $('#saved-filter').setAttribute('aria-pressed', 'false');
      populateFilters(); render();
    });
    $('#retry-catalogue').addEventListener('click', load);
    $('#surprise-me').addEventListener('click', () => {
      const playable = guides.filter(guide => guide.availability === 'showcase');
      if (!playable.length) return;
      const guide = playable[Math.floor(Math.random() * playable.length)];
      recordOpened(guide.id);
      location.href = playerURL(guide.id);
    });
    document.addEventListener('keydown', event => {
      if (event.key === '/' && !event.ctrlKey && !event.metaKey && !event.altKey && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName) && !document.activeElement.isContentEditable) {
        event.preventDefault(); $('#guide-search').focus();
      }
    });
    window.addEventListener('storage', event => {
      if (event.key !== STORAGE_KEY) return;
      const current = readStorage(STORAGE_KEY, []);
      saved = new Set(Array.isArray(current) ? current.filter(value => typeof value === 'string') : []);
      updateSavedCount(); render();
    });
    updateSavedCount();
    load();
  }

  function setupSubmission() {
    const form = $('#submission-form');
    const fileInput = $('#guide-file');
    const fileStatus = $('#file-status');
    const releaseInput = $('#release-url');
    let fileValid = true, fileCheckPending = false, validationId = 0;
    const maxFileSize = 250_000_000;
    const attachmentLimit = 25_000_000;

    function validateReleaseLink() {
      const value = releaseInput.value.trim();
      releaseInput.setCustomValidity(value && !releaseZIPURL(value)
        ? 'Use a direct, version-specific GitHub Release ZIP link, such as https://github.com/your-name/game-guide/releases/download/v1.0/guide.zip. Use simple names without spaces, encoded characters or a latest tag.'
        : '');
    }
    releaseInput.addEventListener('input', validateReleaseLink);
    fileInput.addEventListener('change', async () => {
      const checkId = ++validationId;
      const file = fileInput.files?.[0];
      fileValid = !file; fileCheckPending = !!file;
      releaseInput.required = !!file && file.size > attachmentLimit;
      $('#release-link-requirement').textContent = releaseInput.required ? 'Required for this ZIP' : 'For the large-guide route';
      if (!file) {
        fileStatus.textContent = 'This checks the file on your device. Upload it on GitHub using the route below.';
        fileStatus.style.color = '';
        return;
      }
      fileStatus.textContent = 'Checking the ZIP header and size…';
      let problem = '';
      if (!/\.zip$/i.test(file.name)) problem = 'Please choose a ZIP archive.';
      else if (file.size > maxFileSize) problem = 'This ZIP is over 250 MB. Discuss packaging with the curator before submitting it.';
      else if (!file.size) problem = 'This file is empty. Choose a complete ZIP archive.';
      else {
        try {
          const signature = new Uint8Array(await file.slice(0, 4).arrayBuffer());
          if (signature[0] !== 0x50 || signature[1] !== 0x4b || ![3, 5, 7].includes(signature[2])) problem = 'This file does not look like a ZIP archive. Please check the file.';
        } catch (_) { problem = 'This file could not be read. Please select it again.'; }
      }
      if (checkId !== validationId) return;
      fileCheckPending = false; fileValid = !problem;
      const route = file.size > attachmentLimit
        ? 'Use a public GitHub Release and paste its ZIP link below. No file has been uploaded.'
        : 'Ready to attach to the GitHub issue. You can also use a Release link. No file has been uploaded.';
      fileStatus.textContent = problem || `${file.name} · ${formatSize(file.size)} · ${route}`;
      fileStatus.style.color = problem ? 'var(--danger)' : 'var(--mint)';
      if (!problem && file.size > attachmentLimit) $('#large-guide-help').open = true;
    });

    form.addEventListener('submit', event => {
      event.preventDefault();
      const error = $('#submit-error');
      error.hidden = true;
      if (fileCheckPending || !fileValid) {
        error.textContent = fileCheckPending ? 'Please wait for the local ZIP check to finish.' : 'Please fix the ZIP file issue above, or clear the optional file selection before continuing.';
        error.hidden = false;
        fileInput.focus();
        return;
      }
      validateReleaseLink();
      if (!form.reportValidity()) return;
      if (!$('#game-title').value.trim() || !$('#author').value.trim() || $('#description').value.trim().length < 20) {
        error.textContent = 'Please add a game title, your display name and a description with at least 20 characters of useful detail.';
        error.hidden = false;
        error.scrollIntoView({ block: 'center', behavior: 'smooth' });
        return;
      }
      const url = new URL(`${REPO_URL}/issues/new`);
      url.searchParams.set('template', 'submit-guide.yml');
      url.searchParams.set('title', `[Guide] ${$('#game-title').value.trim()}`);
      for (const id of ['game-title', 'platform', 'author', 'description', 'genre', 'edition', 'release-url']) {
        const value = $(`#${id}`).value.trim();
        if (value) url.searchParams.set(id, value);
      }
      // Only metadata and a public download link travel to the issue form.
      // Contributors attach small ZIPs or supply a published Release ZIP link.
      location.assign(url.href);
    });
  }

  function setupQueue() {
    let submissions = [];
    let filter = 'all';
    let loading = false;
    const empty = $('#queue-empty');
    const list = $('#submission-list');

    function status(issue) {
      const labels = (issue.labels || []).map(label => typeof label === 'string' ? label.toLowerCase() : String(label.name || '').toLowerCase());
      if (labels.some(label => ['approved', 'published', 'guide-approved'].includes(label))) return 'approved';
      if (labels.some(label => ['rejected', 'declined', 'guide-rejected'].includes(label))) return 'rejected';
      if (labels.some(label => ['changes-requested', 'needs-changes', 'changes requested'].includes(label))) return 'changes';
      if (issue.state === 'closed') return 'rejected';
      return 'pending';
    }

    function description(body) {
      if (typeof body !== 'string') return '';
      const match = body.match(/### (?:What will players find\?|Description|Guide description|Short description|About your guide)[^\n]*\n+([\s\S]*?)(?=\n### |$)/i);
      if (!match) return 'Open the submission to read the guide details and review discussion.';
      const plain = match[1].replace(/!\[[^\]]*\]\([^)]*\)/g, '').replace(/\[([^\]]+)\]\([^)]*\)/g, '$1').replace(/[`*_>#]/g, '').replace(/\s+/g, ' ').trim();
      return plain.length > 220 ? `${plain.slice(0, 217)}…` : plain;
    }

    function issueURL(issue) {
      return `${REPO_URL}/issues/${Number(issue.number)}`;
    }

    function row(issue) {
      const state = status(issue);
      const labels = { pending: 'Awaiting review', approved: 'Approved', rejected: 'Declined', changes: 'Changes requested' };
      const article = element('article', 'submission-row');
      const info = element('div', 'submission-info');
      const meta = element('div', 'submission-meta');
      const stamp = Date.parse(issue.created_at);
      const date = Number.isFinite(stamp) ? new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }).format(stamp) : '';
      meta.append(element('span', `status-badge ${state}`, labels[state]), element('span', '', `#${issue.number} · ${issue.user?.login || 'Contributor'}${date ? ` · ${date}` : ''}`));
      const heading = element('h3');
      const link = element('a', '', String(issue.title || 'Guide submission').replace(/^\[Guide\]\s*/i, ''));
      link.href = issueURL(issue);
      link.target = '_blank'; link.rel = 'noopener noreferrer';
      heading.append(link);
      info.append(meta, heading, element('p', 'submission-description', description(issue.body)));
      const review = element('a', 'button button-outline', 'Open review');
      review.href = issueURL(issue);
      review.target = '_blank'; review.rel = 'noopener noreferrer';
      article.append(info, review);
      return article;
    }

    function render() {
      const matches = submissions.filter(issue => filter === 'all' || status(issue) === filter);
      list.replaceChildren(...matches.map(row));
      list.setAttribute('aria-busy', 'false');
      empty.hidden = !!matches.length;
      $('#queue-empty-title').textContent = filter === 'all' ? 'The next adventure could be yours.' : 'Nothing in this part of the queue.';
      $('#queue-empty-description').textContent = filter === 'all' ? 'There are no submissions to show yet. Have a guide to share?' : 'Choose another filter to see the rest of the submissions.';
      $('a', empty).hidden = filter !== 'all';
      $('#queue-status').textContent = `${matches.length} ${matches.length === 1 ? 'submission' : 'submissions'}${filter !== 'all' ? ' in this view' : ' · updated from GitHub'}`;
    }

    async function load() {
      if (loading) return;
      loading = true;
      $('#refresh-queue').disabled = true;
      $('#queue-error').hidden = true;
      empty.hidden = true;
      list.setAttribute('aria-busy', 'true');
      $('#queue-status').textContent = 'Checking the submission queue…';
      try {
        const url = `https://api.github.com/repos/${REPOSITORY}/issues?labels=guide-submission&state=all&sort=created&direction=desc&per_page=100`;
        const response = await fetch(url, { headers: { Accept: 'application/vnd.github+json' } });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const data = await response.json();
        if (!Array.isArray(data)) throw new Error('Invalid queue');
        submissions = data.filter(issue => issue && !issue.pull_request && Number.isInteger(issue.number));
        render();
      } catch (_) {
        $('#queue-error').hidden = false;
        list.setAttribute('aria-busy', 'false');
        $('#queue-status').textContent = 'Unable to retrieve the live queue. Open GitHub to see the latest submissions.';
      } finally {
        loading = false;
        $('#refresh-queue').disabled = false;
      }
    }

    $$('[data-queue]').forEach(button => button.addEventListener('click', () => {
      filter = button.dataset.queue;
      $$('[data-queue]').forEach(chip => {
        const active = chip.dataset.queue === filter;
        chip.classList.toggle('active', active);
        chip.setAttribute('aria-pressed', String(active));
      });
      if (!$('#queue-error').hidden) return;
      render();
    }));
    $('#refresh-queue').addEventListener('click', load);
    load();
  }

  if (page === 'library') setupLibrary();
  if (page === 'submit') setupSubmission();
  if (page === 'review') setupQueue();
})();
