// Runs from a disposable graph/tests folder under Firefox with WebGL enabled.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {workspaceServer} from '../serve.mjs';

const {firefox} = createRequire(import.meta.url)('playwright');
const server = await workspaceServer();
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
let browser;
try {
    browser = await firefox.launch({headless: false, firefoxUserPrefs: {'webgl.force-enabled': true}});
    const page = await browser.newPage({viewport: {width: 1440, height: 900}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.setDefaultTimeout(12000);
    await page.goto(`http://127.0.0.1:${server.address().port}`);
    await page.getByText('Example · Observatory', {exact: true}).waitFor();
    await page.selectOption('#layout', 'spatial');
    await page.check('#gpuEnabled');
    assert.equal(await page.textContent('#renderer'), 'WebGL2 graph');
    await page.locator('#records button').first().click();
    await page.fill('#landmarkName', 'First');
    await page.click('#pin');
    await page.locator('#landmarks button').first().click();
    await page.check('#dragPin');
    const canvas = page.locator('#canvas');
    const coords = () => page.locator('#anchorX,#anchorY,#anchorZ').evaluateAll(xs => xs.map(x => x.value));
    const initial = await coords();
    assert.equal(initial.length, 3);
    async function preview() {
        await canvas.scrollIntoViewIfNeeded();
        const box = await canvas.boundingBox();
        const x = box.x + box.width / 2, y = box.y + box.height / 2;
        await page.mouse.move(x, y);
        await page.mouse.down();
        await page.mouse.move(x + 10, y + 8);
        const first = await coords();
        await page.mouse.move(x + 19, y + 18);
        const second = await coords();
        assert.notEqual(first[1], initial[1]);
        assert.notEqual(second[1], first[1]);
        return {x, y};
    }
    await preview();
    await page.locator('#anchorX').evaluate(input => {
        input.value = '0.625';
        input.dispatchEvent(new Event('input', {bubbles: true}));
    });
    await canvas.dispatchEvent('pointercancel');
    await page.mouse.up();
    const result = await coords();
    const edited = result[0] === '0.625';
    const restored = result.slice(1).every((value, index) => value === initial[index + 1]);

    // Repeat with a replacement that has the same node ID but a new identity.
    for (const [index, axis] of ['X', 'Y', 'Z'].entries()) await page.fill('#anchor' + axis, initial[index]);
    const {x, y} = await preview();
    await page.fill('#landmarkName', 'Replacement');
    await page.locator('#pin').press('Enter');
    await page.getByRole('button', {name: 'Remove Replacement', exact: true}).waitFor();
    const replacement = await coords();
    await page.mouse.move(x + 39, y + 14);
    await page.mouse.up();
    const detached = (await coords()).every((value, index) => value === replacement[index])
        && /Landmark pinned/.test(await page.textContent('#status'));
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({edited, restored, detached}));
} finally {
    if (browser) await browser.close();
    server.close();
}
