import logging
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Never
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.exc import SQLAlchemyError

from market_pipeline.acquisition.models import (
    AcquisitionFailure,
    AcquisitionFailureOutcome,
    AcquisitionMethod,
    AcquisitionResult,
    AcquisitionSuccess,
)
from market_pipeline.application.offers_report import (
    GenerateCheapSharkOffersReport,
)
from market_pipeline.application.models import OffersReportExportFailure
from market_pipeline.normalization.cheapshark_store_catalog_normalizer import (
    CheapSharkStoreCatalogNormalizer,
)
from market_pipeline.persistence.queries import PipelineRunOffers, RunOffer
from market_pipeline.presentation.cheapshark_offers_presenter import (
    CheapSharkOffersPresenter,
)
from market_pipeline.presentation.models import OfferReportRow
from market_pipeline.validation.cheapshark_store_catalog_validator import (
    CheapSharkStoreCatalogValidator,
)

WARSAW = ZoneInfo("Europe/Warsaw")
STARTED_AT = datetime(
    2026,
    11,
    5,
    10,
    4,
    tzinfo=WARSAW,
)
FINISHED_AT = datetime(
    2026,
    11,
    5,
    10,
    5,
    tzinfo=WARSAW,
)
EXTERNAL_PRODUCT_ID = 612
RUN_ID = 13
OUTPUT_DIR = Path("/reports")
LOGGER_NAME = "market_pipeline.application.offers_report"


def _make_acquisition_success(content: str) -> AcquisitionSuccess:
    data = {
        "requested_url": "https://example.test/stores",
        "method": AcquisitionMethod.HTTP,
        "started_at": STARTED_AT,
        "finished_at": FINISHED_AT,
        "final_url": "https://example.test/stores",
        "status_code": 200,
        "content_type": "application/json",
        "content": content,
    }
    return AcquisitionSuccess(**data)


def _make_pipeline_run_offers(
    offers: tuple[RunOffer, ...],
) -> PipelineRunOffers:
    return PipelineRunOffers(
        requested_external_product_id=EXTERNAL_PRODUCT_ID,
        offers=offers,
    )


def _make_run_offer() -> RunOffer:
    return RunOffer(
        product_title="Batman",
        source_seller_id="1",
        observed_at=FINISHED_AT,
        price=Decimal("12.99"),
        currency="USD",
    )


class FakeOfferQuery:
    def __init__(self, result: PipelineRunOffers | None) -> None:
        self.result = result

    def get_offers_for_run(
        self,
        run_id: int,
    ) -> PipelineRunOffers | None:
        return self.result


class SqlAlchemyErrorOfferQuery:
    def __init__(self) -> None:
        self.called_run_id: int | None = None

    def get_offers_for_run(
        self,
        run_id: int,
    ) -> Never:
        self.called_run_id = run_id
        raise SQLAlchemyError("database unavailable")


class FakeStoresAcquirer:
    def __init__(self, result: AcquisitionResult) -> None:
        self.result = result

    def acquire(self) -> AcquisitionResult:
        return self.result


class UnexpectedCallStoresAcquirer:
    def acquire(self) -> Never:
        raise AssertionError("stores acquirer must not be called")


class FakeExporter:
    def __init__(self) -> None:
        self.called_report_rows: tuple[OfferReportRow, ...] | None = None
        self.called_path: Path | None = None

    def export(
        self,
        report_rows: tuple[OfferReportRow, ...],
        path: Path,
    ) -> None:
        self.called_report_rows = report_rows
        self.called_path = path


class OSErrorExporter:
    def export(
        self,
        report_rows: tuple[OfferReportRow, ...],
        path: Path,
    ) -> Never:
        raise OSError("report file could not be written")


def _make_report_generator(
    run_offers: PipelineRunOffers | None,
    acquisition_result: AcquisitionResult,
) -> GenerateCheapSharkOffersReport:
    fake_query = FakeOfferQuery(run_offers)
    fake_acquirer = FakeStoresAcquirer(acquisition_result)
    stores_validator = CheapSharkStoreCatalogValidator()
    stores_normalizer = CheapSharkStoreCatalogNormalizer()
    presenter = CheapSharkOffersPresenter()
    fake_exporter = FakeExporter()

    return GenerateCheapSharkOffersReport(
        fake_query,
        fake_acquirer,
        stores_validator,
        stores_normalizer,
        presenter,
        fake_exporter,
    )


