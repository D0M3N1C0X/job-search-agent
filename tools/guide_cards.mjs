// The picture a guide shows when its link is shared: the drawing of the country beside the title.
//
//     python3 tools/build_site.py && node tools/guide_cards.mjs
//
// It reads the pages in docs/paesi and writes docs/img/countries/<guide>.png, 1200 by 630. The cards carry no
// figures, so they only need drawing again when a drawing or a title changes. Needs Playwright. The committed files
// then went through a palette optimiser (96 colours), which makes them a third of the size.
import { readFileSync, readdirSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const { chromium } = createRequire(import.meta.url)('playwright');
const docs = join(dirname(fileURLToPath(import.meta.url)), '..', 'docs');
const file = (...path) => pathToFileURL(join(docs, ...path)).href;

const card = (slug, title) => `<!doctype html><html lang="it"><meta charset="utf-8"><style>
@font-face{font-family:Archivo;font-weight:100 900;font-stretch:62% 125%;src:url(${file('fonts', 'archivo-latin.woff2')})}
body{margin:0;width:1200px;height:630px;display:grid;grid-template-columns:640px 560px;background:#262B32;color:#F4F4F1;font-family:Archivo}
div{box-sizing:border-box;padding:56px 48px 52px 64px;display:flex;flex-direction:column}
.brand{display:flex;align-items:center;gap:16px;font-size:36px;font-weight:750;font-stretch:78%}
.brand img{width:52px;height:52px}
h1{margin:auto 0 0;font-size:88px;line-height:.94;font-weight:800;font-stretch:72%;letter-spacing:-.01em;text-wrap:balance}
p{margin:26px 0 0;font-size:27px;line-height:1.35;color:#C3C9D0}
.art{width:560px;height:630px;object-fit:cover}
</style><div><span class="brand"><img src="${file('brand', 'mark.svg')}">Abroadway</span><h1>${title}</h1>
<p>Residenza, tasse, sanità, casa e banca,<br>con la fonte ufficiale di ogni passo.</p></div>
<img class="art" src="${file('img', 'countries', `${slug}.svg`)}"></html>`;

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1200, height: 630 } });
await page.goto(file('404.html'));   // a page of the same folder, so that the drawings and the font may load
for (const name of readdirSync(join(docs, 'paesi')).filter((n) => n.endsWith('.html'))) {
  const slug = name.replace('.html', '');
  const [, title] = readFileSync(join(docs, 'paesi', name), 'utf8').match(/<h1>([^<]+)<\/h1>/);
  await page.setContent(card(slug, title), { waitUntil: 'load' });
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: join(docs, 'img', 'countries', `${slug}.png`) });
}
await browser.close();
