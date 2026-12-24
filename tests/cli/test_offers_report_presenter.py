from market_pipeline.application.models import (
    OffersReportOutcome,
    OffersReportResult,
)
from market_pipeline.cli.offers_report_presenter import (
    format_export_failure_prompt,
    format_export_retry_failed_message,
    format_offers_report,
)

RUN_ID = 13


def test_offers_report_presenter_returns_report_saved_message_with_exported_offer_count(
) -> None:
    result = OffersReportResult(
        outcome=OffersReportOutcome.REPORT_SAVED,
        exported_offer_count=1,
    )

    expected_message = (
        "Report saved successfully.\n"
        "\n"
        "Exported offers: 1"
    )

    actual_message = format_offers_report(result, RUN_ID)

    assert actual_message == expected_message


def test_offers_report_presenter_returns_no_offers_message() -> None:
    result = OffersReportResult(
        outcome=OffersReportOutcome.NO_OFFERS,
        exported_offer_count=None,
    )

    expected_message = "No offers found. Report was not created."

    actual_message = format_offers_report(result, RUN_ID)

    assert actual_message == expected_message


def test_offers_report_presenter_returns_store_catalog_unavailable_message() -> None:
    result = OffersReportResult(
        outcome=OffersReportOutcome.STORE_CATALOG_UNAVAILABLE,
        exported_offer_count=None,
    )

    expected_message = (
        "Required marketplace information is unavailable. "
        "Report was not created.\n"
        f"Please try again later with --run-id {RUN_ID}."
    )

    actual_message = format_offers_report(result, RUN_ID)

    assert actual_message == expected_message


def test_offers_report_presenter_returns_run_not_found_message() -> None:
    result = OffersReportResult(
        outcome=OffersReportOutcome.RUN_NOT_FOUND,
        exported_offer_count=None,
    )

    expected_message = "No run was found for the provided ID."

    actual_message = format_offers_report(result, RUN_ID)

    assert actual_message == expected_message


def test_offers_report_presenter_returns_data_retrieval_failed_message() -> None:
    result = OffersReportResult(
        outcome=OffersReportOutcome.DATA_RETRIEVAL_FAILED,
        exported_offer_count=None,
    )

    expected_message = (
        "Could not retrieve offers for this run. "
        "Report was not created.\n"
        f"Please try again later with --run-id {RUN_ID}."
    )

    actual_message = format_offers_report(result, RUN_ID)

    assert actual_message == expected_message


def test_format_export_failure_prompt_includes_run_id_and_retry_options() -> None:
    run_id = 13
    expected_message = (
        "Could not save the report file.\n"
        f"Save Run ID {run_id} to generate the report later with --run-id {run_id}.\n"
        "Enter a new output directory to retry now, or 'q' to quit: "
    )
    actual_message = format_export_failure_prompt(run_id)

    assert actual_message == expected_message


def test_format_export_retry_failed_message_includes_run_id() -> None:
    run_id = 85
    expected_message = (
        "Could not save the report file after retrying.\n"
        f"Save Run ID {run_id} to generate the report later with --run-id {run_id}."
    )
    actual_message = format_export_retry_failed_message(run_id)

    assert actual_message == expected_message