def test_offers_report_logs_report_saved(
    caplog: pytest.LogCaptureFixture,
) -> None:
    run_offers = _make_pipeline_run_offers((_make_run_offer(),))
    content = '[{"storeID": "1", "storeName": "Steam"}]'
    acquisition_result = _make_acquisition_success(content)
    report_generator = _make_report_generator(
        run_offers,
        acquisition_result,
    )

    with caplog.at_level(
        logging.INFO,
        logger="market_pipeline.application.offers_report",
    ):
        report_generator.execute(
            RUN_ID,
            OUTPUT_DIR,
        )

    records = [
        record
        for record in caplog.records
        if record.name == "market_pipeline.application.offers_report"
    ]

    assert len(records) == 2
    started, saved = records
    assert started.levelname == "INFO"
    assert started.getMessage() == (
        'event="offers report generation started" '
        f"run_id={RUN_ID}"
    )
    assert saved.levelname == "INFO"
    assert saved.getMessage() == (
        'event="offers report saved" '
        f"run_id={RUN_ID} "
        f"output_file_name=offers_game_{EXTERNAL_PRODUCT_ID}_run_{RUN_ID}.xlsx"
    )


def test_offers_report_logs_no_offers(
    caplog: pytest.LogCaptureFixture,
) -> None:
    run_offers = _make_pipeline_run_offers(())
    content = '[{"storeID": "1", "storeName": "Steam"}]'
    acquisition_result = _make_acquisition_success(content)
    report_generator = _make_report_generator(
        run_offers,
        acquisition_result,
    )

    with caplog.at_level(
        logging.INFO,
        logger="market_pipeline.application.offers_report",
    ):
        report_generator.execute(
            RUN_ID,
            OUTPUT_DIR,
        )

    records = [
        record
        for record in caplog.records
        if record.name == "market_pipeline.application.offers_report"
    ]

    assert len(records) == 2
    started, not_generated = records
    assert started.levelname == "INFO"
    assert started.getMessage() == (
        'event="offers report generation started" '
        f"run_id={RUN_ID}"
    )
    assert not_generated.levelname == "INFO"
    assert not_generated.getMessage() == (
        'event="offers report not generated" '
        f"run_id={RUN_ID} "
        "outcome=no_offers"
    )


def test_offers_report_logs_run_not_found(
    caplog: pytest.LogCaptureFixture,
) -> None:
    content = '[{"storeID": "1", "storeName": "Steam"}]'
    acquisition_result = _make_acquisition_success(content)
    report_generator = _make_report_generator(
        None,
        acquisition_result,
    )

    with caplog.at_level(
        logging.INFO,
        logger="market_pipeline.application.offers_report",
    ):
        report_generator.execute(
            RUN_ID,
            OUTPUT_DIR,
        )

    records = [
        record
        for record in caplog.records
        if record.name == "market_pipeline.application.offers_report"
    ]

    assert len(records) == 2
    started, not_generated = records
    assert started.levelname == "INFO"
    assert started.getMessage() == (
        'event="offers report generation started" '
        f"run_id={RUN_ID}"
    )
    assert not_generated.levelname == "INFO"
    assert not_generated.getMessage() == (
        'event="offers report not generated" '
        f"run_id={RUN_ID} "
        "outcome=run_not_found"
    )


def test_offers_report_logs_acquisition_failure_as_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    run_offers = _make_pipeline_run_offers((_make_run_offer(),))
    acquisition_failure = AcquisitionFailure(
        requested_url="https://example.test/stores",
        method=AcquisitionMethod.HTTP,
        started_at=STARTED_AT,
        finished_at=FINISHED_AT,
        outcome=AcquisitionFailureOutcome.HTTP_ERROR,
        diagnostic_message="HTTP request returned status 429",
        final_url=None,
        status_code=429,
        content_type=None,
        retry_after_seconds=60,
    )
    report_generator = _make_report_generator(
        run_offers,
        acquisition_failure,
    )

    with caplog.at_level(
        logging.ERROR,
        logger="market_pipeline.application.offers_report",
    ):
        report_generator.execute(
            RUN_ID,
            OUTPUT_DIR,
        )

    records = [
        record
        for record in caplog.records
        if record.name == "market_pipeline.application.offers_report"
    ]

    assert len(records) == 1
    acquisition, = records
    assert acquisition.levelname == "ERROR"
    assert acquisition.getMessage() == (
        'event="offers report store catalog acquisition failed" '
        f"run_id={RUN_ID} "
        "acquisition_outcome=http_error "
        "diagnostic_message='HTTP request returned status 429' "
        "status_code=429 "
        "retry_after_seconds=60"
    )


