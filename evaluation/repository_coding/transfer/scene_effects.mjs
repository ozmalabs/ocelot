// Copied into a disposable Studio graph/tests directory by effects.py.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {workspaceServer} from '../serve.mjs';

const {firefox} = createRequire(import.meta.url)('playwright');
const server = await workspaceServer();
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
let browser;
try {
    browser = await firefox.launch();
    const page = await browser.newPage({viewport: {width: 1440, height: 900}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('download', () => errors.push('unexpected download'));
    page.setDefaultTimeout(12000);
    await page.goto(`http://127.0.0.1:${server.address().port}`);
    await page.getByText('Example · Observatory', {exact: true}).waitFor();
    const input = page.locator('#sceneName');
    const button = page.locator('#saveScene');
    const saved = page.locator('#scenes button');
    const message = () => page.locator('#status').textContent();
    const name = 'Lake view';
    const observed = {
        workspace: /scenes.*graph is separate/i.test(await page.textContent('#workspaceHelp')),
        caption: await page.getByRole('button', {name: 'Add scene', exact: true}).count() === 1,
        link: await button.getAttribute('aria-describedby') === 'sceneHelp',
        help: (await page.locator('#sceneHelp').allTextContents()).some(
            t => /reloading clears scenes.*export.*workspace.*world/i.test(t)),
    };
    await input.fill(name);
    // Exercise the real failure path. Restore the camera before the next paint.
    await page.evaluate(async () => {
        const {camera} = await import('/studio/studio.mjs');
        const prior = camera.zoom;
        try {
            camera.zoom = NaN;
            document.getElementById('saveScene').click();
        } finally {
            camera.zoom = prior;
        }
    });
    assert.equal(await saved.count(), 0);
    assert.equal(await input.inputValue(), name);
    observed.failure = /fit the camera before adding a scene/i.test(await message());
    await button.press('Enter');
    assert.equal(await saved.count(), 1);
    assert.equal(await input.inputValue(), '');
    observed.success = /scene added.*export.*workspace.*world.*reload/i.test(await message());
    await input.fill(name);
    await button.click();
    assert.match(await message(), /unique name/i);
    assert.equal(await saved.count(), 1);
    assert.deepEqual(errors, []);
    console.log(JSON.stringify(observed));
} finally {
    if (browser) await browser.close();
    server.close();
}
