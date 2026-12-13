from unittest.mock import patch

import pandas as pd
import pytest

from quantlab.data.pipeline import DataPipeline
from quantlab.data.storage import ParquetStorage


@pytest.fixture
def sample_data():
    return pd.DataFrame(
        {
            "Open": [100.0, 102.0],
            "High": [105.0, 106.0],
            "Low": [99.0, 101.0],
            "Close": [103.0, 104.0],
            "Volume": [1000000, 1200000],
        },
        index=pd.DatetimeIndex(
            ["2025-01-02", "2025-01-03"],
            name="Date"
        )
    )

def test_initial_ingestion(tmp_path, sample_data):
    storage = ParquetStorage(tmp_path)
    pipeline = DataPipeline(storage)

    with patch(
        "quantlab.data.pipeline.download_stock_data",
        return_value=sample_data
    ) as mock_download:

        result = pipeline.ingest(
            "NVDA", "2025-01-02", "2025-01-03"
        )

        mock_download.assert_called_once_with(
            "NVDA", "2025-01-02", "2025-01-04"
        )

    assert storage.exists("NVDA")

    pd.testing.assert_frame_equal(
        result, sample_data, check_freq=False
    )

def test_ingest_cached_data(tmp_path, sample_data):
    storage = ParquetStorage(tmp_path)
    storage.save("NVDA", sample_data)

    pipeline = DataPipeline(storage)

    with patch(
        "quantlab.data.pipeline.download_stock_data"
    ) as mock_download:

        result = pipeline.ingest(
            "NVDA", "2025-01-02", "2025-01-03"
        )

        mock_download.assert_not_called()

    pd.testing.assert_frame_equal(
        result, sample_data, check_freq=False
    )

def test_incremental_ingestion(tmp_path, sample_data):
    storage = ParquetStorage(tmp_path)
    storage.save("NVDA", sample_data)

    pipeline = DataPipeline(storage)

    new_data = sample_data.iloc[-1:].copy()
    new_data.index = pd.DatetimeIndex(
        ["2025-01-06"], name="Date"
    )

    downloaded = pd.concat([
        sample_data.iloc[-1:],
        new_data
    ])

    with patch(
        "quantlab.data.pipeline.download_stock_data",
        return_value=downloaded
    ) as mock_download:

        result = pipeline.ingest(
            "NVDA", "2025-01-02", "2025-01-06"
        )

        mock_download.assert_called_once_with(
            "NVDA", "2025-01-03", "2025-01-07"
        )

    expected = pd.concat([sample_data, new_data])

    pd.testing.assert_frame_equal(
        result, expected, check_freq=False
    )

def test_ingest_invalid_data(tmp_path, sample_data):
    storage = ParquetStorage(tmp_path)
    pipeline = DataPipeline(storage)

    invalid_data = sample_data.copy()
    invalid_data["Close"] = -100.0

    with patch(
        "quantlab.data.pipeline.download_stock_data",
        return_value=invalid_data
    ):
        with pytest.raises(ValueError):
            pipeline.ingest(
                "NVDA", "2025-01-02", "2025-01-03"
            )

    assert not storage.exists("NVDA")

def test_ingest_invalid_date_range(tmp_path):
    storage = ParquetStorage(tmp_path)
    pipeline = DataPipeline(storage)

    with pytest.raises(ValueError):
        pipeline.ingest(
            "NVDA", "2025-01-03", "2025-01-02"
        )