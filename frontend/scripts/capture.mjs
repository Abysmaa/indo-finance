// Actual offline app captures; refuse an unlabeled market endpoint.
import {chromium} from '@playwright/test';
import {mkdir} from 'node:fs/promises';
const browser=await chromium.launch({headless:true});
try {
  const page=await browser.newPage({viewport:{width:1440,height:1080},deviceScaleFactor:1});
  const base=process.env.CAPTURE_URL??'http://127.0.0.1:8010';
  const config=await (await page.request.get(base+'/api/config')).json();
  if(!config.demo_only)throw new Error('Capture requires explicit offline synthetic demo');
  await page.route('**/*',route=>new URL(route.request().url()).origin===base?route.continue():route.abort());
  await page.goto(base);
  await page.locator('#metrics-table tbody tr').first().waitFor();
  await page.locator('body.demo-mode').waitFor();
  await page.evaluate(()=>document.fonts.ready);
  // Chart.js animates canvas independently of CSS animation settings.
  await page.waitForTimeout(1500);
  await mkdir('../docs/screenshots',{recursive:true});
  await page.screenshot({path:'../docs/screenshots/desktop-demo.png',animations:'disabled'});
  await page.locator('#correlation-table').scrollIntoViewIfNeeded();
  await page.screenshot({path:'../docs/screenshots/risk-demo.png',animations:'disabled'});
  await page.setViewportSize({width:390,height:844});
  await page.locator('#stats').scrollIntoViewIfNeeded();
  await page.waitForTimeout(300);
  await page.screenshot({path:'../docs/screenshots/mobile-demo.png',animations:'disabled'});
  console.log('3 screenshots captured from running SYNTHETIC DEMO');
} finally {await browser.close();}