def test_offers_report_logs_validation_failure_as_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    run_offers = _make_pipeline_run_offers((_make_run_offer(),))
    content = '[{"storeID": "1", "storeName": "   "}]'
    acquisition_result = _make_acquisition_success(content)
    report_generator = _make_report_generator(
        run_offers,
        acquisition_result,
    )

    with caplog.at_level(
        logging.ERROR,
        logger="market_pipeline.application.offers_report",
    ):
        report_generator.execute(
            RUN_ID,
            OUTPUT_DIR,
        )

    records = [
        record
        for record in caplog.records
        if record.name == "market_pipeline.application.offers_report"
    ]

    assert len(records) == 1
    validation, = records
    assert validation.levelname == "ERROR"
    assert validation.getMessage() == (
        'event="offers report store catalog validation failed" '
        f"run_id={RUN_ID} "
        "diagnostic_message="
        "'0.storeName: Value error, store_name must not be blank'"
    )


def test_offers_report_logs_empty_store_catalog_as_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    run_offers = _make_pipeline_run_offers((_make_run_offer(),))
    acquisition_result = _make_acquisition_success("[]")
    report_generator = _make_report_generator(
        run_offers,
        acquisition_result,
    )

    with caplog.at_level(
        logging.ERROR,
        logger="market_pipeline.application.offers_report",
    ):
        report_generator.execute(
            RUN_ID,
            OUTPUT_DIR,
        )

    records = [
        record
        for record in caplog.records
        if record.name == "market_pipeline.application.offers_report"
    ]

    assert len(records) == 1
    empty_catalog, = records
    assert empty_catalog.levelname == "ERROR"
    assert empty_catalog.getMessage() == (
        'event="offers report not generated: store catalog is empty" '
        f"run_id={RUN_ID}"
    )


def test_offers_report_logs_data_retrieval_failed_as_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    error_query = SqlAlchemyErrorOfferQuery()
    unexpected_acquirer = UnexpectedCallStoresAcquirer()
    stores_validator = CheapSharkStoreCatalogValidator()
    stores_normalizer = CheapSharkStoreCatalogNormalizer()
    presenter = CheapSharkOffersPresenter()
    fake_exporter = FakeExporter()

    report_generator = GenerateCheapSharkOffersReport(
        error_query,
        unexpected_acquirer,
        stores_validator,
        stores_normalizer,
        presenter,
        fake_exporter,
    )

    with caplog.at_level(
        logging.ERROR,
        logger="market_pipeline.application.offers_report",
    ):
        report_generator.execute(
            RUN_ID,
            OUTPUT_DIR,
        )

    records = [
        record
        for record in caplog.records
        if record.name == "market_pipeline.application.offers_report"
    ]

    assert len(records) == 1
    error_record, = records
    assert error_record.levelname == "ERROR"
    assert error_record.getMessage() == (
        'event="offers report data retrieval failed" '
        f"run_id={RUN_ID} "
        "diagnostic_message='database unavailable'"
    )
    assert error_record.exc_info is not None
    exc_type, value, traceback = error_record.exc_info
    assert exc_type is SQLAlchemyError
    assert str(value) == "database unavailable"
    assert traceback is not None


def test_offers_report_logs_offers_export_failure_as_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    run_offers = _make_pipeline_run_offers((_make_run_offer(),))
    content = '[{"storeID": "1", "storeName": "Steam"}]'
    acquisition_result = _make_acquisition_success(content)
    expected_path = (
        f"{OUTPUT_DIR}/offers_game_{EXTERNAL_PRODUCT_ID}_"
        f"run_{RUN_ID}.xlsx"
    )

    fake_query = FakeOfferQuery(run_offers)
    fake_acquirer = FakeStoresAcquirer(acquisition_result)
    stores_validator = CheapSharkStoreCatalogValidator()
    stores_normalizer = CheapSharkStoreCatalogNormalizer()
    presenter = CheapSharkOffersPresenter()

    os_error_exporter = OSErrorExporter()

    report_generator = GenerateCheapSharkOffersReport(
        fake_query,
        fake_acquirer,
        stores_validator,
        stores_normalizer,
        presenter,
        os_error_exporter,
    )

    with caplog.at_level(
        logging.ERROR,
        logger="market_pipeline.application.offers_report",
    ):
        report_generator.execute(
            RUN_ID,
            OUTPUT_DIR,
        )

    records = [
        record
        for record in caplog.records
        if record.name == "market_pipeline.application.offers_report"
    ]

    assert len(records) == 1
    error_record, = records
    assert error_record.levelname == "ERROR"
    assert error_record.getMessage() == (
        'event="offers report export failed" '
        f"run_id={RUN_ID} "
        f"path={expected_path} "
        "diagnostic_message='report file could not be written'"
    )
    assert error_record.exc_info is not None
    record_type, record_value, record_traceback = error_record.exc_info
    assert record_type is OSError
    assert str(record_value) == "report file could not be written"
    assert record_traceback is not None


