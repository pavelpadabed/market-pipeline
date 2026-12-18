from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Never
from zoneinfo import ZoneInfo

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
from market_pipeline.application.models import (
    OffersReportExportFailure,
    OffersReportOutcome,
    OffersReportResult,
)
from market_pipeline.normalization.cheapshark_store_catalog_normalizer import (
    CheapSharkStoreCatalogNormalizer,
)
from market_pipeline.normalization.models import (
    NormalizedCheapSharkStoreCatalog,
)
from market_pipeline.persistence.queries import PipelineRunOffers, RunOffer
from market_pipeline.presentation.cheapshark_offers_presenter import (
    CheapSharkOffersPresenter,
)
from market_pipeline.presentation.models import OfferReportRow
from market_pipeline.validation.cheapshark_store_catalog_validator import (
    CheapSharkStoreCatalogValidator,
)
from market_pipeline.validation.models import CheapSharkStoreCatalogSuccess

WARSAW = ZoneInfo("Europe/Warsaw")
STARTED_AT = datetime(
    2026,
    10,
    27,
    10,
    5,
    tzinfo=WARSAW,
)
FINISHED_AT = datetime(
    2026,
    10,
    27,
    10,
    6,
    tzinfo=WARSAW,
)
EXTERNAL_PRODUCT_ID = 612
RUN_ID = 13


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


def _make_acquisition_failure() -> AcquisitionFailure:
    data = {
        "requested_url": "https://example.test/stores",
        "method": AcquisitionMethod.HTTP,
        "started_at": STARTED_AT,
        "finished_at": FINISHED_AT,
        "outcome": AcquisitionFailureOutcome.NETWORK_ERROR,
        "diagnostic_message": "HTTP connection failed",
        "final_url": None,
        "status_code": None,
        "content_type": None,
        "retry_after_seconds": None,
    }
    return AcquisitionFailure(**data)


def _make_pipeline_run_offers(offers: tuple[RunOffer, ...]) -> PipelineRunOffers:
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
        self.called_run_id: int | None = None

    def get_offers_for_run(
        self,
        run_id: int,
    ) -> PipelineRunOffers | None:
        self.called_run_id = run_id
        return self.result


class UnexpectedCallOfferQuery:
    def get_offers_for_run(
        self,
        run_id: int,
    ) -> Never:
        raise AssertionError("offer query must not be called")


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
        self.called = False

    def acquire(self) -> AcquisitionResult:
        self.called = True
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
    def __init__(self) -> None:
        self.called_report_rows: tuple[OfferReportRow, ...] | None = None
        self.called_path: Path | None = None

    def export(
        self,
        report_rows: tuple[OfferReportRow, ...],
        path: Path,
    ) -> Never:
        self.called_report_rows = report_rows
        self.called_path = path
        raise OSError("report file could not be written")


class UnexpectedCallValidator:
    def validate(self, acquisition: AcquisitionResult) -> Never:
        raise AssertionError("validator must not be called")


class UnexpectedCallNormalizer:
    def normalize(self, validation: CheapSharkStoreCatalogSuccess) -> Never:
        raise AssertionError("normalizer must not be called")


class UnexpectedCallPresenter:
    def present(
        self,
        current_offers: tuple[RunOffer, ...],
        catalog: NormalizedCheapSharkStoreCatalog,
    ) -> Never:
        raise AssertionError("presenter must not be called")


