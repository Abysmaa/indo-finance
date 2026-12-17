"""Run with: streamlit run app.py."""
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.backtester import run_backtest
from src.dashboard_data import ASSETS, Ingestion, demo_data, load_data
from src.metrics import calculate_metrics

st.set_page_config(page_title='IndoInvest Sentinel', page_icon='◈', layout='wide')
st.markdown('''<style>
.block-container {padding-top:2rem; max-width:1440px}
[data-testid="stMetric"] {background:linear-gradient(120deg,#17283d,#142033);
 border:1px solid #294257;border-radius:16px;padding:18px}
h1 {letter-spacing:-1.5px} h3 {letter-spacing:-.4px}
[data-testid="stSidebar"] {border-right:1px solid #294257}
</style>''', unsafe_allow_html=True)


@st.cache_resource
def ingestion():
    return Ingestion()


@st.cache_data(ttl=3600)
def demo():
    return demo_data()


def plot(fig, key):
    fig.update_layout(template='plotly_dark', paper_bgcolor='rgba(0,0,0,0)',
                      plot_bgcolor='rgba(0,0,0,0)', margin=dict(l=15, r=15, t=45, b=20),
                      legend=dict(orientation='h', y=-.2), height=390)
    st.plotly_chart(fig, width='stretch', key=key)


def rupiah(value):
    return f'Rp {value:,.0f}'.replace(',', '.')


def overview(prices, risk_free):
    if prices.empty:
        st.info('Tidak ada harga pada rentang tanggal ini.')
        return
    metrics = pd.DataFrame([{'Aset': ticker, **calculate_metrics(group, risk_free)}
                            for ticker, group in prices.groupby('ticker')])
    names = {'total_return_pct': 'Total Return (%)', 'cagr_pct': 'CAGR (%)',
             'volatility_pct': 'Volatilitas (%)', 'sharpe_ratio': 'Sharpe Ratio',
             'max_drawdown_pct': 'Max Drawdown (%)'}
    st.subheader('Performa dalam satu pandangan')
    st.dataframe(metrics.rename(columns=names).set_index('Aset').style.format('{:.2f}', na_rep='—'),
                 width='stretch')
    left, right = st.columns(2)
    with left:
        valid = metrics.dropna(subset=['volatility_pct', 'cagr_pct'])
        colored = valid.dropna(subset=['sharpe_ratio'])
        fig = px.scatter(colored, x='volatility_pct', y='cagr_pct', color='sharpe_ratio',
                         text='Aset', color_continuous_scale='Teal', labels=names,
                         title='Risiko vs. imbal hasil')
        missing = valid[valid['sharpe_ratio'].isna()]
        fig.add_trace(go.Scatter(x=missing['volatility_pct'], y=missing['cagr_pct'],
                                text=missing['Aset'], mode='markers+text', name='Sharpe tidak tersedia'))
        fig.update_traces(textposition='top center', marker_size=12)
        plot(fig, 'risk_return')
    with right:
        wide = prices.pivot(index='date', columns='ticker', values='close').sort_index().ffill()
        common = wide.dropna()
        if common.empty:
            st.info('Belum ada rentang harga bersama untuk normalisasi.')
        else:
            normalized = common / common.iloc[0] * 100
            fig = px.line(normalized, title='Pertumbuhan investasi · basis 100',
                          labels={'value': 'Indeks', 'date': 'Tanggal', 'ticker': 'Aset'})
            plot(fig, 'normalized')
            st.caption(f'Awal perbandingan bersama: {common.index[0]:%d %b %Y}.')
    st.caption('Emas: IDR per troy ounce futures; IHSG: poin. Nilai harga antar-aset dibandingkan melalui indeks 100.')


def radar(prices, news):
    st.subheader('Radar berita & sentimen')
    colors = {'Positif': '#34D399', 'Netral': '#94A3B8', 'Negatif': '#FB7185'}
    if news.empty:
        st.info('Belum ada berita bertanggal pada rentang ini. Coba perluas tanggal atau perbarui berita.')
    else:
        counts = news['label'].value_counts().reindex(colors, fill_value=0).rename_axis('Sentimen').reset_index(name='Berita')
        plot(px.bar(counts, x='Sentimen', y='Berita', color='Sentimen',
                    color_discrete_map=colors, title='Distribusi sentimen'), 'distribution')
    if not prices.empty:
        fig = go.Figure(go.Scatter(x=prices['date'], y=prices['close'], name='Harga penutupan',
                                  line=dict(color='#60A5FA')))
        # Only exact trading-date matches: weekend headlines are not moved backward.
        markers = news.merge(prices[['date', 'close']], left_on='day', right_on='date')
        for label, color in colors.items():
            group = markers[markers['label'] == label]
            fig.add_trace(go.Scatter(x=group['date'], y=group['close'], mode='markers', name=label,
                                    text=group['title'], hovertemplate='%{text}<br>%{y:,.2f}<extra></extra>',
                                    marker=dict(color=color, size=9)))
        fig.update_layout(title='Harga & berita pada tanggal perdagangan')
        plot(fig, 'news_price')
        st.caption('Marker hanya ditampilkan untuk berita yang tanggalnya memiliki harga. Semua berita tetap ada di tabel.')
    if not news.empty:
        table = news.sort_values('published_at', ascending=False)[['published_at', 'title', 'source', 'label', 'score', 'url']].copy()
        table['published_at'] = table['published_at'].dt.tz_convert('Asia/Jakarta').dt.strftime('%d %b %Y %H:%M WIB')
        st.dataframe(table, hide_index=True, width='stretch',
                     column_config={'url': st.column_config.LinkColumn('Sumber', display_text='Baca berita'),
                                    'published_at': 'Tanggal', 'title': 'Judul', 'label': 'Sentimen',
                                    'score': st.column_config.NumberColumn('Skor', format='%.2f')})