def test_offers_report_logs_offers_retry_export_failure_as_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    report_rows = OfferReportRow(
        product_title="Skyrim",
        store_name="Steam",
        price=Decimal("13.13"),
        currency="USD",
        observed_at=FINISHED_AT,
    )
    attempted_path = Path(
        f"{OUTPUT_DIR}/offers_game_{EXTERNAL_PRODUCT_ID}_"
        f"run_{RUN_ID}.xlsx"
    )
    new_output_dir = Path("/new_reports")
    expected_path = new_output_dir / attempted_path.name

    export_failure = OffersReportExportFailure(
        report_rows=(report_rows,),
        attempted_path=attempted_path,
    )

    query = SqlAlchemyErrorOfferQuery()
    acquirer = UnexpectedCallStoresAcquirer()
    validator = CheapSharkStoreCatalogValidator()
    normalizer = CheapSharkStoreCatalogNormalizer()
    presenter = CheapSharkOffersPresenter()
    os_error_exporter = OSErrorExporter()

    report_generator = GenerateCheapSharkOffersReport(
        query,
        acquirer,
        validator,
        normalizer,
        presenter,
        os_error_exporter,
    )

    with caplog.at_level(
        logging.ERROR,
        logger=LOGGER_NAME,
    ):
        report_generator.retry_export(
            export_failure,
            new_output_dir,
        )

    records = [
        record
        for record in caplog.records
        if record.name == LOGGER_NAME
    ]

    assert len(records) == 1
    error_record, = records
    assert error_record.levelname == "ERROR"
    assert error_record.getMessage() == (
        'event="offers report export retry failed" '
        f"path={expected_path} "
        "diagnostic_message='report file could not be written'"
    )
    assert error_record.exc_info is not None
    record_type, record_value, record_traceback = error_record.exc_info
    assert record_type is OSError
    assert str(record_value) == "report file could not be written"
    assert record_traceback is not None


def test_offers_report_logs_successful_export_retry_as_info(
    caplog: pytest.LogCaptureFixture,
) -> None:
    report_row = OfferReportRow(
        product_title="Skyrim",
        store_name="Steam",
        price=Decimal("13.13"),
        currency="USD",
        observed_at=FINISHED_AT,
    )
    attempted_path = Path(
        f"{OUTPUT_DIR}/offers_game_{EXTERNAL_PRODUCT_ID}_"
        f"run_{RUN_ID}.xlsx"
    )
    new_output_dir = Path("/new_reports")
    expected_path = new_output_dir / attempted_path.name

    export_failure = OffersReportExportFailure(
        report_rows=(report_row,),
        attempted_path=attempted_path,
    )

    query = SqlAlchemyErrorOfferQuery()
    acquirer = UnexpectedCallStoresAcquirer()
    validator = CheapSharkStoreCatalogValidator()
    normalizer = CheapSharkStoreCatalogNormalizer()
    presenter = CheapSharkOffersPresenter()
    fake_exporter = FakeExporter()

    report_generator = GenerateCheapSharkOffersReport(
        query,
        acquirer,
        validator,
        normalizer,
        presenter,
        fake_exporter,
    )

    with caplog.at_level(
        logging.INFO,
        logger=LOGGER_NAME,
    ):
        report_generator.retry_export(
            export_failure,
            new_output_dir,
        )
    records = [
        record
        for record in caplog.records
        if record.name == LOGGER_NAME
    ]

    assert len(records) == 1
    info_record, = records
    assert info_record.levelname == "INFO"
    assert info_record.getMessage() == (
        'event="offers report export retry succeeded" '
        f"output_file_name={expected_path.name}"
    )
    assert info_record.exc_info is None
