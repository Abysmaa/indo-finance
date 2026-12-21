import { Chart, registerables, type ChartConfiguration } from 'chart.js';
import { createIcons, Activity, ArrowUpRight, BarChart3, BookOpen, ChevronRight, CircleHelp, Globe, LayoutDashboard, Newspaper, RefreshCw, ShieldCheck, SlidersHorizontal, TrendingUp, Wallet } from 'lucide';
import './style.css';
import './glass.css';
import './portfolio.css';

Chart.register(...registerables);
Chart.defaults.color = '#b1c2d8';
Chart.defaults.font.family = 'Inter, ui-sans-serif, system-ui, sans-serif';
Chart.defaults.borderColor = 'rgba(204, 224, 255, 0.10)';
const icons = {Activity, ArrowUpRight, BarChart3, BookOpen, ChevronRight, CircleHelp, Globe, LayoutDashboard, Newspaper, RefreshCw, ShieldCheck, SlidersHorizontal, TrendingUp, Wallet};
const palette = ['#45dec0', '#6b9fff', '#bc96ff', '#f2c878', '#ef8caa'];
interface Metric { ticker: string; total_return_pct: number|null; cagr_pct: number|null; volatility_pct: number|null; sharpe_ratio: number|null; max_drawdown_pct: number|null }
interface Point { date: string; [key: string]: number|string|null }
interface News {title: string; description: string; source: string; url: string|null; published_at: string; day: string; score: number; label: string;model_version:string}
interface Summary {final_value: number; total_return_pct: number; trades: number;max_drawdown_pct:number|null;cagr_pct:number|null;volatility_pct:number|null;sharpe_ratio:number|null;net_cost:number}
interface Job {running: boolean; errors?: Record<string,string>}
interface PriceSource {ticker:string;source:string;source_url:string;unit:string;price_basis:string;from:string;to:string;observed_date:string|null;fetched_at:string|null;fx_date:string|null;fx_status:string|null;calendar_note:string|null}
type PortfolioRow = Record<string, unknown>;
interface Dashboard {monthly:PortfolioRow[];yearly:PortfolioRow[];benchmark:PortfolioRow[];correlation:PortfolioRow[];drawdown:PortfolioRow[];drawdown_episodes:PortfolioRow[];coverage:PortfolioRow[];insights:string[];strategy_methodology:Record<string,unknown>;research:{scenarios:PortfolioRow[];splits:PortfolioRow[];protocol:string};asset_prices:Point[];source_mode:string;model_version:string;demo: boolean; assets: Record<string,string>; ticker: string; last_date: string|null; missing_assets: string[]; metrics: Metric[]; normalized: Point[]; curve: Point[]; news: News[]; news_count: number; price_count: number; summary: {buy_and_hold: Summary; strategy: Summary}; trades: {date:string;action:string;price:number;units:number;[key:string]:unknown}[]; status: Record<string,Job>; sources:PriceSource[]}
const assetNames: Record<string,string> = {'BBCA.JK':'Bank Central Asia','BBRI.JK':'Bank Rakyat Indonesia','BMRI.JK':'Bank Mandiri','^JKSE':'IHSG','GC=F':'Emas · IDR/troy ounce'};
const esc = (value: unknown) => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]!));
const num = (n: number|null|undefined, suffix = '') => n == null || !Number.isFinite(n) ? '—' : n.toLocaleString('id-ID',{maximumFractionDigits:2}) + suffix;
const money = (n: number) => 'Rp ' + n.toLocaleString('id-ID',{maximumFractionDigits:0});
const day = (date: Date) => `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,'0')}-${String(date.getDate()).padStart(2,'0')}`;
const dateLabel = (value: string) => new Date(value).toLocaleDateString('id-ID',{day:'numeric',month:'short',year:'numeric',timeZone:'Asia/Jakarta'});
const icon = (name: string) => `<i data-lucide="${name}"></i>`;
let data: Dashboard|null = null;
let active = 0;
let charts: Chart[] = [];
let busy = false;
let pending = false;
let jobsRunning = false;
const now = new Date(); const past = new Date(now); past.setFullYear(past.getFullYear()-3);
document.querySelector('#app')!.innerHTML = `
<aside class="sidebar"><a class="brand" href="/"> <span class="brand-icon">${icon('activity')}</span><span>IndoInvest<small>S E N T I N E L</small></span></a>
<div class="workspace"><span class="workspace-icon">IS</span><div>Portfolio case study<small>Financial analytics & BI</small></div><span class="pill">CASE</span></div>
<p class="eyebrow nav-label">WORKSPACE</p><nav aria-label="Navigasi utama">${['Overview','Radar Berita','Simulasi Strategi','Metodologi'].map((s,i)=>`<button class="nav-item ${i===0?'active':''}" data-tab="${i}">${icon(['layout-dashboard','newspaper','trending-up','book-open'][i])}<span>${s}</span>${i===0?'<span class="nav-dot"></span>':''}</button>`).join('')}</nav>
<form id="filters"><div class="filter-heading"><p class="eyebrow">FILTER ANALISIS</p>${icon('sliders-horizontal')}</div>
<label>Aset utama<select name="ticker">${Object.entries(assetNames).map(([t,n])=>`<option value="${t}">${t} · ${n}</option>`).join('')}</select></label>
<label>Dari tanggal<input type="date" name="start" value="${day(past)}" max="${day(now)}" required></label>
<label>Sampai tanggal<input type="date" name="end" value="${day(now)}" max="${day(now)}" required></label>
<label class="range-label">Risk-free rate <strong id="risk-value">6%</strong><input name="risk_free" type="range" min="0" max="15" step="0.25" value="6"></label>
<label>Sumber data<select name="mode"><option value="market">Data pasar</option><option value="demo">Demo simulasi</option></select></label>
<button class="primary full" type="submit">Terapkan filter ${icon('arrow-up-right')}</button></form>
<div class="sidebar-note">${icon('shield-check')}<div>Data, bukan spekulasi.<small>Analisis untuk keputusan yang lebih terukur.</small></div></div>
<footer>${icon('globe')} Pasar Indonesia <span>WIB</span></footer></aside>
<main><header class="topbar"><div class="breadcrumb">Workspace ${icon('chevron-right')} <span id="crumb">Overview</span></div><span class="top-label">INDONESIA INVESTMENT INTELLIGENCE</span></header>
<section class="page-heading"><div><div class="eyebrow green">YOUR MARKET, IN PERSPECTIVE</div><h1 id="page-title">Perbandingan Investasi<span>.</span></h1><p id="page-subtitle">Kenali performa, pahami risiko, temukan perspektif baru.</p></div><button id="refresh" class="secondary">${icon('refresh-cw')} Perbarui data</button></section>
<div id="notice" aria-live="polite"></div><div id="error" role="alert"></div><div id="job-status"></div>
<section id="latest-quotes" aria-live="polite"></section><section id="stats" class="stats"><div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div></section>
<section id="live-analysis" aria-live="polite"></section><div id="content" aria-live="polite"><div class="empty">Menyiapkan ruang analisis Anda…</div></div><div id="provenance"></div>
<footer class="main-footer"><span>◈ IndoInvest Sentinel <span class="muted">/ Investment analytics</span></span><span>Untuk edukasi. Bukan saran investasi.</span></footer></main>`;
const $ = <T extends HTMLElement = HTMLElement>(selector: string) => document.querySelector<T>(selector)!;
const form = $('#filters') as HTMLFormElement;
let parameters = new URLSearchParams();
function readFilters() {
  parameters = new URLSearchParams(new FormData(form) as unknown as Record<string,string>);
  parameters.set('risk_free', String(Number(parameters.get('risk_free'))/100));
  for(const [key,value] of Object.entries(strategy)) parameters.set(key,String(value));
}
const strategy = {sma:20,window:7,threshold:.1,fee_bps:10,slippage_bps:5,min_news_days:5};
function draw(id: string, config: ChartConfiguration) {
  const canvas = document.querySelector<HTMLCanvasElement>('#'+id);
  if(canvas) charts.push(new Chart(canvas, config));
}
const chartOptions = {responsive:true, maintainAspectRatio:false, plugins:{legend:{position:'bottom' as const, labels:{usePointStyle:true,boxWidth:7,padding:20}}}, scales:{x:{grid:{display:false},ticks:{maxTicksLimit:7}}, y:{grid:{color:'#1b2836'},ticks:{maxTicksLimit:6}}}};
function line(id: string, points: Point[], keys: string[], labels: string[], yLabel='Value / index (see title)') {
  draw(id,{type:'line',data:{labels:points.map(p=>dateLabel(p.date)),datasets:keys.map((k,i)=>({label:labels[i],data:points.map(p=>p[k] as number|null),borderColor:palette[i],backgroundColor:palette[i]+'15',borderWidth:2,pointRadius:0,pointHitRadius:10,tension:.12,spanGaps:false}))},options:{...chartOptions,scales:{...chartOptions.scales,y:{...chartOptions.scales.y,title:{display:true,text:yLabel}}}}});
}
function card(label: string, value: string, detail: string, symbol: string, extra='') {
  return `<article class="stat"><div class="stat-label">${label}<span>${icon(symbol)}</span></div><strong>${value}</strong><small class="${extra}">${detail}</small></article>`;
}
function panel(title: string, subtitle: string, body: string, extra='') {
  return `<section class="panel ${extra}"><div class="panel-heading"><div><h2>${title}</h2><p>${subtitle}</p></div>${icon('arrow-up-right')}</div>${body}</section>`;
}
function table(headers: string[], rows: string[][]) {
  return `<div class="table-scroll"><table><thead><tr>${headers.map(h=>`<th scope="col">${h}</th>`).join('')}</tr></thead><tbody>${rows.length?rows.map(r=>`<tr>${r.map(c=>`<td>${c}</td>`).join('')}</tr>`).join(''):`<tr><td colspan="${headers.length}" class="empty">Belum ada data pada rentang ini.</td></tr>`}</tbody></table></div>`;
}
function metricTable() {
  return table(['Instrumen','Total Return','CAGR','Volatilitas','Sharpe Ratio','Max Drawdown'],data!.metrics.map((m,i)=>[
    `<div class="asset-cell"><span style="--asset:${palette[i]}">${esc(m.ticker.slice(0,2).replace('^','I'))}</span><div><b>${esc(m.ticker)}</b><small>${esc(assetNames[m.ticker])}</small></div></div>`,
    `<span class="${(m.total_return_pct??0)>=0?'green':'red'}">${num(m.total_return_pct,'%')}</span>`,num(m.cagr_pct,'%'),num(m.volatility_pct,'%'),`<span class="score">${num(m.sharpe_ratio)}</span>`,`<span class="red">${num(m.max_drawdown_pct,'%')}</span>`]));
}
function render() {
  if(!data) return;
  charts.forEach(c=>c.destroy()); charts=[];
  const d=data;
  $('#live-analysis').hidden=parameters.get('mode')==='demo';
  $('#latest-quotes').hidden=parameters.get('mode')==='demo';
  const names=['Perbandingan Investasi','Radar Berita & Sentimen','Simulasi Strategi','Metodologi & Disclaimer'];
  $('#page-title').innerHTML = names[active]+'<span>.</span>';
  $('#crumb').textContent=['Overview','Radar Berita','Simulasi Strategi','Metodologi'][active];
  $('#page-subtitle').textContent=['Kenali performa, pahami risiko, temukan perspektif baru.',`Baca cerita di balik pergerakan ${d.ticker}.`,'Uji ide investasi Anda dengan data dan aturan yang terukur.','Transparansi di balik setiap angka dan sinyal.'][active];
  document.querySelectorAll<HTMLButtonElement>('[data-tab]').forEach(b=>{b.classList.toggle('active',Number(b.dataset.tab)===active);b.setAttribute('aria-current',Number(b.dataset.tab)===active?'page':'false');});
  $('#notice').innerHTML=d.demo?`<div class="notice demo"><span class="dot"></span><b>MODE DEMO</b><span>Harga dan berita sintetis untuk demonstrasi. Bukan data pasar.</span></div>`:`<div class="notice live"><span class="dot"></span><b>DATA PASAR</b><span>Histori harian terakhir ${d.last_date?dateLabel(d.last_date):'—'} · Cache lokal${d.missing_assets.length?' · Belum tersedia: '+esc(d.missing_assets.join(', ')):''}</span></div>`;
  const current=d.metrics.find(m=>m.ticker===d.ticker);
  document.body.classList.toggle('demo-mode',d.demo);
  $('#stats').innerHTML = active===2 ?
    card('Buy & Hold',money(d.summary.buy_and_hold.final_value),`${num(d.summary.buy_and_hold.total_return_pct,'%')} total return`,'wallet')+
    card('Sentimen + SMA',money(d.summary.strategy.final_value),`${num(d.summary.strategy.total_return_pct,'%')} total return`,'trending-up')+
    card('Selisih nilai akhir',money(d.summary.strategy.final_value-d.summary.buy_and_hold.final_value),'Terhadap Buy & Hold','bar-chart-3')+
    card('Transaksi strategi',String(d.summary.strategy.trades),'Setiap beli / jual = 1 transaksi','activity') :
    card('Instrumen investasi',String(d.metrics.length).padStart(2,'0'),'Saham · indeks · emas','layout-dashboard')+
    card('Return aset utama',num(current?.total_return_pct,'%'),esc(d.ticker)+' · periode terpilih','trending-up',(current?.total_return_pct??0)>=0?'green':'red')+
    card('Berita terpantau',d.news_count.toLocaleString('id-ID'),`${d.news.length} berita terkait ${esc(d.ticker)}`,'newspaper')+
    card('Risk-free rate',num(Number(parameters.get('risk_free'))*100,'%'),'Asumsi imbal hasil tahunan','shield-check');
  if(active===0) {
    $('#content').innerHTML=`<div class="section-label"><h2>Gambaran pasar</h2><span class="subtle-pill">${esc(parameters.get('start'))} — ${esc(parameters.get('end'))}</span></div><div class="chart-grid">${panel('Pertumbuhan investasi','Dibandingkan pada basis yang sama: indeks 100.', '<div class="chart"><canvas id="growth"></canvas></div>')}${panel('Risiko vs. imbal hasil','Sumbu X: volatilitas · Sumbu Y: CAGR', '<div class="chart"><canvas id="risk"></canvas></div>')}</div>${panel('Performa instrumen','Angka pada periode terpilih. Sharpe lebih tinggi menunjukkan return relatif risiko yang lebih baik.',`<div id="metrics-table">${metricTable()}</div>`) }<p class="footnote">Emas dalam IDR per troy ounce · IHSG dalam poin · Normalisasi dimulai pada tanggal bersama pertama.</p>`;
    appendPortfolio(d);
    line('growth',d.normalized,Object.keys(d.assets),Object.keys(d.assets),'Growth index (base 100)');
    const points=d.metrics.filter(m=>m.cagr_pct!=null&&m.volatility_pct!=null);
    draw('risk',{type:'scatter',data:{datasets:points.map((m,i)=>({label:`${m.ticker} · Sharpe ${num(m.sharpe_ratio)}`,data:[{x:m.volatility_pct!,y:m.cagr_pct!}],backgroundColor:m.sharpe_ratio==null?'#8b9db0':`hsl(${Math.max(0,Math.min(160,80+m.sharpe_ratio*40))},65%,65%)`,pointRadius:9,pointHoverRadius:12,borderColor:palette[i]}))},options:{...chartOptions,scales:{x:{title:{display:true,text:'Volatilitas (%)'},grid:{color:'#1b2836'}},y:{title:{display:true,text:'CAGR (%)'},grid:{color:'#1b2836'}}}}});
  } else if(active===1) {
    $('#content').innerHTML=`<div class="chart-grid">${panel('Distribusi sentimen',`Berita terkait ${esc(d.ticker)} pada periode terpilih.`, '<div class="chart"><canvas id="sentiment"></canvas></div>')}${panel('Harga & jejak berita','Marker berita pada tanggal perdagangan yang sama.', '<div class="chart"><canvas id="news-price"></canvas></div>')}</div>${panel('Kabar terbaru','Judul, sumber, dan sentimen dalam satu tempat.',`<label class="search-label"><input id="search" placeholder="Cari judul atau sumber berita…" aria-label="Cari berita"></label><div id="news-table"></div>`)}<p class="footnote">Waktu publikasi dalam WIB. Berita hari libur tetap ada di tabel, tanpa dipindahkan ke harga sebelumnya.</p>`;
    draw('sentiment',{type:'bar',data:{labels:['Positif','Netral','Negatif'],datasets:[{label:'Jumlah berita',data:['Positif','Netral','Negatif'].map(l=>d.news.filter(n=>n.label===l).length),backgroundColor:['#45dec0','#8194aa','#f08b9c'],borderRadius:6,barPercentage:.5}]},options:chartOptions});
    draw('news-price',{type:'line',data:{labels:d.asset_prices.map(p=>dateLabel(p.date)),datasets:[{label:'Harga penutupan',data:d.asset_prices.map(p=>p.close as number),borderColor:'#6b9fff',pointRadius:0,borderWidth:2},...['Positif','Negatif'].map((label,i)=>({label,data:d.asset_prices.map(p=>d.news.some(n=>n.label===label&&n.day.slice(0,10)===p.date.slice(0,10))?p.close as number:null),borderColor:i?'#f08b9c':'#45dec0',backgroundColor:i?'#f08b9c':'#45dec0',showLine:false,pointRadius:4}))]},options:chartOptions});
    newsTable(''); $('#search').addEventListener('input',e=>newsTable((e.target as HTMLInputElement).value));
  } else if(active===2) {
    $('#content').innerHTML=`<section class="panel parameters"><div><h2>Atur strategi Anda</h2><p>Modal awal Rp10.000.000 · ${esc(d.ticker)}</p></div><form id="strategy"><label>Periode SMA<input name="sma" type="number" min="2" max="100" value="${strategy.sma}" required></label><label>Rolling sentimen (hari)<input name="window" type="number" min="1" max="30" value="${strategy.window}" required></label><label>Ambang sentimen (±)<input name="threshold" type="number" min="0" max="1" step=".05" value="${strategy.threshold}" required></label><label>Fee per order (bps)<input name="fee_bps" type="number" min="0" max="500" step="1" value="${strategy.fee_bps}" required></label><label>Slippage per order (bps)<input name="slippage_bps" type="number" min="0" max="500" step="1" value="${strategy.slippage_bps}" required></label><label>Minimum news days<input name="min_news_days" type="number" min="1" max="60" value="${strategy.min_news_days}" required></label><button class="primary" type="submit">Jalankan simulasi ${icon('arrow-up-right')}</button></form></section>${panel('Dua strategi, satu titik awal','Buy & Hold dibandingkan dengan strategi berbasis sentimen dan tren.', '<div class="chart tall"><canvas id="simulation"></canvas></div>')}<p class="footnote">${d.news.length} berita dalam periode. Tidak ada berita berbeda dari sentimen netral. Berita baru memenuhi syarat setelah tersedia di sistem. Sinyal dieksekusi pada penutupan sesi observasi terverifikasi berikutnya; fee dan slippage diperhitungkan. Indeks/futures/adjusted prices adalah proxy, bukan order retail yang dapat dieksekusi.</p>${panel('Riwayat transaksi',`${d.summary.buy_and_hold.trades} transaksi Buy & Hold · ${d.trades.length} transaksi strategi`,strategyLedger(d))}`;
    appendStrategyResearch(d);
    line('simulation',d.curve,['buy_and_hold','strategy'],['Buy & Hold','Sentimen + SMA'],'Portfolio equity (IDR)');
    $('#strategy').addEventListener('submit',e=>{e.preventDefault();const f=new FormData(e.target as HTMLFormElement);strategy.sma=Number(f.get('sma'));strategy.window=Number(f.get('window'));strategy.threshold=Number(f.get('threshold'));strategy.fee_bps=Number(f.get('fee_bps'));strategy.slippage_bps=Number(f.get('slippage_bps'));strategy.min_news_days=Number(f.get('min_news_days'));readFilters();void load();});
  } else {
    $('#content').innerHTML=`<div class="method-grid">${panel('01 / Mengukur performa','Rumus yang dapat diperiksa kembali.',`<div class="prose"><h3>Total Return</h3><code>(harga akhir / harga awal − 1) × 100%</code><h3>CAGR</h3><code>((akhir / awal)^(365,25 / hari) − 1) × 100%</code><h3>Volatilitas tahunan</h3><code>std sampel return harian × √252</code><h3>Sharpe Ratio</h3><code>(mean(r) - ((1 + RF)^(1/252) - 1)) / std_sampel(r) x sqrt(252)</code><h3>Maximum Drawdown</h3><code>min(harga / puncak berjalan − 1)</code><p>Rasio dihitung dalam desimal. Hasil tidak terdefinisi ditampilkan sebagai —, tanpa NaN atau infinity.</p></div>`)}${panel('02 / Membaca sinyal','Aturan sederhana, asumsi transparan.',`<div class="prose"><h3>Sentimen finansial Indonesia</h3><p>Lexicon dan negasi sederhana menghasilkan skor −1 sampai +1. Skor positif, nol, dan negatif menentukan label. Skor berita dihitung dari artikel yang sudah tersedia dalam rolling window kalender. Versi model ditampilkan; evaluasi manusia dan ML masih pending. Hari tanpa berita tidak memiliki skor, berbeda dari berita netral.</p><h3>Kapan membeli?</h3><p>Rolling sentimen &gt; ambang dan harga penutupan &gt; SMA. SMA hanya memakai observasi asli dan menunggu window penuh. Waktu keputusan 16:30 WIB, berita harus sudah dipublikasikan DAN tersedia di sistem. Eksekusi pada penutupan sesi asli berikutnya. Sesi futures yang belum terverifikasi diblokir.</p><h3>Kapan menjual?</h3><p>Sentimen &lt; −ambang atau harga penutupan &lt; SMA. Sinyal hari ini dieksekusi pada penutupan sesi berikutnya.</p><h3>Asumsi simulasi</h3><p>Unit pecahan, seluruh modal, fee dan slippage dalam bps per order, tanpa bunga kas. Posisi terbuka dinilai pada harga terakhir, tanpa likuidasi paksa.</p></div>`)}</div>${panel('03 / Sumber & batasan','Kenali konteks sebelum menarik kesimpulan.',`<div class="prose"><p>Harga utama dari arsip harian Aethereal (mirror Yahoo Finance), kurs referensi Frankfurter (ECB), dan berita Google News RSS Indonesia. Yahoo langsung menjadi fallback ketika arsip alternatif gagal. Sumber, basis harga, satuan, dan tanggal observasi tersimpan di SQLite dan dapat dilihat di bagian sumber harga. Forward-fill hanya untuk grafik perbandingan. Metrik/SMA/backtest memakai observasi sendiri, tanpa filling. Harga adjusted, level indeks, dan futures tidak setara. Annualisasi 252 periode observasi/tahun adalah asumsi; hasil window pendek tidak stabil. Korelasi bukan kausalitas.</p><p>GC=F × USDIDR=X adalah futures emas dalam <b>IDR per troy ounce</b>, tidak dibagi 31,1035. Bukan harga Antam per gram. IHSG dalam poin.</p><p>Cakupan RSS dapat lebih pendek dari riwayat harga. Tanggal publikasi belum tentu sama dengan waktu pertama berita tersedia. Backtest belum membuktikan performa investasi riil. Mode demo menggunakan harga dan berita sintetis, tidak disimpan sebagai data pasar.</p></div>`)}<div class="notice demo"><b>DISCLAIMER</b> Aplikasi untuk edukasi dan portofolio analisis data, bukan saran keuangan profesional.</div>`;
  }
  if(!d.price_count&&active!==3) $('#content').insertAdjacentHTML('afterbegin','<div class="notice demo">Tidak ada harga pada rentang ini. Perluas filter tanggal atau perbarui data.</div>');
  $('#provenance').innerHTML=d.demo?'':`<details class="panel source-details"><summary>Sumber harga & cakupan data <span>Arsip harian · bukan kuotasi real-time</span></summary>${table(['Aset','Penyedia','Basis / Satuan','Cakupan cache','Observasi terakhir','Fetched (UTC)','FX date / status','Session / provider notes'],(d.sources??[]).map(s=>[
    `<b>${esc(s.ticker)}</b>`, /^https:\/\//i.test(s.source_url)?`<a href="${esc(s.source_url)}" target="_blank" rel="noopener noreferrer">${esc(s.source)} ↗</a>`:esc(s.source),
    `<div class="news-title">${esc(s.price_basis)}<small>${esc(s.unit||'Satuan cache lama belum dicatat')}</small></div>`,`${dateLabel(s.from)} – ${dateLabel(s.to)}`,s.observed_date?dateLabel(s.observed_date):'Tidak tercatat pada cache lama',esc(s.fetched_at),esc(s.fx_date??'N/A')+' / '+esc(s.fx_status??'N/A'),esc(s.calendar_note)
  ]))}<p class="prose">Aethereal menerbitkan ulang data pasar Yahoo Finance melalui arsip terpisah. Saham memakai adjusted close; IHSG memakai level indeks; emas tetap GC=F futures dalam IDR per troy ounce. Kurs <a href="https://frankfurter.dev/v1/" target="_blank" rel="noopener noreferrer">Frankfurter (ECB)</a> adalah kurs referensi harian. Hari libur di-forward-fill; tanggal observasi bisa lebih lama dari akhir grafik. Label sesi mengikuti arsip penyedia, termasuk sesi futures yang berbeda kalender dari IDX. Pembaruan arsip dapat tertunda. Gratis untuk riset dan edukasi.</p></details>`;
  createIcons({icons});
}
function newsTable(query: string) {
  const list=data!.news.filter(n=>(n.title+' '+n.source).toLowerCase().includes(query.toLowerCase()));
  $('#news-table').innerHTML=table(['Berita','Publikasi (WIB)','Sentimen','Skor','Model'],list.map(n=>{
    const validLink=n.url&&/^https?:\/\//i.test(n.url);
    return [`<div class="news-title">${validLink?`<a href="${esc(n.url)}" target="_blank" rel="noopener noreferrer">${esc(n.title)} ↗</a>`:esc(n.title)}<small>${esc(n.source)}</small></div>`,dateLabel(n.published_at),`<span class="badge ${n.label==='Positif'?'positive':n.label==='Negatif'?'negative':'neutral'}">${esc(n.label)}</span>`,num(n.score),esc(n.model_version??'unknown legacy')];
  }));
}
async function load() {
  if(busy){pending=true;return;}
  busy=true; $('#error').textContent=''; $('main').setAttribute('aria-busy','true');
  try {
    const response=await fetch('/api/dashboard?'+parameters,{signal:AbortSignal.timeout(20000)});
    if(!response.ok){const body=await response.json();throw new Error(typeof body.detail==='string'?body.detail:'Filter tidak valid. Periksa tanggal dan parameter.');}
    const search=document.querySelector<HTMLInputElement>('#search')?.value;
    data=await response.json();render();
    if(search&&document.querySelector('#search')){ $<HTMLInputElement>('#search').value=search;newsTable(search); }
    await pollStatus();
  } catch(e) {$('#error').innerHTML=`<div class="notice error">${esc(e instanceof Error?e.message:'Gagal mengambil data.')} Silakan coba lagi.</div>`;}
  finally {busy=false;$('main').removeAttribute('aria-busy');if(pending){pending=false;void load();}}
}
async function pollStatus() {
  try {
    const response=await fetch('/api/status',{signal:AbortSignal.timeout(5000)});if(!response.ok)return;
    const states:Record<string,Job>=await response.json();
    const wasRunning=jobsRunning;
    jobsRunning=Object.values(states).some(s=>s.running);
    $('#job-status').innerHTML=Object.entries(states).map(([name,s])=>s.running?`<div class="job"><span class="dot pulse"></span>${esc(name)} sedang diperbarui di latar belakang…</div>`:s.errors&&Object.keys(s.errors).length?`<details class="job"><summary>${esc(name)}: sebagian sumber belum tersedia. Cache tetap dipakai.</summary><p>${esc(Object.entries(s.errors).map(([k,v])=>k+': '+v).join(' · '))}</p></details>`:'').join('');
    if(wasRunning&&!jobsRunning) backgroundDashboard();
  } catch { /* Main request reports connection errors; status polling is best effort. */ }
}
document.querySelectorAll<HTMLButtonElement>('[data-tab]').forEach(b=>b.addEventListener('click',()=>{active=Number(b.dataset.tab);render();}));
form.addEventListener('submit',e=>{e.preventDefault();readFilters();void load();});
form.querySelector('[name=risk_free]')!.addEventListener('input',e=>{$('#risk-value').textContent=(e.target as HTMLInputElement).value+'%';});
$('#refresh').addEventListener('click',async()=>{
  const button=$<HTMLButtonElement>('#refresh');button.disabled=true;
  try {const r=await fetch('/api/refresh',{method:'POST',signal:AbortSignal.timeout(10000)});if(!r.ok)throw new Error('Pembaruan gagal dimulai');await pollStatus();}
  catch(e){$('#error').innerHTML=`<div class="notice error">${esc(e instanceof Error?e.message:'Pembaruan gagal')}</div>`;}
  finally{button.disabled=false;}
});
readFilters();createIcons({icons});
setInterval(()=>{if(!document.hidden&&!busy)void pollStatus();},10000);

