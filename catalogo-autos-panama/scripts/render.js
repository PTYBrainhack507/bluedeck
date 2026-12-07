// node render.js <catdir> <out.pdf>
const { chromium } = require('playwright');
const path = require('path');
(async () => {
  const cat = process.argv[2], out = process.argv[3];
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1123, height: 794 } });
  await p.goto('file://' + path.join(cat, 'catalogo.html'), { waitUntil: 'load', timeout: 300000 });
  await p.evaluate(() => document.fonts.ready);
  // check images & overflow
  const report = await p.evaluate(async () => {
    const urls = new Set();
    document.querySelectorAll('[style*="background-image"]').forEach(el => {
      const m = el.style.backgroundImage.match(/url\(["']?(file:[^"')]+)/g) || [];
      m.forEach(x => urls.add(x.replace(/^url\(["']?/, '')));
    });
    const bad = [];
    await Promise.all([...urls].map(u => new Promise(r => { const i = new Image(); i.onload = () => { if (i.naturalWidth < 50) bad.push(u); r(); }; i.onerror = () => { bad.push(u); r(); }; i.src = u; })));
    const over = [];
    document.querySelectorAll('.page').forEach((pg, idx) => {
      const pr = pg.getBoundingClientRect();
      pg.querySelectorAll('.spec, .st, .lists, .vfoot, table, .mtext, .rblock, .model, .ver, td, th').forEach(el => {
        const r = el.getBoundingClientRect();
        if (r.bottom > pr.bottom + 0.5 || r.right > pr.right + 0.5) over.push({ page: idx + 1, cls: el.className || el.tagName, txt: (el.innerText || '').slice(0, 60) });
      });
      const sp = pg.querySelector('.spec');
      if (sp) { const f = pg.querySelector('.vfoot').getBoundingClientRect(); const s = sp.getBoundingClientRect();
        const last = sp.lastElementChild.getBoundingClientRect(); if (last.bottom > f.top) over.push({ page: idx + 1, cls: 'spec-into-footer', txt: pg.querySelector('.model').innerText }); }
      if (pg.scrollHeight > pg.clientHeight + 1) over.push({ page: idx + 1, cls: 'page-scroll', txt: '' });
    });
    const pnErr = [];
    document.querySelectorAll('.page').forEach((pg, idx) => {
      const el = pg.querySelector('.pn') || pg.querySelector('.ptop span');
      if (!el) return; const m = el.innerText.match(/(\d+)/); if (m && +m[1] !== idx + 1) pnErr.push([idx + 1, el.innerText]);
    });
    return { pnErr, images: urls.size, bad, over: over.slice(0, 200), overCount: over.length, pages: document.querySelectorAll('.page').length };
  });
  console.log(JSON.stringify(report, null, 1));
  await p.pdf({ path: out, width: '297mm', height: '210mm', printBackground: true, preferCSSPageSize: true });
  await b.close();
})();
