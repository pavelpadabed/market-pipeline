from market_pipeline.application.models import (
    OffersReportOutcome,
    OffersReportResult,
)


def format_offers_report(
    result: OffersReportResult,
) -> str:
    match result.outcome:
        case OffersReportOutcome.NO_OFFERS:
            return "No offers found. Report was not created."
        case OffersReportOutcome.STORE_CATALOG_UNAVAILABLE:
            return (
                "Required marketplace information is unavailable. "
                "Report was not created. Please try again later."
            )
        case OffersReportOutcome.REPORT_SAVED:
            return (
                "Report saved successfully.\n"
                "\n"
                f"Exported offers: {result.exported_offer_count}"
            )
        case OffersReportOutcome.RUN_NOT_FOUND:
            return "No run was found for the provided ID."
        case OffersReportOutcome.DATA_RETRIEVAL_FAILED:
            return "Could not retrieve offers for this run. Report was not created."
        case _:
            raise ValueError(
                f"unsupported offers report outcome: {result.outcome}"
            )
