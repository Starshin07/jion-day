// 대본대로 프로그램을 눌러 가며 화면을 찍는다.  사용법: node record.cjs 작업폴더
const { chromium } = require('playwright'), fs = require('fs'), path = require('path');
const OUT = path.resolve(process.argv[2] || 'work'), APP = 'file://' + encodeURI(path.join(__dirname, '..', '병원물품관리.html')), script = require('./script.cjs');
const VW = 1366, VH = 650;
(async () => {
  fs.rmSync(OUT + '/shots', { recursive: true, force: true }); fs.mkdirSync(OUT + '/shots', { recursive: true });
  const b = await chromium.launch({ args: ['--lang=ko-KR'], env: Object.assign({}, process.env, { LC_ALL: 'C.UTF-8', LANGUAGE: 'ko' }) });
  const c = await b.newContext({ viewport: { width: VW, height: VH }, deviceScaleFactor: 2, offline: true, timezoneId: 'Asia/Seoul', locale: 'ko-KR', acceptDownloads: true });
  const p = await c.newPage(); p.setDefaultTimeout(5000); p.on('pageerror', e => { throw e; });
  await p.clock.setFixedTime(new Date('2027-01-04T10:00:00+09:00')); await p.goto(APP); await p.evaluate(() => document.fonts.ready);
  let n = 0, last = null, ev;
  const add = (k, at, o) => ev.push(Object.assign({ k: k, at: at, off: 0 }, o));
  const shot = async () => { await p.waitForTimeout(120); const buf = await p.screenshot({ animations: 'disabled', caret: 'hide' }); const key = buf.toString('base64'); if (last && last.key === key) return last.src; const src = 'shots/' + String(++n).padStart(3, '0') + '.png'; fs.writeFileSync(OUT + '/' + src, buf); last = { key: key, src: src }; return src; };
  const union = l => { const x = Math.min(...l.map(r => r[0])), y = Math.min(...l.map(r => r[1])); return [x, y, Math.max(...l.map(r => r[0] + r[2])) - x, Math.max(...l.map(r => r[1] + r[3])) - y]; };
  const rects = async sel => { const all = []; for (const s of [].concat(sel)) { const l = await p.locator(s).all(); const got = []; for (const e of l) { const r = await e.boundingBox(); if (r && r.width) got.push([r.x, r.y, r.width, r.height]); } if (!got.length) throw new Error('못 찾음 ' + s); all.push(union(got)); } return all; };
  const clip = r => { const x = Math.max(0, r[0]), y = Math.max(0, r[1]); return [x, y, Math.min(VW, r[0] + r[2]) - x, Math.min(VH, r[1] + r[3]) - y]; };
  const mid = async sel => { const r = (await rects(sel + ' >> nth=0'))[0]; return [r[0] + r[2] / 2, r[1] + r[3] / 2]; };
  const r = {
    cam: async (at, sel, z, side, off) => add('cam', at, { off: off || 0, rect: sel ? clip(union(await rects(sel))) : null, z: z || 1, side: side || '' }),
    mark: async (at, sel, one) => { const l = sel ? (await rects(sel)).map(clip) : []; if (l.some(x => x[3] < 8)) throw new Error('화면 밖 ' + sel); add('mark', at, { rects: one ? [union(l)] : l }); },
    click: async (at, sel) => { if (!/toasts/.test(sel)) await p.evaluate(() => { document.getElementById('toasts').textContent = ''; }); if (await p.evaluate(s => { const e = document.querySelector(s.split(':has-text')[0]), y = scrollY; if (y && e && e.closest('header')) scrollTo(0, 0); return y !== scrollY; }, sel)) add('img', at, { off: -1.3, up: 1, src: await shot() }); const [x, y] = await mid(sel); if (y < 0) throw new Error('화면 밖을 누름 ' + sel); add('cur', at, { x: x, y: y, click: 1 }); await p.locator(sel).first().click(); const src = await shot(); add('mark', at, { off: .1, rects: [] }); add('img', at, { off: .1, src: src }); },
    type: async (at, sel, text, over) => { const el = p.locator(sel).first(); if (over) await el.fill(''); let i = 0; for (const ch of text) { await el.pressSequentially(ch); add('img', at, { off: .16 * i++, src: await shot(), cut: 1 }); } },
    wipe: async (at, sel) => { await p.locator(sel).first().fill(''); add('mark', at, { rects: [] }); add('img', at, { src: await shot() }); },
    date: async (at, sel, v) => { const [x, y] = await mid(sel); add('cur', at, { x: x - 40, y: y, click: 1 }); await p.locator(sel).first().fill(v); add('img', at, { off: .35, src: await shot() }); },
    pick: async (at, sel, label) => { const [x, y] = await mid(sel); add('cur', at, { x: x, y: y, click: 1 }); await p.locator(sel).selectOption({ label: label }); add('img', at, { off: .25, src: await shot() }); },
    scroll: async (at, sel) => { await p.locator(sel).first().evaluate(e => e.scrollIntoView({ block: 'center' })); add('mark', at, { rects: [] }); add('img', at, { src: await shot() }); }
  };
  const first = await shot(), out = [];
  for (const s of script) {
    const sc = { name: s.name || '', card: s.card || '', lines: [] };
    for (const l of s.lines) { ev = []; if (l.run) { try { if (!l.keep && await p.evaluate(() => { const t = document.getElementById('toasts'), had = !!t.textContent; t.textContent = ''; return had; })) add('img', 0, { src: await shot() }); await l.run(r); } catch (e) { console.log('✗', l.cap, '\n  ', e.message.split('\n')[0]); process.exitCode = 1; } } sc.lines.push({ cap: l.cap, say: l.say || l.cap, card: l.card || '', ev: ev }); }
    out.push(sc);
  }
  fs.writeFileSync(OUT + '/scenes.json', JSON.stringify({ vw: VW, vh: VH, first: first, scenes: out })); await b.close(); console.log('화면 ' + n + '장, 문장 ' + out.reduce((a, s) => a + s.lines.length, 0) + '개');
})();