def test_generate_offers_report_returns_report_saved() -> None:
    output_dir = Path("/reports")
    run_offers = _make_pipeline_run_offers((_make_run_offer(),))
    fake_query = FakeOfferQuery(run_offers)
    expected_report_path = output_dir / (
        f"offers_game_{EXTERNAL_PRODUCT_ID}_"
        f"run_{RUN_ID}.xlsx"
    )
    expected_rows = (
        OfferReportRow(
            product_title="Batman",
            store_name="Steam",
            price=Decimal("12.99"),
            currency="USD",
            observed_at=FINISHED_AT,
        ),
    )

    content = '[{"storeID": "1", "storeName": "Steam"}]'
    acquisition_result = _make_acquisition_success(content)
    fake_acquirer = FakeStoresAcquirer(acquisition_result)

    stores_validator = CheapSharkStoreCatalogValidator()
    stores_normalizer = CheapSharkStoreCatalogNormalizer()

    presenter = CheapSharkOffersPresenter()

    fake_exporter = FakeExporter()

    report_generator = GenerateCheapSharkOffersReport(
        fake_query,
        fake_acquirer,
        stores_validator,
        stores_normalizer,
        presenter,
        fake_exporter,
    )

    result = report_generator.execute(
        RUN_ID,
        output_dir,
    )

    assert fake_query.called_run_id == RUN_ID

    assert fake_acquirer.called is True

    assert fake_exporter.called_report_rows == expected_rows
    assert fake_exporter.called_path == expected_report_path

    assert result.outcome is OffersReportOutcome.REPORT_SAVED
    assert result.exported_offer_count == len(expected_rows)


def test_generate_offers_report_returns_run_not_found() -> None:
    output_dir = Path("/reports")
    fake_query = FakeOfferQuery(None)

    unexpected_acquirer = UnexpectedCallStoresAcquirer()
    unexpected_validator = UnexpectedCallValidator()
    unexpected_normalizer = UnexpectedCallNormalizer()
    unexpected_presenter = UnexpectedCallPresenter()

    fake_exporter = FakeExporter()

    report_generator = GenerateCheapSharkOffersReport(
        fake_query,
        unexpected_acquirer,
        unexpected_validator,
        unexpected_normalizer,
        unexpected_presenter,
        fake_exporter,
    )

    result = report_generator.execute(
        RUN_ID,
        output_dir,
    )

    assert fake_query.called_run_id == RUN_ID

    assert fake_exporter.called_report_rows is None
    assert fake_exporter.called_path is None

    assert result.outcome is OffersReportOutcome.RUN_NOT_FOUND
    assert result.exported_offer_count is None


def test_generate_offers_report_returns_no_offers() -> None:
    output_dir = Path("/reports")
    run_offers = _make_pipeline_run_offers(())
    fake_query = FakeOfferQuery(run_offers)

    unexpected_acquirer = UnexpectedCallStoresAcquirer()
    unexpected_validator = UnexpectedCallValidator()
    unexpected_normalizer = UnexpectedCallNormalizer()
    unexpected_presenter = UnexpectedCallPresenter()

    fake_exporter = FakeExporter()

    report_generator = GenerateCheapSharkOffersReport(
        fake_query,
        unexpected_acquirer,
        unexpected_validator,
        unexpected_normalizer,
        unexpected_presenter,
        fake_exporter,
    )

    result = report_generator.execute(
        RUN_ID,
        output_dir,
    )

    assert fake_query.called_run_id == RUN_ID

    assert fake_exporter.called_report_rows is None
    assert fake_exporter.called_path is None

    assert result.outcome is OffersReportOutcome.NO_OFFERS
    assert result.exported_offer_count is None


def test_generate_offers_report_returns_store_catalog_unavailable_on_acquisition_failure(
) -> None:
    output_dir = Path("/reports")
    run_offers = _make_pipeline_run_offers((_make_run_offer(),))
    fake_query = FakeOfferQuery(run_offers)

    acquisition_result = _make_acquisition_failure()
    fake_acquirer = FakeStoresAcquirer(acquisition_result)

    unexpected_validator = UnexpectedCallValidator()
    unexpected_normalizer = UnexpectedCallNormalizer()
    unexpected_presenter = UnexpectedCallPresenter()

    fake_exporter = FakeExporter()

    report_generator = GenerateCheapSharkOffersReport(
        fake_query,
        fake_acquirer,
        unexpected_validator,
        unexpected_normalizer,
        unexpected_presenter,
        fake_exporter,
    )

    result = report_generator.execute(
        RUN_ID,
        output_dir,
    )

    assert fake_query.called_run_id == RUN_ID

    assert fake_acquirer.called is True

    assert fake_exporter.called_report_rows is None
    assert fake_exporter.called_path is None

    assert result.outcome is OffersReportOutcome.STORE_CATALOG_UNAVAILABLE
    assert result.exported_offer_count is None


