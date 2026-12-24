from market_pipeline.application.models import (
    OffersReportOutcome,
    OffersReportResult,
)


def format_offers_report(
    result: OffersReportResult,
    run_id: int,
) -> str:
    match result.outcome:
        case OffersReportOutcome.NO_OFFERS:
            return "No offers found. Report was not created."
        case OffersReportOutcome.STORE_CATALOG_UNAVAILABLE:
            return (
                "Required marketplace information is unavailable. "
                "Report was not created.\n"
                f"Please try again later with --run-id {run_id}."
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
            return (
                "Could not retrieve offers for this run. "
                "Report was not created.\n"
                f"Please try again later with --run-id {run_id}."
            )
        case _:
            raise ValueError(
                f"unsupported offers report outcome: {result.outcome}"
            )


def format_export_failure_prompt(run_id: int) -> str:
    return (
        "Could not save the report file.\n"
        f"Save Run ID {run_id} to generate the report later with --run-id {run_id}.\n"
        "Enter a new output directory to retry now, or 'q' to quit: "
    )


def format_export_retry_failed_message(run_id: int) -> str:
    return (
        "Could not save the report file after retrying.\n"
        f"Save Run ID {run_id} to generate the report later with --run-id {run_id}."
    )
