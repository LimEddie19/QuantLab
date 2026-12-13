import pandas as pd

from quantlab.data.downloader import download_stock_data
from quantlab.data.validator import validate_stock_data
from quantlab.data.storage import ParquetStorage


class DataPipeline:
    def __init__(self, storage: ParquetStorage):
        self.storage = storage

    def ingest(
        self,
        ticker: str,
        start: str,
        end: str
    ) -> pd.DataFrame:

        start_date = pd.Timestamp(start)
        end_date = pd.Timestamp(end)

        if start_date > end_date:
            raise ValueError("Start date cannot be after end date")

        stored_range = self.storage.get_date_range(ticker)

        if stored_range is None:
            self._download_and_store(
                ticker, start_date, end_date
            )

        else:
            stored_start, stored_end = stored_range

            # Download missing earlier observations.
            if start_date < stored_start:
                self._download_and_store(
                    ticker,
                    start_date,
                    min(end_date, stored_start)
                )

            # Download missing recent observations.
            if end_date > stored_end:
                self._download_and_store(
                    ticker,
                    max(start_date, stored_end),
                    end_date
                )

        return self.storage.load(ticker, start, end)

    def _download_and_store(
        self,
        ticker: str,
        start: pd.Timestamp,
        end: pd.Timestamp
    ) -> None:

        exclusive_end = end + pd.Timedelta(days=1)

        data = download_stock_data(
            ticker,
            start.strftime("%Y-%m-%d"),
            exclusive_end.strftime("%Y-%m-%d")
        )

        validate_stock_data(data)

        self.storage.update(ticker, data)