interface LatestQuote {ticker:string;price:number|null;as_of:string|null;precision:string;source:string;unit:string;status:string;error:string|null}
let quoteBusy=false;
async function loadQuotes(){
  if(quoteBusy||document.hidden)return;
  quoteBusy=true;
  try{
    const response=await fetch('/api/quotes',{signal:AbortSignal.timeout(18000)});
    if(!response.ok)throw new Error('Sumber kuotasi tidak tersedia');
    const result:{quotes:LatestQuote[];checked_at:string}=await response.json();
    const quoteOpen=document.querySelector<HTMLDetailsElement>('#quote-details')?.open??false;
    $('#latest-quotes').innerHTML=`<details id="quote-details" class="panel quote-panel" ${quoteOpen?'open':''}><summary>Latest available quotes: timestamps & delay</summary><div class="panel-heading"><div><h2>Kuotasi terbaru yang tersedia</h2><p>Diperiksa otomatis setiap 60 detik. Keterlambatan bursa belum terverifikasi; emas dan kurs memakai penutupan/referensi harian. Terpisah dari grafik dan backtest.</p></div></div><div class="quote-grid">${result.quotes.map(q=>{
      const time=q.as_of?(q.precision==='date'?dateLabel(q.as_of):new Date(q.as_of).toLocaleString('id-ID',{timeZone:'Asia/Jakarta'})+' WIB'):'Belum tersedia';
      const old=q.as_of&&Date.now()-new Date(q.as_of).getTime()>36*3600000;
      const label=q.status==='unavailable'?'Tidak tersedia':q.status==='end_of_day'?'Akhir hari':old?'Observasi lama':'Delay belum terverifikasi';
      return `<article><b>${esc(q.ticker)}</b><strong>${num(q.price)}</strong><small>${esc(q.unit)}</small><span class="badge ${old?'negative':'neutral'}">${label}</span><small>Observasi: ${esc(time)}</small><small>${esc(q.source)}</small></article>`;
    }).join('')}</div><p class="footnote">Terakhir diperiksa: ${esc(new Date(result.checked_at).toLocaleString('id-ID',{timeZone:'Asia/Jakarta'}))} WIB. Waktu pemeriksaan bukan waktu transaksi. Harga berjalan tidak dimasukkan ke histori adjusted close.</p></details>`;
  }catch{ $('#latest-quotes').innerHTML='<div class="notice demo">Kuotasi terbaru tidak dapat dihubungi. Histori di bawah tetap tersedia. Sistem mencoba lagi dalam 60 detik.</div>'; }
  finally{quoteBusy=false;}
}
setInterval(()=>void loadQuotes(),60000);

