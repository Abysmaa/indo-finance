import { test, expect } from '@playwright/test';

test('dashboard filters, four pages, charts, and simulation',async({page})=>{
  const errors:string[]=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto('/');
  await expect(page.locator('#content canvas').first()).toBeVisible();
  await page.locator('select[name=mode]').selectOption('demo');
  await page.getByRole('button',{name:'Terapkan filter'}).click();
  await expect(page.locator('#notice')).toContainText('MODE DEMO');
  await expect(page.locator('#content canvas')).toHaveCount(2);
  await expect(page.locator('tbody tr')).toHaveCount(5);
  await page.getByRole('button',{name:'Radar Berita',exact:true}).click();
  await expect(page.locator('#page-title')).toContainText('Radar Berita');
  await expect(page.locator('#content canvas')).toHaveCount(2);
  await page.getByRole('textbox',{name:'Cari berita'}).fill('no-matching-headline-xyz');
  await expect(page.locator('#news-table')).toContainText('Belum ada data');
  await page.getByRole('button',{name:'Simulasi Strategi',exact:true}).click();
  await expect(page.locator('#simulation')).toBeVisible();
  await page.locator('input[name=sma]').fill('5');
  await page.getByRole('button',{name:'Jalankan simulasi'}).click();
  await expect(page.locator('main')).not.toHaveAttribute('aria-busy','true');
  await page.getByRole('button',{name:'Metodologi',exact:true}).click();
  await expect(page.locator('#content')).toContainText('IDR per troy ounce');
  await page.locator('select[name=ticker]').selectOption('GC=F');
  await page.getByRole('button',{name:'Terapkan filter'}).click();
  await expect(page.locator('main')).not.toHaveAttribute('aria-busy','true');
  await page.getByRole('button',{name:'Overview',exact:true}).click();
  await expect(page.locator('#stats')).toContainText('GC=F');
  expect(errors).toEqual([]);
});

test('mobile layout and empty interval',async({page})=>{
  await page.setViewportSize({width:390,height:844});
  await page.goto('/');
  await expect(page.locator('#content canvas').first()).toBeVisible();
  await page.locator('input[name=start]').fill('2000-01-01');
  await page.locator('input[name=end]').fill('2000-01-02');
  await page.getByRole('button',{name:'Terapkan filter'}).click();
  await expect(page.locator('#content')).toContainText('Tidak ada harga');
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
});

test('market data reloads automatically when background refresh completes',async({page})=>{
  let requests=0;
  let refreshing=false;
  let polls=0;
  await page.clock.install();
  await page.route('**/api/dashboard?**',async route=>{requests++;await route.continue();});
  await page.route('**/api/refresh',async route=>{
    refreshing=true;
    await route.fulfill({status:202,json:{message:'started'}});
  });
  await page.route('**/api/status',async route=>{
    const running=refreshing&&polls++===0;
    await route.fulfill({json:{Harga:{running}}});
  });
  await page.goto('/');
  await expect(page.locator('#content canvas').first()).toBeVisible();
  await expect(page.locator('main')).not.toHaveAttribute('aria-busy','true');
  const initial=requests;
  await page.getByRole('button',{name:'Perbarui data'}).click();
  await expect(page.locator('#job-status')).toContainText('sedang diperbarui');
  await page.clock.fastForward(11000);
  await expect.poll(()=>requests).toBeGreaterThan(initial);
});

test('all asset analysis refreshes without overwriting a draft strategy',async({page})=>{
  let analyses=0;
  await page.clock.install();
  await page.route('**/api/analysis',async route=>{analyses++;await route.continue();});
  await page.goto('/');
  await expect(page.locator('#live-analysis .analysis-grid article')).toHaveCount(5);
  await expect(page.locator('#live-analysis')).toContainText('5 menit');
  await page.getByRole('button',{name:'Simulasi Strategi',exact:true}).click();
  await page.locator('input[name=sma]').fill('37');
  const initial=analyses;
  await page.clock.fastForward(61000);
  await expect.poll(()=>analyses).toBeGreaterThan(initial);
  await expect(page.locator('input[name=sma]')).toHaveValue('37');
  await page.locator('select[name=mode]').selectOption('demo');
  await page.getByRole('button',{name:'Terapkan filter'}).click();
  await expect(page.locator('#live-analysis')).toBeHidden();
});
