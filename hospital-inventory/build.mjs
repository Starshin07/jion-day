// src 폴더의 조각들을 합쳐 '병원물품관리.html' 한 파일로 만든다.  사용법: node build.mjs
import { readFileSync, writeFileSync } from 'node:fs';
const at = p => new URL(p, import.meta.url);
const text = p => readFileSync(at('src/' + p), 'utf8');
const font = (file, weight) => `@font-face{font-family:'Plex KR';font-weight:${weight};font-display:block;src:url(data:font/woff2;base64,${readFileSync(at('src/fonts/' + file)).toString('base64')}) format('woff2')}`;
const css = [font('plex-Regular.woff2', 400), font('plex-SemiBold.woff2', 600), text('style.css')].join('\n');
const js = ['vendor/fflate.js', 'core.js', 'xlsx.js', 'store.js', 'admin.js', 'io.js', 'admin-ui.js', 'app.js'].map(text);
for (const s of js) if (/<\/script/i.test(s)) throw new Error('스크립트 안에 </script가 있습니다');
const html = text('index.html')
  .replace('<!--STYLE-->', () => `<style>\n${css}</style>`)
  .replace('<!--SCRIPT-->', () => js.map(s => `<script>\n${s}\n</script>`).join('\n'));
writeFileSync(at('병원물품관리.html'), html);
console.log('병원물품관리.html', Math.round(html.length / 1024) + 'KB');
