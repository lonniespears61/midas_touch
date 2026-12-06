"""Read-only SDK bridge. No trading calls or credential persistence."""
from midas_core.webull_bulk_quotes import read_bulk_quotes
from midas_core.webull_paper import paper_request

def snapshot_reader(api_client, budget):
    from webull.data.quotes.option_market_data import OptionMarketData
    api = OptionMarketData(api_client)
    def fetch(symbols):
        return paper_request("bulk option snapshot", api.get_option_snapshot,
                             symbols, "US_OPTION")
    def read(symbols):
        return read_bulk_quotes(fetch, symbols, acquire=budget.acquire,
                                max_requests=25)
    return read