interface AssetAnalysis {ticker:string;name:string;quote:LatestQuote|null;daily_observed_date:string|null;sma20:number|null;trend:string;news_count_24h:number;sentiment_24h:number|null;sentiment_label:string;summary:string;news_as_of:string|null;headlines:{title:string;url:string|null;source:string;published_at:string}[]}
let analysisBusy=false;
async function loadAnalysis(){
  if(analysisBusy||document.hidden)return;
  analysisBusy=true;
  try{
    const r=await fetch('/api/analysis',{signal:AbortSignal.timeout(20000)});
    if(!r.ok)throw new Error('Analisis gagal');
    const result:{assets:AssetAnalysis[];generated_at:string;ingestion:Record<string,Job & {finished_at?:string}>}=await r.json();
    const existing=document.querySelector<HTMLDetailsElement>('#analysis-details');
    const open=existing?existing.open:false;
    const newsJob=result.ingestion.Berita;
    const newsStatus=newsJob?.running?'RSS sedang diperbarui':newsJob?.finished_at?'RSS terakhir diperiksa '+new Date(newsJob.finished_at).toLocaleString('id-ID',{timeZone:'Asia/Jakarta'})+' WIB':'RSS menunggu pemeriksaan terjadwal';
    const newsError=newsJob?.errors&&Object.keys(newsJob.errors).length?' Sebagian sumber berita gagal; cache tetap digunakan.':'';
    $('#live-analysis').innerHTML=`<details class="panel analysis-panel" id="analysis-details" ${open?'open':''}><summary>Analisis terbaru: semua aset <span>Otomatis setiap 60 detik</span></summary><p class="analysis-intro">Ringkasan kondisi terbaru di luar filter histori. Berita diperiksa setiap 5 menit. ${esc(newsStatus)}.${esc(newsError)} Kuotasi dapat tertunda; tren memakai histori harian, bukan harga intraday.</p><div class="analysis-grid">${result.assets.map(a=>{
      const q=a.quote;
      const quoteTime=q?.as_of?(q.precision==='date'?dateLabel(q.as_of):new Date(q.as_of).toLocaleString('id-ID',{timeZone:'Asia/Jakarta'})+' WIB'):'Belum tersedia';
      const links=a.headlines.map(n=>`<li>${n.url&&/^https?:\/\//i.test(n.url)?`<a href="${esc(n.url)}" target="_blank" rel="noopener noreferrer">${esc(n.title)}</a>`:esc(n.title)}<small>${esc(n.source)} ? ${esc(new Date(n.published_at).toLocaleString('id-ID',{timeZone:'Asia/Jakarta'}))} WIB</small></li>`).join('');
      return `<article><div class="analysis-title"><b>${esc(a.ticker)}</b><span class="badge neutral">${esc(a.trend)}</span></div><small>${esc(a.name)}</small><strong>${num(q?.price)} <small>${esc(q?.unit??'')}</small></strong><small>Kuotasi: ${esc(quoteTime)} ? ${q?.status==='end_of_day'?'data harian':'delay belum terverifikasi'}</small><p>${esc(a.summary)}</p><div class="analysis-facts"><span>Sentimen 24 jam <b>${num(a.sentiment_24h)}</b></span><span>${esc(a.sentiment_label)}</span><span>SMA20 histori <b>${num(a.sma20)}</b></span></div><small>Observasi histori: ${a.daily_observed_date?dateLabel(a.daily_observed_date):'belum tersedia'}. Harga kuotasi tidak dibandingkan langsung dengan SMA adjusted close.</small>${links?`<ul>${links}</ul>`:'<p class="muted">Belum ada berita bertanggal valid dalam 24 jam. Ini bukan sinyal netral.</p>'}<button class="secondary asset-detail" data-asset="${esc(a.ticker)}">Lihat radar ${esc(a.ticker)} ?</button></article>`;
    }).join('')}</div><p class="footnote">Dihitung: ${esc(new Date(result.generated_at).toLocaleString('id-ID',{timeZone:'Asia/Jakarta'}))} WIB. Waktu analisis bukan waktu transaksi. Ringkasan berbasis aturan, bukan rekomendasi beli/jual.</p></details>`;
    document.querySelectorAll<HTMLButtonElement>('.asset-detail').forEach(button=>button.addEventListener('click',()=>{
      form.querySelector<HTMLSelectElement>('[name=ticker]')!.value=button.dataset.asset!;readFilters();active=1;void load();
    }));
  }catch{ $('#live-analysis').innerHTML='<div class="notice demo">Analisis terbaru belum dapat diperbarui. Percobaan otomatis berikutnya dalam 60 detik.</div>'; }
  finally{analysisBusy=false;}
}
function backgroundDashboard(){
  if(document.hidden||busy)return;
  if(document.activeElement instanceof HTMLInputElement||document.activeElement instanceof HTMLSelectElement)return;
  const draft=document.querySelector<HTMLFormElement>('#strategy');
  if(draft){const values=new FormData(draft);if(Object.entries(strategy).some(([k,v])=>Number(values.get(k))!==v))return;}
  void load();
}
setInterval(()=>{void loadAnalysis();backgroundDashboard();},60000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden){void loadQuotes();void loadAnalysis();backgroundDashboard();}});

async function initialize(){
  try{
    const response=await fetch('/api/config');
    if(response.ok){const c=await response.json();if(c.demo_only){
      form.querySelector<HTMLSelectElement>('[name=mode]')!.value='demo';
      form.querySelector<HTMLOptionElement>('[name=mode] option[value=market]')!.disabled=true;
      form.querySelector<HTMLInputElement>('[name=start]')!.value=c.demo_start;
      form.querySelector<HTMLInputElement>('[name=end]')!.value=c.demo_end;
    } $<HTMLButtonElement>('#refresh').disabled=!c.refresh_enabled;}
  }catch{/* The main data request supplies a visible connection error. */}
  readFilters();await load();void loadQuotes();void loadAnalysis();
}
void initialize();

let performanceFrequency='monthly';
const numeric=(r:PortfolioRow,k:string,suffix='')=>num(typeof r[k]==='number'?r[k] as number:null,suffix);
function exportLink(kind:string,label:string){return `<a class="export-link" href="/api/export/${kind}?${esc(parameters.toString())}" download>${label} CSV</a>`;}
function strategyLedger(d:Dashboard){
  return exportLink('trades','Strategy ledger')+exportLink('baseline_trades','Buy & Hold ledger')+table(['Signal date','Execution date','Action','Fill price','Qty (fractional)','Fee (IDR)','Cash (IDR)','Position qty'],d.trades.map(t=>[
    esc(t.signal_date??'Initial allocation'),dateLabel(t.date),esc(t.action),num(t.price),num(t.units),numeric(t,'fee'),numeric(t,'cash'),numeric(t,'position_qty')
  ]));
}
function appendPortfolio(d:Dashboard){
  const cells=d.correlation??[];
  const tickers=Object.keys(d.assets);
  const heatmap=`<div class="table-scroll"><table id="correlation-table"><caption>Matched-interval return correlation; minimum 20 matched returns</caption><thead><tr><th scope="col">Asset</th>${tickers.map(t=>`<th scope="col">${esc(t)}</th>`).join('')}</tr></thead><tbody>${tickers.map(a=>`<tr><th scope="row">${esc(a)}</th>${tickers.map(b=>{
    const cell=cells.find(c=>c.asset_a===a&&c.asset_b===b);
    const value=typeof cell?.correlation==='number'?cell.correlation:null;
    const color=value==null?'transparent':value>=0?`rgba(45,170,135,${.1+Math.abs(value)*.4})`:`rgba(210,80,125,${.1+Math.abs(value)*.4})`;
    return `<td tabindex="0" style="background:${color}" title="Matched returns: ${esc(cell?.matched_returns??0)}; ${esc(cell?.start??'?')} to ${esc(cell?.end??'?')}"><b>${num(value)}</b><small>n=${esc(cell?.matched_returns??0)}</small></td>`;
  }).join('')}</tr>`).join('')}</tbody></table></div><div class="correlation-legend"><span>-1: inverse</span><span>0: no measured linear relation</span><span>+1: same direction</span></div>`;
  const quality=table(['Asset','Observed sessions','Actual range','Unverified closes','FX carry','Coverage / freshness'],(d.coverage??[]).map(r=>[
    esc(r.ticker),esc(r.observations),`${esc(r.first_date??'?')} to ${esc(r.last_date??'?')}`,esc(r.unverified_sessions),esc(r.carried_fx_observations),esc(r.freshness_status)+'; '+(r.short_window?'Short / unstable annualization':'Observed only; holiday completeness unverified')
  ]));
  const relative=table(['Bank','Matched dates','N','Bank return (%)','IHSG return (%)','Difference (pp)'],(d.benchmark??[]).map(r=>[
    esc(r.ticker),`${esc(r.start??'?')} to ${esc(r.end??'?')}`,esc(r.matched_observations),numeric(r,'asset_return_pct'),numeric(r,'benchmark_return_pct'),numeric(r,'relative_return_pp')
  ]));
  $('#content').insertAdjacentHTML('beforeend',
    panel('Evidence-driven insights',d.demo?'SYNTHETIC DEMO case study; not market findings':'Descriptive evidence for the selected filters',`<ul class="insight-list">${(d.insights??[]).map(t=>`<li>${esc(t)}</li>`).join('')}</ul>`)+
    panel('Performance: monthly & yearly','Last genuine close of consecutive calendar periods; missing prior periods return null.',`<div class="export-bar"><label>Frequency<select id="performance-frequency"><option value="monthly">Monthly</option><option value="yearly">Yearly</option></select></label>${exportLink('metrics','Metrics')}${exportLink('monthly','Monthly')}${exportLink('yearly','Yearly')}</div><div id="period-table"></div>`)+
    panel('Risk & Correlation','Pairwise common observation dates; returns use identical start/end intervals, never filled price levels.',heatmap+exportLink('correlation','Correlation')+'<p class="footnote">Dates may differ by pair; hover/focus cell information includes coverage and n. Constant/insufficient series: undefined. Correlation is not causation.</p>')+
    panel('Benchmark-relative performance','Bank return minus IHSG return on the SAME matched endpoints. Percentage-point difference, not alpha.',relative+exportLink('benchmark','Benchmark'))+
    panel('Drawdown timeline',`Own observed calendar: ${esc(d.ticker)} - negative peak-to-trough loss`, '<div class="chart"><canvas id="drawdowns"></canvas></div>'+exportLink('drawdown','Drawdown')+table(['Peak','Trough','Depth (%)','Recovered'],(d.drawdown_episodes??[]).filter(r=>r.ticker===d.ticker).map(r=>[esc(r.peak_date),esc(r.trough_date),numeric(r,'depth_pct'),esc(r.recovery_date??'Still underwater')])) )+
    panel('Data coverage & quality','No filling in risk metrics or executions. Gold sessions without verified closes cannot authorize backtests.',quality+exportLink('coverage','Coverage')));
  const selector=$<HTMLSelectElement>('#performance-frequency');selector.value=performanceFrequency;
  function periods(){
    const rows=performanceFrequency==='yearly'?d.yearly:d.monthly;
    $('#period-table').innerHTML=table(['Asset','Period','Return (%)','Observations','Last observation','Previous observation','Coverage'],(rows??[]).map(r=>[
      esc(r.ticker),esc(r.period),numeric(r,'return_pct'),esc(r.observations),esc(r.last_observed??'?'),esc(r.previous_observed??'?'),r.insufficient?'Insufficient / no prior period':r.range_incomplete?'Incomplete boundary/current period':'Full requested period; session completeness unverified'
    ]));
  }
  periods();selector.addEventListener('change',()=>{performanceFrequency=selector.value;periods();});
  line('drawdowns',(d.drawdown??[]).filter(r=>r.ticker===d.ticker).map(r=>({date:String(r.date),drawdown_pct:r.drawdown_pct as number})),['drawdown_pct'],[d.ticker+' drawdown'],'Drawdown (%)');
}
function appendStrategyResearch(d:Dashboard){
  const methodology=d.strategy_methodology??{};
  const warning=methodology.blocked_reason?String(methodology.blocked_reason):!methodology.news_sufficient?'Insufficient historically available news. No efficacy claim; current RSS does not reconstruct the past.':'Coverage passes the minimum gate; this still does not establish predictive efficacy.';
  const scenarios=table(['Fee (bps/order)','Slippage (bps/order)','Final value (IDR)','Return (%)','Trades','Total cost (IDR)'],(d.research?.scenarios??[]).map(r=>[numeric(r,'fee_bps'),numeric(r,'slippage_bps'),numeric(r,'final_value'),numeric(r,'total_return_pct'),esc(r.trades),numeric(r,'net_cost')]));
  const splits=table(['Split','Start','End','Observed sessions','Return (%)','Coverage status'],(d.research?.splits??[]).map(r=>[esc(r.split),esc(r.start??'?'),esc(r.end??'?'),esc(r.observations),numeric(r,'total_return_pct'),r.insufficient?'Insufficient price/news evidence':'Exploratory; fixed parameters']));
  $('#content').insertAdjacentHTML('afterbegin',`<div class="notice demo">${esc(warning)} Model: ${esc(d.model_version)}. Minimum ${esc(methodology.min_news_days)} distinct available-news days.</div>`);
  const risk=table(['Simulation','Return (%)','Max drawdown (%)','CAGR (%)','Volatility (%)','Sharpe','Net cost (IDR)'],Object.entries(d.summary).map(([name,r])=>[esc(name),num(r.total_return_pct),num(r.max_drawdown_pct),num(r.cagr_pct),num(r.volatility_pct),num(r.sharpe_ratio),num(r.net_cost)]));
  $('#content').insertAdjacentHTML('beforeend',panel('Simulation metrics','Same capital/instrument/dates; annualized statistics may be unstable. Open holdings marked to market.',risk)+panel('Scenario sensitivity','Same rules, fixed illustrative cost scenarios. 1 bps = 0.01%, per buy/sell order.',scenarios)+panel('Chronological research split','60% train / 20% validation / 20% test; no optimization or ML fitting.',splits+`<p class="prose">${esc(d.research?.protocol??'')}</p>`));
}
