import {test, expect} from '@playwright/test';
import {createServer} from 'vite';

test('the map stops scheduling frames after settling and wakes for fresh input', async ({page}) => {
  test.setTimeout(90000);
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  const server = await createServer({logLevel:'error', server:{host:'127.0.0.1',port:0}});
  try {
    await server.listen();
    await page.route('**/__render-idle', route => route.fulfill({
      contentType:'text/html',
      body:'<!doctype html><style>body{margin:0}#map{width:960px;height:720px}#labels{display:none}</style><div id="map"></div><div id="labels"></div>',
    }));
    await page.goto(`http://127.0.0.1:${server.httpServer.address().port}/__render-idle`);
    await page.evaluate(async () => {
      const {CampusViewer} = await import('/src/viewer.js');
      const catalogue = await (await fetch('/models/catalogue.json')).json();
      const viewer = new CampusViewer(document.querySelector('#map'), document.querySelector('#labels'),
        catalogue.buildings, () => viewer.home(false), () => {});
      window.viewer = viewer;
      window.controlUpdates = 0;
      const update = viewer.controls.update;
      viewer.controls.update = (...args) => {
        window.controlUpdates++;
        return update(...args);
      };
      await viewer.load();
      await viewer.environmentReady;
    });

    const pose = () => page.evaluate(() => ({
      updates:window.controlUpdates,
      position:viewer.camera.position.toArray(),
      target:viewer.controls.target.toArray(),
      rotation:viewer.camera.quaternion.toArray(),
    }));
    const expectIdle = async () => {
      await expect.poll(() => page.evaluate(() =>
        viewer.frame === null && !viewer.renderPipeline.needsSettle && !viewer.loadingNearbyExteriors)).toBe(true);
      const start = await pose();
      await page.waitForTimeout(350);
      expect(await pose()).toEqual(start);
      expect(await page.evaluate(() => viewer.renderPipeline.scenePass.sampleLevel)).toBe(2);
      return start;
    };

    const beforeDrag = await expectIdle();
    await page.mouse.move(520,360);
    await page.mouse.down();
    await page.mouse.move(650,385,{steps:10});
    await page.mouse.up();
    const afterDrag = await expectIdle();
    expect(afterDrag.rotation).not.toEqual(beforeDrag.rotation);
    expect(afterDrag.updates).toBeGreaterThan(beforeDrag.updates);

    await page.mouse.wheel(120, 30);
    const afterPan = await expectIdle();
    expect(afterPan.target).not.toEqual(afterDrag.target);
    expect(afterPan.updates).toBeGreaterThan(afterDrag.updates);

    const beforeVisibilityChange = await page.evaluate(() => {
      Object.defineProperty(document,'hidden',{value:true,configurable:true});
      document.dispatchEvent(new Event('visibilitychange'));
      viewer.toggleLabels(false);
      return window.controlUpdates;
    });
    await page.waitForTimeout(100);
    expect(await page.evaluate(() => viewer.frame)).toBeNull();
    expect(await page.evaluate(() => window.controlUpdates)).toBe(beforeVisibilityChange);
    await page.evaluate(() => {
      delete document.hidden;
      document.dispatchEvent(new Event('visibilitychange'));
    });
    const afterVisibilityChange = await expectIdle();
    expect(afterVisibilityChange.updates).toBeGreaterThan(beforeVisibilityChange);
    await page.evaluate(() => viewer.dispose());
    expect(await page.evaluate(() => viewer.frame)).toBeNull();
    expect(errors).toEqual([]);
  } finally {
    await server.close();
  }
});
