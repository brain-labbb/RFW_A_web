import { chromium } from 'playwright';
import assert from 'node:assert/strict';
import { mkdir } from 'node:fs/promises';

const out = '/tmp/rfw-editing';
await mkdir(out, { recursive: true });
const browser = await chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
const page = await browser.newPage({ viewport: { width: 1440, height: 1050 } });
const report = { checks: [], errors: [] };
const check = (name, cond) => { assert.ok(cond, name); report.checks.push(name); console.log('PASS', name); };
page.on('pageerror', (e) => report.errors.push(e.message));
page.on('response', (r) => { if (r.status() >= 400) report.errors.push(`${r.status()} ${r.url()}`); });

await page.goto(process.env.TEST_URL || 'http://127.0.0.1:4173/', { waitUntil: 'networkidle' });
await page.locator('#editing').scrollIntoViewIfNeeded();
await page.waitForFunction(() => window.__editingReady, null, { timeout: 90000 });
await page.waitForFunction(() => window.rfwEditing?.newView?.model, null, { timeout: 90000 });
await page.waitForTimeout(1500);
await page.locator('#editing').screenshot({ path: `${out}/01-cabinet-default.png` });
check('Single viewer only (no BEFORE panel)', await page.locator('#editing .edit3d-view').count() === 1);

// component axis
const compRow = '#edit3d-controls .edit3d-row[data-kind="component"]';
await page.locator(`${compRow} button`).last().click();
await page.waitForTimeout(1600);
check('Component row is the active code axis', await page.locator(`${compRow}.on`).count() === 1);
check('Changed lines are highlighted in red', await page.locator('#edit3d-codebody .cl.hl').count() > 0);
check('Code panel shows the real generator file', (await page.locator('#edit3d-codefile').textContent()).includes('cabinet_doors.py'));
check('Code link points at the pinned commit', /RoboFlywheel-Articulation\/blob\/[0-9a-f]{40}\//.test(await page.locator('#edit3d-codelink').getAttribute('href')));
await page.locator('#editing').screenshot({ path: `${out}/02-cabinet-component.png` });

// count axis
const countRow = '#edit3d-controls .edit3d-row[data-kind="count"]';
await page.locator(`${countRow} button`).last().click();
await page.waitForTimeout(1600);
check('Count knob reflects the level', (await page.locator(`${countRow} button[aria-pressed="true"]`).textContent()).trim() === '4');
await page.locator('#editing').screenshot({ path: `${out}/03-cabinet-count4.png` });

// size axis: camera frame must not move (shared per component+count)
const camBefore = await page.evaluate(() => window.rfwEditing.newView.camera.position.toArray());
const sizeRow = '#edit3d-controls .edit3d-row[data-kind="size"]';
await page.locator(`${sizeRow} button`).last().click();
await page.waitForTimeout(1600);
const camAfter = await page.evaluate(() => window.rfwEditing.newView.camera.position.toArray());
check('Size change keeps the shared camera frame', camBefore.every((v, i) => Math.abs(v - camAfter[i]) < 1e-6));
await page.locator('#editing').screenshot({ path: `${out}/04-cabinet-size.png` });

// material: runtime swap, no geometry request
let geoRequests = 0;
const onReq = (r) => { if (r.url().includes('/models/editing-grid/')) geoRequests += 1; };
page.on('request', onReq);
const geoBefore = await page.evaluate(() => window.rfwEditing.newView.model.uuid);
const matBtn = '#edit3d-controls .edit3d-row.edit3d-matrow button';
await page.locator(matBtn).nth(1).click();
await page.waitForTimeout(900);
page.off('request', onReq);
check('Finish swap does not reload geometry', geoRequests === 0);
check('Finish swap keeps the same scene graph', await page.evaluate(() => window.rfwEditing.newView.model.uuid) === geoBefore);
check('Finish code panel is the runtime snippet', (await page.locator('#edit3d-codefile').textContent()).includes('runtime material swap'));
await page.locator('#editing').screenshot({ path: `${out}/05-cabinet-material.png` });

// fence: 10 panels
await page.locator('#edit3d-objects button').nth(1).click();
await page.waitForFunction(() => window.rfwEditing?.objectIndex === 1 && window.rfwEditing?.newView?.model, null, { timeout: 90000 });
await page.waitForTimeout(1200);
await page.locator(`${countRow} button`).last().click();
await page.waitForTimeout(2000);
check('Fence count level reaches 10 panels', (await page.locator(`${countRow} button[aria-pressed="true"]`).textContent()).trim() === '10');
await page.locator('#editing').screenshot({ path: `${out}/06-fence-count10.png` });

// ferris
await page.locator('#edit3d-objects button').nth(2).click();
await page.waitForFunction(() => window.rfwEditing?.objectIndex === 2 && window.rfwEditing?.newView?.model, null, { timeout: 90000 });
await page.waitForTimeout(1600);
await page.locator('#editing').screenshot({ path: `${out}/07-ferris.png` });

// carousel + football
for (const [i, name] of [[3, 'carousel'], [4, 'football']]) {
  await page.locator('#edit3d-objects button').nth(i).click();
  await page.waitForFunction((idx) => window.rfwEditing?.objectIndex === idx && window.rfwEditing?.newView?.model, i, { timeout: 90000 });
  await page.waitForTimeout(1600);
  await page.locator('#editing').screenshot({ path: `${out}/08-${name}.png` });
}

// rapid clicks: last click must win
for (let i = 0; i < 6; i += 1) await page.locator(`${compRow} button`).nth(i % 4).click();
await page.waitForTimeout(2500);
const pressed = await page.locator(`${compRow} button[aria-pressed="true"]`).getAttribute('data-level');
check('Rapid clicks resolve to the last selection', pressed === '1');

console.log('errors:', report.errors.length ? report.errors : 'none');
check('No failed requests or page errors', report.errors.length === 0);
await browser.close();
console.log('shots: /tmp/rfw-editing/*.png');
