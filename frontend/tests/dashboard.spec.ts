import { test, expect } from '@playwright/test';

test.beforeEach(async({page})=>{
  await page.route('**/*',route=>new URL(route.request().url()).hostname.match(/^(127\.0\.0\.1|localhost)$/)?route.continue():route.abort());
});
test.afterEach(async({page})=>{await page.unrouteAll({behavior:'ignoreErrors'});});

test('offline dashboard, performance, correlation, units and CSV',async({page})=>{
  const errors:string[]=[]; page.on('pageerror',e=>errors.push(e.message));
  await page.goto('/');
  await expect(page.locator('#metrics-table tbody tr')).toHaveCount(5);
  await expect(page.locator('#notice')).toContainText('MODE DEMO');
  await expect(page.locator('#content')).toContainText('Risk & Correlation');
  await expect(page.locator('#content')).toContainText('IDR per troy ounce');
  await expect(page.locator('#content canvas')).toHaveCount(3);
  await page.locator('#performance-frequency').selectOption('yearly');
  await expect(page.locator('#period-table')).toContainText('2025');
  await expect(page.locator('#period-table tbody tr')).toHaveCount(15);
  const [download]=await Promise.all([page.waitForEvent('download'),page.getByRole('link',{name:'Metrics CSV',exact:false}).click()]);
  expect(download.suggestedFilename()).toBe('demo-metrics.csv');
  expect(await download.failure()).toBeNull();
  await expect(page.getByRole('button',{name:'Perbarui data'})).toBeDisabled();
  expect(errors).toEqual([]);
});

test('all four pages, headline model, strategy costs and gold filters',async({page})=>{
  await page.goto('/');await expect(page.locator('#metrics-table')).toBeVisible();
  await page.getByRole('button',{name:'Radar Berita',exact:true}).click();
  await expect(page.locator('#news-table')).toContainText('synthetic-label-fixture');
  await page.getByRole('textbox',{name:'Cari berita'}).fill('no-matching-headline-xyz');
  await expect(page.locator('#news-table')).toContainText('Belum ada data');
  await page.getByRole('button',{name:'Simulasi Strategi',exact:true}).click();
  await page.locator('input[name=fee_bps]').fill('25');
  await page.locator('input[name=slippage_bps]').fill('15');
  await page.locator('input[name=sma]').fill('5');
  const response=page.waitForResponse(r=>r.url().includes('/api/dashboard?')&&r.url().includes('fee_bps=25'));
  await page.getByRole('button',{name:'Jalankan simulasi'}).click();await response;
  await expect(page.locator('main')).not.toHaveAttribute('aria-busy','true');
  await expect(page.locator('#content')).toContainText('Chronological');
  await page.getByRole('button',{name:'Metodologi',exact:true}).click();
  await expect(page.locator('#content')).toContainText('mean(r)');
  await page.locator('select[name=ticker]').selectOption('GC=F');
  await page.getByRole('button',{name:'Terapkan filter'}).click();
  await expect(page.locator('main')).not.toHaveAttribute('aria-busy','true');
  await page.getByRole('button',{name:'Overview',exact:true}).click();
  await expect(page.locator('#stats')).toContainText('GC=F');
});

test('mobile navigation, tables and empty interval',async({page})=>{
  await page.setViewportSize({width:390,height:844});await page.goto('/');
  await expect(page.locator('#metrics-table tbody tr')).toHaveCount(5);
  for(const name of ['Radar Berita','Simulasi Strategi','Metodologi','Overview']){
    await page.getByRole('button',{name,exact:true}).click();
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  }
  await page.locator('input[name=start]').fill('2000-01-01');
  await page.locator('input[name=end]').fill('2000-01-02');
  await page.getByRole('button',{name:'Terapkan filter'}).click();
  await expect(page.locator('#content')).toContainText('Tidak ada harga');
});

test('mocked refresh and polling preserve draft filters and strategy inputs',async({page})=>{
  await page.clock.install(); let analyses=0,requests=0,refreshing=false,polls=0;
  await page.route('**/api/config',r=>r.fulfill({json:{demo_only:false,refresh_enabled:true}}));
  await page.route('**/api/dashboard?**',async r=>{requests++;const response=await r.fetch({url:r.request().url().replace('mode=market','mode=demo')});await r.fulfill({response});});
  await page.route('**/api/analysis',async r=>{analyses++;await r.continue();});
  await page.route('**/api/refresh',r=>{refreshing=true;return r.fulfill({status:202,json:{message:'mock refresh'}});});
  await page.route('**/api/status',r=>r.fulfill({json:{Harga:{running:refreshing&&polls++===0}}}));
  await page.goto('/');await expect(page.locator('#metrics-table')).toBeVisible();
  await page.getByRole('button',{name:'Perbarui data'}).click();
  await expect(page.locator('#job-status')).toContainText('sedang diperbarui');
  const initial=requests;await page.clock.fastForward(11000);await expect.poll(()=>requests).toBeGreaterThan(initial);
  await page.getByRole('button',{name:'Simulasi Strategi',exact:true}).click();
  await page.locator('input[name=sma]').fill('37');await page.locator('input[name=start]').fill('2024-01-15');
  const old=analyses;await page.clock.fastForward(61000);await expect.poll(()=>analyses).toBeGreaterThan(old);
  await expect(page.locator('input[name=sma]')).toHaveValue('37');
  await expect(page.locator('input[name=start]')).toHaveValue('2024-01-15');
  await expect(page.locator('#live-analysis .analysis-grid article')).toHaveCount(5);
});

test('mocked API failure displays recoverable error',async({page})=>{
  await page.route('**/api/dashboard?**',r=>r.fulfill({status:503,json:{detail:'Synthetic test outage'}}));
  await page.goto('/');await expect(page.locator('#error')).not.toBeEmpty();
  await expect(page.locator('main')).not.toHaveAttribute('aria-busy','true');
});

test('partial data is disclosed without silently substituting demo',async({page})=>{
  await page.route('**/api/dashboard?**',async r=>{
    const response=await r.fetch();const data=await response.json();
    data.demo=false;data.source_mode='market';data.missing_assets=['GC=F'];
    data.metrics=data.metrics.filter((m:{ticker:string})=>m.ticker!=='GC=F');
    await r.fulfill({json:data});
  });
  await page.goto('/');await expect(page.locator('#metrics-table tbody tr')).toHaveCount(4);
  await expect(page.locator('#notice')).toContainText('GC=F');
});
