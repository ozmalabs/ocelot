// Additional checks for a user changing fields while another pointer is active.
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
    await page.fill('#landmarkName', 'Milestone');
    await page.click('#pin');
    await page.locator('#landmarks button').first().click();
    await page.check('#dragPin');
    const canvas = page.locator('#canvas');
    const coordinates = () => page.locator('#anchorX,#anchorY,#anchorZ').evaluateAll(xs => xs.map(x => x.value));
    await canvas.evaluate(surface => {
        surface.addEventListener('pointerdown', event => {
            if (event.isTrusted) surface.dataset.owner = event.pointerId;
        });
    });
    await canvas.scrollIntoViewIfNeeded();
    const box = await canvas.boundingBox();
    const x = box.x + box.width / 2, y = box.y + box.height / 2;
    const original = await coordinates();
    async function start() {
        await page.mouse.move(x, y);
        await page.mouse.down();
        await page.mouse.move(x + 12, y + 10);
        assert.notDeepEqual(await coordinates(), original);
        const owner = await canvas.getAttribute('data-owner');
        assert.ok(owner);
        return Number(owner);
    }

    const first = await start();
    const preview = await coordinates();
    for (const type of ['pointerdown', 'pointermove', 'pointercancel', 'pointerup', 'lostpointercapture']) {
        await canvas.dispatchEvent(type, {pointerId: first + 37, clientX: x + 41, clientY: y + 39});
    }
    const unchanged = sameValues(await coordinates(), preview);
    await page.mouse.move(x + 21, y + 19);
    const continued = !sameValues(await coordinates(), preview);
    // Simulate manual input without focus transitions or releasing the mouse.
    await page.locator('#anchorX').evaluate(control => {
        control.value = '0.625';
        control.dispatchEvent(new Event('input', {bubbles: true}));
    });
    await canvas.evaluate((surface, id) => surface.releasePointerCapture(id), first);
    await page.mouse.move(x + 33, y + 32);
    await page.mouse.up();
    const cancelled = await coordinates();
    const edited = cancelled[0] === '0.625';
    const restored = sameValues(cancelled.slice(1), original.slice(1));

    for (const [index, axis] of ['X', 'Y', 'Z'].entries()) await page.fill('#anchor' + axis, original[index]);
    const second = await start();
    const final = await coordinates();
    await page.mouse.up();
    await canvas.dispatchEvent('lostpointercapture', {pointerId: second});
    const committed = sameValues(await coordinates(), final)
        && /Landmark moved/.test(await page.textContent('#status'));
    console.log(JSON.stringify({unchanged, continued, edited, restored, committed, noErrors: !errors.length}));
} finally {
    if (browser) await browser.close();
    server.close();
}

function sameValues(actual, expected) {
    return actual.length === expected.length && actual.every((value, index) => value === expected[index]);
}
