(() => {
  'use strict';
  const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
  const target = () => document.querySelector('#main, #app');
  function fail(message = '页面资料暂时无法载入。请重试，或返回课程首页。') {
    const el = target();
    if (el) el.innerHTML = `<section class="content-panel load-error" role="alert"><h1>暂时无法打开内容</h1><p>${escape(message)}</p><button type="button" class="button" data-reload-page>重试</button> <a class="button" href="#home">返回首页</a></section>`;
  }
  function params(raw) {
    const result = new URLSearchParams(raw);
    for (const key of ['page', 'image', 'paragraph']) {
      if (result.has(key) && !/^[1-9]\d{0,6}$/.test(result.get(key))) result.delete(key);
    }
    return result;
  }
  function page(value, first, last) {
    const n = Number(value);
    return Math.min(last, Math.max(first, Number.isSafeInteger(n) ? n : first));
  }
  // Availability remains explicit when the optional provenance UI fails to load.
  window.SourceYears ||= {source:()=>'',question:()=>'',citation:()=>'',label:()=> '年份信息暂不可用'};
  function parseRoute(hash, defaultPage='home') {
    const raw=String(hash||'').replace(/^#/,'')||defaultPage, parts=raw.split('?');let tokens;
    try { tokens=parts[0].split('/').map(decodeURIComponent); } catch { tokens=['missing']; }
    if(raw.length>8192)tokens=['missing'];
    return {name:tokens[0]||defaultPage,id:tokens[1]||'',path:tokens.join('/')||defaultPage,params:params(parts.slice(1).join('?'))};
  }
  window.StudyRuntime = {fail, params, page, escape, parseRoute};
  document.addEventListener('DOMContentLoaded',()=>{if(!window.StudyBooted)fail('必要脚本未载入，请重试。');});
  const base = new URL('./', location.href);
  function variant(original, size = 'preview') {
    try {
      const url = new URL(original, location.href);
      if (url.origin !== base.origin || !url.pathname.startsWith(base.pathname)) return original;
      const path = decodeURIComponent(url.pathname.slice(base.pathname.length));
      if (!/^(?:images|netter|study-images|assets)\/.+\.(?:jpe?g|png)$/i.test(path)) return original;
      return new URL('optimized/' + path + (size === 'thumb' ? '.thumb.webp' : '.preview.webp'), base).href + '?v=20261201-p2';
    } catch { return original; }
  }
  function image(original, options = {}) {
    const src = variant(original, options.size);
    const dimensions = options.width && options.height ? ` width="${Number(options.width)}" height="${Number(options.height)}"` : '';
    return `<img src="${escape(src)}" data-medical-image data-original="${escape(original)}" data-preview="${escape(src)}" data-loading="true" alt="${escape(options.alt || '医学图片')}"${dimensions} loading="${options.eager ? 'eager' : 'lazy'}" decoding="async"${options.className ? ` class="${escape(options.className)}"` : ''}>`;
  }
  window.StudyMedia = {variant, image};
  document.addEventListener('load', event => {
    const img = event.target;
    if (!(img instanceof HTMLImageElement)) return;
    img.removeAttribute('data-loading');
    if (img._mediaStatus) { img._mediaStatus.remove(); img._mediaStatus = null; }
  }, true);
  document.addEventListener('error', event => {
    const img = event.target;
    if (!(img instanceof HTMLImageElement) || !img.matches('[data-medical-image]') || img._mediaStatus) return;
    img.hidden = true;
    const status = document.createElement('span');
    status.className = 'media-error'; status.setAttribute('role', 'status');
    status.append(document.createTextNode('图片暂时无法加载。 '));
    const retry = document.createElement('button'); retry.type = 'button'; retry.className = 'button'; retry.textContent = '重试图片';
    retry.addEventListener('click', () => {
      status.remove(); img._mediaStatus = null; img.hidden = false;
      const url = new URL(img.dataset.preview || img.dataset.original, location.href); url.searchParams.set('retry', Date.now()); img.src = url.href;
    });
    status.append(retry);
    const original = document.createElement('a'); original.href = img.dataset.original; original.target = '_blank'; original.rel = 'noopener noreferrer'; original.textContent = ' 查看高清原图'; status.append(original);
    (img.closest('button, a') || img).insertAdjacentElement('afterend', status); img._mediaStatus = status;
  }, true);
  document.addEventListener('click', event => {
    if (event.target.closest('[data-reload-page]')) location.reload();
    const button = event.target.closest('[data-load-original]');
    if (!button) return;
    const img = document.querySelector('#info-dialog img[data-medical-image]');
    if (img) { img.hidden = false; img.src = img.dataset.original; button.disabled = true; button.textContent = '已载入高清原图'; }
  });
})();
