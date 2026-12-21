"""Use reachable public archives first; bounded direct Yahoo as fallback."""
import logging
from .alternative_data import alternative_prices
from .yahoo_client import download_prices as yahoo_prices

logger = logging.getLogger(__name__)


def download_prices(ticker, start, end):
    warnings=[]
    try:
        return alternative_prices(ticker, start, end)
    except Exception as exc:
        warnings.append(f'Alternative archive unavailable ({type(exc).__name__}); direct Yahoo fallback used')
        logger.warning('Sumber alternatif %s gagal (%s); mencoba Yahoo langsung', ticker, type(exc).__name__)
    frame = yahoo_prices(ticker, start, end)
    frame.attrs.update(source='Yahoo Finance', source_url='https://finance.yahoo.com/',
                       source_symbol=ticker, price_basis='adjusted_index_close' if ticker=='^JKSE' else 'adjusted_futures_close' if ticker=='GC=F' else 'adjusted_fx_close' if ticker=='USDIDR=X' else 'adjusted_close',provider_warnings=warnings)
    return frame