def test_generate_offers_report_returns_store_catalog_unavailable_on_validation_failure(
) -> None:
    output_dir = Path("/reports")
    run_offers = _make_pipeline_run_offers((_make_run_offer(),))
    fake_query = FakeOfferQuery(run_offers)

    content = '[{"storeID": "1", "storeName": "   "}]'
    acquisition_result = _make_acquisition_success(content)
    fake_acquirer = FakeStoresAcquirer(acquisition_result)

    stores_validator = CheapSharkStoreCatalogValidator()
    unexpected_normalizer = UnexpectedCallNormalizer()
    unexpected_presenter = UnexpectedCallPresenter()

    fake_exporter = FakeExporter()

    report_generator = GenerateCheapSharkOffersReport(
        fake_query,
        fake_acquirer,
        stores_validator,
        unexpected_normalizer,
        unexpected_presenter,
        fake_exporter,
    )

    result = report_generator.execute(
        RUN_ID,
        output_dir,
    )

    assert fake_query.called_run_id == RUN_ID

    assert fake_acquirer.called is True

    assert fake_exporter.called_report_rows is None
    assert fake_exporter.called_path is None

    assert result.outcome is OffersReportOutcome.STORE_CATALOG_UNAVAILABLE
    assert result.exported_offer_count is None


def test_generate_offers_report_returns_store_catalog_unavailable_on_empty_catalog(
) -> None:
    output_dir = Path("/reports")
    run_offers = _make_pipeline_run_offers((_make_run_offer(),))
    fake_query = FakeOfferQuery(run_offers)

    acquisition_result = _make_acquisition_success("[]")
    fake_acquirer = FakeStoresAcquirer(acquisition_result)

    stores_validator = CheapSharkStoreCatalogValidator()
    stores_normalizer = CheapSharkStoreCatalogNormalizer()

    unexpected_presenter = UnexpectedCallPresenter()

    fake_exporter = FakeExporter()

    report_generator = GenerateCheapSharkOffersReport(
        fake_query,
        fake_acquirer,
        stores_validator,
        stores_normalizer,
        unexpected_presenter,
        fake_exporter,
    )

    result = report_generator.execute(
        RUN_ID,
        output_dir,
    )

    assert fake_query.called_run_id == RUN_ID

    assert fake_acquirer.called is True

    assert fake_exporter.called_report_rows is None
    assert fake_exporter.called_path is None

    assert result.outcome is OffersReportOutcome.STORE_CATALOG_UNAVAILABLE
    assert result.exported_offer_count is None


def test_generate_offers_report_returns_data_retrieval_failed_on_query_error() -> None:
    output_dir = Path("/reports")
    error_query = SqlAlchemyErrorOfferQuery()

    unexpected_acquirer = UnexpectedCallStoresAcquirer()
    unexpected_validator = UnexpectedCallValidator()
    unexpected_normalizer = UnexpectedCallNormalizer()
    unexpected_presenter = UnexpectedCallPresenter()

    fake_exporter = FakeExporter()

    report_generator = GenerateCheapSharkOffersReport(
        error_query,
        unexpected_acquirer,
        unexpected_validator,
        unexpected_normalizer,
        unexpected_presenter,
        fake_exporter,
    )

    result = report_generator.execute(
        RUN_ID,
        output_dir,
    )

    assert error_query.called_run_id == RUN_ID

    assert fake_exporter.called_report_rows is None
    assert fake_exporter.called_path is None

    assert result.outcome is OffersReportOutcome.DATA_RETRIEVAL_FAILED
    assert result.exported_offer_count is None


