"""Use reachable public archives first; bounded direct Yahoo as fallback."""
import logging
from .alternative_data import alternative_prices
from .yahoo_client import download_prices as yahoo_prices

logger = logging.getLogger(__name__)


def download_prices(ticker, start, end):
    try:
        return alternative_prices(ticker, start, end)
    except Exception as exc:
        logger.warning('Sumber alternatif %s gagal (%s); mencoba Yahoo langsung', ticker, type(exc).__name__)
    frame = yahoo_prices(ticker, start, end)
    frame.attrs.update(source='Yahoo Finance', source_url='https://finance.yahoo.com/',
                       source_symbol=ticker, price_basis='adjusted_close')
    return frame