def simulation(prices, news):
    st.subheader('Uji strategi, pahami hasilnya')
    a, b, c = st.columns(3)
    sma = a.slider('Periode SMA (sesi)', 2, 100, 20)
    threshold = b.slider('Ambang sentimen (±)', 0.0, 1.0, 0.1, 0.05)
    window = c.slider('Rolling sentimen (hari)', 1, 30, 7)
    if prices.empty:
        st.info('Harga belum tersedia untuk simulasi pada rentang ini.')
        return
    period_news = news[news['day'].between(prices['date'].min(), prices['date'].max())]
    if period_news.empty:
        st.info('Tidak ada berita pada rentang harga ini. Hari tanpa berita bernilai netral; berita sebelum awal periode hanya berkontribusi pada rolling window awal.')
    else:
        st.caption(f'Cakupan berita aset: {period_news["day"].min():%d %b %Y} – {period_news["day"].max():%d %b %Y}. Hari tanpa berita bernilai netral.')
    result = run_backtest(prices, news, sma_period=sma, sentiment_window=window,
                          buy_threshold=threshold, sell_threshold=-threshold)
    baseline, strategy = result['summary']['buy_and_hold'], result['summary']['strategy']
    a, b, c = st.columns(3)
    a.metric('Modal akhir · Buy & Hold', rupiah(baseline['final_value']), f'{baseline["total_return_pct"]:.2f}%')
    b.metric('Modal akhir · Strategi', rupiah(strategy['final_value']), f'{strategy["total_return_pct"]:.2f}%')
    difference = strategy['final_value'] - baseline['final_value']
    c.metric('Selisih terhadap Buy & Hold', rupiah(difference), f'{strategy["trades"]} transaksi strategi', delta_color='off')
    curve = result['curve'][['buy_and_hold', 'strategy']].rename(columns={'buy_and_hold': 'Buy & Hold', 'strategy': 'Sentimen + SMA'})
    plot(px.line(curve, title='Perjalanan modal awal Rp 10.000.000',
                 labels={'value': 'Nilai portofolio (Rp)', 'index': 'Tanggal', 'variable': 'Strategi'}), 'backtest')
    st.caption(f'Transaksi Buy & Hold: {baseline["trades"]}. Sinyal dieksekusi pada penutupan sesi berikutnya; biaya transaksi belum diperhitungkan.')
    with st.expander('Lihat riwayat transaksi'):
        st.dataframe(result['trades'], hide_index=True, width='stretch')


def methodology():
    st.subheader('Metodologi & batasan')
    st.markdown('''
**Total Return** = (harga akhir / harga awal − 1) × 100%.

**CAGR** = ((harga akhir / harga awal)^(365,25 / durasi hari) − 1) × 100%.

**Volatilitas tahunan** = standar deviasi sampel return harian × √252.
**Sharpe Ratio** = (CAGR − risk-free rate) / volatilitas, dalam satuan desimal.
**Maximum Drawdown** = minimum(harga / puncak berjalan − 1), ditampilkan negatif.
Metrik yang belum dapat dihitung ditampilkan sebagai tanda —.

**Sentimen** menggunakan lexicon finansial Indonesia dan negasi sederhana.
Skor −1 sampai +1; label positif untuk skor > 0, negatif untuk < 0, dan netral
untuk nol. Berita dikelompokkan per tanggal WIB, dirata-ratakan per hari lalu
rolling mean kalender. Hari tanpa berita bernilai nol.

**Strategi** membeli jika rolling sentimen > ambang dan close > SMA; menjual
jika sentimen < −ambang atau close < SMA. SMA menunggu window penuh. Sinyal
hari ini dieksekusi pada penutupan sesi berikutnya. Modal awal Rp10 juta,
unit pecahan, tanpa biaya/slippage/bunga kas, tanpa likuidasi paksa di akhir.
Setiap beli atau jual dihitung satu transaksi.

**Sumber & keterbatasan.** Harga adjusted close dari Yahoo Finance; hari libur
diselaraskan dengan forward-fill. GC=F adalah futures emas, dikonversi memakai
USDIDR=X ke IDR/troy ounce, bukan harga Antam per gram. IHSG adalah indeks.
RSS Google News hanya menyediakan berita yang berhasil dikumpulkan; cakupannya
belum tentu sepanjang riwayat harga. Tanggal publikasi tidak selalu sama dengan
waktu berita pertama tersedia. Backtest ini belum membuktikan performa riil.
Data demo bersifat sintetis dan tidak disimpan sebagai data pasar.
''')
    st.warning('Dibuat untuk edukasi dan portofolio analisis data, bukan saran keuangan profesional.')