def test_generate_offers_report_returns_export_failure_on_export_error() -> None:
    output_dir = Path("/reports")
    run_offers = _make_pipeline_run_offers((_make_run_offer(),))
    fake_query = FakeOfferQuery(run_offers)
    expected_report_path = output_dir / (
        f"offers_game_{EXTERNAL_PRODUCT_ID}_"
        f"run_{RUN_ID}.xlsx"
    )
    expected_rows = (
        OfferReportRow(
            product_title="Batman",
            store_name="Steam",
            price=Decimal("12.99"),
            currency="USD",
            observed_at=FINISHED_AT,
        ),
    )

    content = '[{"storeID": "1", "storeName": "Steam"}]'
    acquisition_result = _make_acquisition_success(content)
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

    result = report_generator.execute(
        RUN_ID,
        output_dir,
    )

    assert os_error_exporter.called_report_rows == expected_rows
    assert os_error_exporter.called_path == expected_report_path

    assert isinstance(result, OffersReportExportFailure)
    assert result.report_rows == expected_rows
    assert result.attempted_path == expected_report_path


def test_retry_export_returns_report_saved() -> None:
    report_rows = (
        OfferReportRow(
            product_title="Batman",
            store_name="Steam",
            price=Decimal("12.99"),
            currency="USD",
            observed_at=FINISHED_AT,
        ),
    )
    attempted_path = Path(
        f"/reports/offers_game_{EXTERNAL_PRODUCT_ID}_run_{RUN_ID}.xlsx"
    )
    export_failure = OffersReportExportFailure(
        report_rows=report_rows,
        attempted_path=attempted_path,
    )
    new_output_dir = Path("/new-reports")
    expected_retry_path = new_output_dir / attempted_path.name

    unexpected_query = UnexpectedCallOfferQuery()
    unexpected_acquirer = UnexpectedCallStoresAcquirer()
    unexpected_validator = UnexpectedCallValidator()
    unexpected_normalizer = UnexpectedCallNormalizer()
    unexpected_presenter = UnexpectedCallPresenter()
    fake_exporter = FakeExporter()

    report_generator = GenerateCheapSharkOffersReport(
        unexpected_query,
        unexpected_acquirer,
        unexpected_validator,
        unexpected_normalizer,
        unexpected_presenter,
        fake_exporter,
    )

    result = report_generator.retry_export(
        export_failure,
        new_output_dir,
    )

    assert fake_exporter.called_report_rows == report_rows
    assert fake_exporter.called_path == expected_retry_path

    assert isinstance(result, OffersReportResult)
    assert result.outcome is OffersReportOutcome.REPORT_SAVED
    assert result.exported_offer_count == len(report_rows)


def test_retry_export_returns_export_failure_on_export_error() -> None:
    report_rows = (
        OfferReportRow(
            product_title="Batman",
            store_name="Steam",
            price=Decimal("12.99"),
            currency="USD",
            observed_at=FINISHED_AT,
        ),
    )
    attempted_path = Path(
        f"/reports/offers_game_{EXTERNAL_PRODUCT_ID}_run_{RUN_ID}.xlsx"
    )
    export_failure = OffersReportExportFailure(
        report_rows=report_rows,
        attempted_path=attempted_path,
    )
    new_output_dir = Path("/new-reports")
    expected_retry_path = new_output_dir / attempted_path.name

    unexpected_query = UnexpectedCallOfferQuery()
    unexpected_acquirer = UnexpectedCallStoresAcquirer()
    unexpected_validator = UnexpectedCallValidator()
    unexpected_normalizer = UnexpectedCallNormalizer()
    unexpected_presenter = UnexpectedCallPresenter()
    os_error_exporter = OSErrorExporter()

    report_generator = GenerateCheapSharkOffersReport(
        unexpected_query,
        unexpected_acquirer,
        unexpected_validator,
        unexpected_normalizer,
        unexpected_presenter,
        os_error_exporter,
    )

    result = report_generator.retry_export(
        export_failure,
        new_output_dir,
    )

    assert os_error_exporter.called_report_rows == report_rows
    assert os_error_exporter.called_path == expected_retry_path

    assert isinstance(result, OffersReportExportFailure)
    assert result.report_rows == report_rows
    assert result.attempted_path == expected_retry_path
