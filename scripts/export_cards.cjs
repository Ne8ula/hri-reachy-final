// Regenerate the printable deck and individual cards from the same HTML source.
// Run: node scripts/export_cards.cjs (requires Playwright and Chrome).
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const { execFileSync } = require('child_process');
const fs = require('fs');
const path = require('path');
const { pathToFileURL } = require('url');

(async () => {
  const root = path.resolve(__dirname, '..');
  const out = path.join(root, 'card-jpegs');
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 800, height: 800 }, deviceScaleFactor: 3 });
    await page.goto(pathToFileURL(path.join(root, 'mission-1-cards.html')).href);
    await page.evaluate(() => document.fonts.ready);
    await page.locator('.card img').evaluateAll(images => Promise.all(images.map(image => image.decode())));
    for (const [id, name] of [['a', 'A'], ['b', 'B'], ['c', 'C'], ['help', 'Hint'], ['replay', 'Listen Again']]) {
      await page.locator('#' + id).screenshot({ path: path.join(out, name + '.jpg'), type: 'jpeg', quality: 100 });
    }
    await page.pdf({ path: path.join(out, 'ASTROBOT Five Cards.pdf'), format: 'Letter', printBackground: true, tagged: true });
    await page.pdf({ path: path.join(root, 'artifacts', 'ASTROBOT QR Cards.pdf'), format: 'A4', printBackground: true, tagged: true });
    await page.locator('main').screenshot({ path: path.join(root, 'artifacts', 'qr-card-deck.png') });
    await page.setViewportSize({ width: 320, height: 800 });
    if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) {
      throw new Error('Card deck overflows a narrow viewport');
    }
    execFileSync(process.env.PYTHON || 'python3', ['-c', [
      'from pathlib import Path',
      'from zipfile import ZipFile, ZIP_DEFLATED',
      'import sys',
      'out = Path(sys.argv[1])',
      "with ZipFile(out / 'ASTROBOT Five QR Cards.zip', 'w', ZIP_DEFLATED) as archive:",
      "    for name in ['A', 'B', 'C', 'Hint', 'Listen Again']:",
      "        archive.write(out / (name + '.jpg'), name + '.jpg')",
    ].join('\n'), out]);
    console.log('Exported five JPEGs, ZIP, Letter and A4 PDFs, and deck preview.');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
