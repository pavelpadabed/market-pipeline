import logging
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from market_pipeline.acquisition.cheapshark_stores_acquirer import (
    CheapSharkStoresAcquirer,
)
from market_pipeline.acquisition.models import AcquisitionFailure
from market_pipeline.application.models import (
    OffersReportExportFailure,
    OffersReportOutcome,
    OffersReportResult,
)
from market_pipeline.export.excel_offers_exporter import (
    ExcelOffersExporter,
)
from market_pipeline.normalization.cheapshark_store_catalog_normalizer import (
    CheapSharkStoreCatalogNormalizer,
)
from market_pipeline.persistence.queries import SqlAlchemyOfferQuery
from market_pipeline.presentation.cheapshark_offers_presenter import (
    CheapSharkOffersPresenter,
)
from market_pipeline.validation.cheapshark_store_catalog_validator import (
    CheapSharkStoreCatalogValidator,
)
from market_pipeline.validation.models import CheapSharkStoreCatalogFailure

logger = logging.getLogger(__name__)


class GenerateCheapSharkOffersReport:
    def __init__(
        self,
        query: SqlAlchemyOfferQuery,
        acquirer: CheapSharkStoresAcquirer,
        validator: CheapSharkStoreCatalogValidator,
        normalizer: CheapSharkStoreCatalogNormalizer,
        presenter: CheapSharkOffersPresenter,
        exporter: ExcelOffersExporter,
    ) -> None:
        self.query = query
        self.acquirer = acquirer
        self.validator = validator
        self.normalizer = normalizer
        self.presenter = presenter
        self.exporter = exporter

    def execute(
        self,
        run_id: int,
        output_dir: Path,
    ) -> OffersReportResult | OffersReportExportFailure:
        logger.info(
            'event="offers report generation started" '
            "run_id=%s",
            run_id,
        )
        try:
            run_offers = self.query.get_offers_for_run(
                run_id,
            )
        except SQLAlchemyError as exc:
            logger.exception(
                'event="offers report data retrieval failed" '
                "run_id=%s "
                "diagnostic_message=%r",
                run_id,
                str(exc),
            )
            return OffersReportResult(
                outcome=OffersReportOutcome.DATA_RETRIEVAL_FAILED,
                exported_offer_count=None,
            )

        if run_offers is None:
            outcome = OffersReportOutcome.RUN_NOT_FOUND
            logger.info(
                'event="offers report not generated" '
                "run_id=%s "
                "outcome=%s",
                run_id,
                outcome,
            )
            return OffersReportResult(
                outcome=outcome,
                exported_offer_count=None,
            )
        offers = run_offers.offers

        if not offers:
            outcome = OffersReportOutcome.NO_OFFERS
            logger.info(
                'event="offers report not generated" '
                "run_id=%s "
                "outcome=%s",
                run_id,
                outcome,
            )
            return OffersReportResult(
                outcome=outcome,
                exported_offer_count=None,
            )

        acquisition = self.acquirer.acquire()
        if isinstance(acquisition, AcquisitionFailure):
            logger.error(
                'event="offers report store catalog acquisition failed" '
                "run_id=%s "
                "acquisition_outcome=%s "
                "diagnostic_message=%r "
                "status_code=%s "
                "retry_after_seconds=%s",
                run_id,
                acquisition.outcome,
                acquisition.diagnostic_message,
                acquisition.status_code,
                acquisition.retry_after_seconds,
            )
            return OffersReportResult(
                outcome=OffersReportOutcome.STORE_CATALOG_UNAVAILABLE,
                exported_offer_count=None,
            )

        validation = self.validator.validate(acquisition)
        if isinstance(validation, CheapSharkStoreCatalogFailure):
            logger.error(
                'event="offers report store catalog validation failed" '
                "run_id=%s "
                "diagnostic_message=%r",
                run_id,
                validation.diagnostic_message,
            )
            return OffersReportResult(
                outcome=OffersReportOutcome.STORE_CATALOG_UNAVAILABLE,
                exported_offer_count=None,
            )

        normalization = self.normalizer.normalize(validation)

        if not normalization.stores:
            logger.error(
                'event="offers report not generated: store catalog is empty" '
                "run_id=%s",
                run_id,
            )
            return OffersReportResult(
                outcome=OffersReportOutcome.STORE_CATALOG_UNAVAILABLE,
                exported_offer_count=None,
            )

        report_rows = self.presenter.present(
            offers,
            normalization,
        )

        path = output_dir / (
            f"offers_game_{run_offers.requested_external_product_id}_"
            f"run_{run_id}.xlsx"
        )

        try:
            self.exporter.export(report_rows, path)
        except OSError as exc:
            logger.exception(
                'event="offers report export failed" '
                "run_id=%s "
                "path=%s "
                "diagnostic_message=%r",
                run_id,
                path,
                str(exc),
            )
            return OffersReportExportFailure(
                report_rows=report_rows,
                attempted_path=path,
            )

        logger.info(
            'event="offers report saved" '
            "run_id=%s "
            "output_file_name=%s",
            run_id,
            path.name,
        )

        return OffersReportResult(
            outcome=OffersReportOutcome.REPORT_SAVED,
            exported_offer_count=len(report_rows),
        )

    def retry_export(
        self,
        export_failure: OffersReportExportFailure,
        new_output_dir: Path,
    ) -> OffersReportResult | OffersReportExportFailure:
        report_rows = export_failure.report_rows
        new_path = new_output_dir / export_failure.attempted_path.name
        try:
            self.exporter.export(report_rows, new_path)
        except OSError as exc:
            logger.exception(
                'event="offers report export retry failed" '
                "path=%s "
                "diagnostic_message=%r",
                new_path,
                str(exc),
            )
            return OffersReportExportFailure(
                report_rows=report_rows,
                attempted_path=new_path,
            )
        logger.info(
            'event="offers report export retry succeeded" '
            "output_file_name=%s",
            new_path.name,
        )
        return OffersReportResult(
            outcome=OffersReportOutcome.REPORT_SAVED,
            exported_offer_count=len(report_rows),
        )
