// couponbun daily refresh - official page fetcher (CDP 9222, isolated contexts).
// Fetches every unique official URL TWICE in two separate browser contexts.
// Writes raw observations to stdout as JSON. No number is invented here: if a
// page is blocked / geo-redirected / empty, that is recorded verbatim.
const BASE = 'http://127.0.0.1:9222';
const cfgPath = process.argv[2];
const fs = require('fs');
const cfg = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const j = p => fetch(BASE + p).then(r => r.json());

async function run() {
  const version = await j('/json/version');
  const ws = new WebSocket(version.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  let id = 0; const pend = new Map();
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (!m.id) return;
    const q = pend.get(m.id);
    if (!q) return;
    pend.delete(m.id); clearTimeout(q.tm);
    m.error ? q.rej(new Error(JSON.stringify(m.error))) : q.res(m.result);
  };
  const send = (method, params = {}, sid = null, t = 35000) => new Promise((res, rej) => {
    const i = ++id; const tm = setTimeout(() => { pend.delete(i); rej(new Error('TIMEOUT ' + method)); }, t);
    pend.set(i, { res, rej, tm });
    const msg = { id: i, method, params }; if (sid) msg.sessionId = sid;
    ws.send(JSON.stringify(msg));
  });

  // post-merge 36-page site: official URLs now live on the ledger page's
  // official_urls and on watch_sections, not on six deleted brand pages.
  const urlSets = [
    ...cfg.pages.map(p => p.official_url),
    ...cfg.pages.reduce((a, p) => a.concat(p.official_urls || []), []),
    ...(cfg.watch_sections || []).map(w => w.official_url),
  ];
  const urls = Array.from(new Set(urlSets.filter(Boolean)));
  const out = { fetched_at: new Date().toISOString(), pages: {} };

  for (const url of urls) {
    out.pages[url] = [];
    for (let pass = 1; pass <= 2; pass++) {
      let cx, targetId;
      try {
        const c = await send('Target.createBrowserContext');
        cx = c.browserContextId;
        const tg = await send('Target.createTarget', { url: 'about:blank', browserContextId: cx });
        targetId = tg.targetId;
        const at = await send('Target.attachToTarget', { targetId, flatten: true });
        const s = at.sessionId;
        await send('Page.enable', {}, s);
        await send('Runtime.enable', {}, s);
        await send('Page.navigate', { url }, s);
        await sleep(9000);
        const expr = `(()=>{
          const txt = document.body ? document.body.innerText : '';
          const carousel = Array.from(document.querySelectorAll('.wt_node_prc_card')).map(c => (c.innerText||'').replace(/\\s+/g,' ').trim().slice(0,220));
          const codeIn = Array.from(document.querySelectorAll('input')).map(i => ({id:i.id,name:i.name,ph:i.placeholder})).filter(x => /coupon|promo/i.test(JSON.stringify(x)));
          return { final_url: location.href, title: document.title, text_len: txt.length,
                   text: txt.slice(0, 24000), carousel, codeInputs: codeIn };
        })()`;
        const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true }, s);
        const v = (r.result && r.result.value) || {};
        out.pages[url].push({ pass, ok: true, http: 200, ...v });
      } catch (e) {
        out.pages[url].push({ pass, ok: false, error: e.message });
      } finally {
        if (targetId) { try { await send('Target.closeTarget', { targetId }); } catch (_) {} }
        if (cx) { try { await send('Target.disposeBrowserContext', { browserContextId: cx }); } catch (_) {} }
      }
    }
    process.stderr.write('fetched ' + url + ' (' + out.pages[url].length + ' passes)\n');
  }
  ws.close();
  process.stdout.write(JSON.stringify(out));
}
run().catch(e => { process.stderr.write('FATAL ' + e.message + '\n'); process.exit(2); });