def main():
    st.title('◈ IndoInvest Sentinel')
    st.caption('INDONESIA INVESTMENT INTELLIGENCE · Bandingkan aset. Baca sentimen. Uji strategi.')
    try:
        stored_prices, stored_news = load_data()
    except Exception as exc:
        st.error(f'Data lokal tidak dapat dibaca: {exc}')
        return
    service = ingestion()
    if 'startup_requested' not in st.session_state:
        status = service.status()
        service.start(prices=stored_prices.empty and 'Harga' not in status,
                      news=stored_news.empty and 'Berita' not in status)
        st.session_state.startup_requested = True
    with st.sidebar:
        st.header('Ruang kendali')
        mode = st.radio('Sumber data', ['Data pasar', 'Demo'])
        if st.button('↻ Perbarui data pasar', width='stretch'):
            service.start()
        ticker = st.selectbox('Aset utama', list(ASSETS), format_func=lambda t: f'{t} · {ASSETS[t]}')
        risk_free = st.slider('Risk-free rate (% / tahun)', 0.0, 15.0, 6.0, .25) / 100
        today = pd.Timestamp.today().normalize()
        selected_dates = st.date_input('Rentang tanggal', value=((today - pd.DateOffset(years=3)).date(), today.date()),
                                       max_value=today.date())
        st.caption('Filter tanggal berlaku pada semua tab. Overview menampilkan kelima aset; radar dan simulasi memakai aset utama.')

    @st.fragment(run_every='5s')
    def dashboard():
        # Fragment polls SQLite without refetching remote sources or resetting filters.
        try:
            prices, news = load_data()
        except Exception as exc:
            st.error(f'Gagal membaca data: {exc}')
            return
        for kind, state in service.status().items():
            if state['running']:
                st.info(f'{kind}: sedang diperbarui di latar belakang. Dashboard tetap dapat digunakan.')
            elif state.get('errors'):
                st.warning(f'{kind}: sebagian data belum berhasil diperbarui. Cache yang tersedia tetap digunakan.')
                with st.expander(f'Detail kegagalan {kind.lower()}'):
                    st.json(state['errors'])
        use_demo = mode == 'Demo' or prices.empty
        if use_demo:
            prices, news = demo()
            st.warning('MODE DEMO · Seluruh harga dan berita di bawah adalah simulasi, bukan data pasar.'
                       + (' Data pasar akan tampil otomatis ketika harga berhasil diunduh.' if mode == 'Data pasar' else ''))
        else:
            st.caption(f'DATA PASAR · Harga terakhir: {prices["date"].max():%d %b %Y} · Cache lokal')
            missing = set(ASSETS) - set(prices['ticker'])
            if missing:
                st.warning('Harga belum tersedia untuk: ' + ', '.join(sorted(missing)))
        if len(selected_dates) != 2:
            st.info('Pilih tanggal awal dan akhir untuk menampilkan analisis.')
            return
        start, end = map(pd.Timestamp, selected_dates)
        filtered_prices = prices[prices['date'].between(start, end)]
        filtered_news = news[news['day'].between(start, end)]
        asset_prices = filtered_prices[filtered_prices['ticker'] == ticker]
        asset_news = filtered_news[filtered_news['ticker'] == ticker]
        a, b, c = st.columns(3)
        a.metric('Aset dalam perbandingan', filtered_prices['ticker'].nunique())
        b.metric('Berita pada periode', len(filtered_news))
        c.metric('Aset utama', ticker)
        tabs = st.tabs(['Perbandingan Investasi', 'Radar Berita & Sentimen', 'Simulasi Strategi', 'Metodologi & Disclaimer'])
        with tabs[0]:
            overview(filtered_prices, risk_free)
        with tabs[1]:
            radar(asset_prices, asset_news)
        with tabs[2]:
            # Include news before start for the rolling window, never future news.
            history = news[(news['ticker'] == ticker) & (news['day'] <= end)]
            simulation(asset_prices, history)
        with tabs[3]:
            methodology()
    dashboard()


if __name__ == '__main__':
    main()
