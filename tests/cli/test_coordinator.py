from pathlib import Path
from typing import Never

import pytest

from market_pipeline.application.models import (
    GameSearchCandidate,
    GameSearchFailure,
    GameSearchFailureOutcome,
    GameSearchResult,
    GameSearchSuccess,
    OffersReportOutcome,
    OffersReportResult,
    RunPipelineOutcome,
    RunPipelineResult,
)
from market_pipeline.cli.coordinator import CliCoordinator


QUERY_ARGS = ["--query", "The Witcher 3"]
VALID_QUERY = "The Witcher 3"
RUN_ID_ARGS = ["--run-id", "13"]
OUTPUT_DIR = Path("/reports")


class FakeSearchGames:
    def __init__(self, result: GameSearchResult) -> None:
        self.result = result

    def search(self, query: str) -> GameSearchResult:
        self.called_query = query
        return self.result


class UnexpectedCallSearchGames:
    def search(self, query: str) -> Never:
        raise AssertionError("search games must not be called")


class FakeRunPipeline:
    def __init__(self, result: RunPipelineResult) -> None:
        self.result = result
        self.called_game_id: int | None = None

    def execute(self, game_id: int) -> RunPipelineResult:
        self.called_game_id = game_id
        return self.result


class UnexpectedCallRunPipeline:
    def execute(self, game_id: int) -> Never:
        raise AssertionError("run pipeline must not be called")


class FakeOffersReportGenerator:
    def __init__(self, result: OffersReportResult) -> None:
        self.result = result
        self.called_run_id: int | None = None
        self.called_path: Path | None = None

    def execute(
        self,
        run_id: int,
        path: Path,
    ) -> OffersReportResult:
        self.called_run_id = run_id
        self.called_path = path
        return self.result


class UnexpectedCallOffersReportGenerator:
    def execute(
        self,
        external_product_id: int,
        path: Path,
    ) -> Never:
        raise AssertionError("offers report generator must not be called")


def _make_game_search_success(
    **overrides: tuple[GameSearchCandidate, ...],
) -> GameSearchSuccess:
    data = {
        "candidates": (
            GameSearchCandidate(
                game_id=13,
                title="The Witcher 3: Wild Hunt",
            ),
            GameSearchCandidate(
                game_id=42,
                title="The Witcher 3: Wild Hunt - Remastered",
            ),
        ),
    }
    data.update(overrides)
    return GameSearchSuccess(**data)


def _make_report_saved_result() -> OffersReportResult:
    return OffersReportResult(
        outcome=OffersReportOutcome.REPORT_SAVED,
        exported_offer_count=1,
    )


def _make_run_pipeline_failure_result(
    outcome: RunPipelineOutcome,
    retry_after_seconds: int | None = None,
) -> RunPipelineResult:
    return RunPipelineResult(
        run_id=42,
        outcome=outcome,
        retry_after_seconds=retry_after_seconds,
        source_record_count=None,
        saved_observation_count=None,
        rejected_record_count=None,
    )


def fake_selection_input(_prompt: str) -> str:
    return "2"


def test_select_game_returns_selected_game_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    game_search_result = _make_game_search_success()

    fake_search = FakeSearchGames(game_search_result)

    monkeypatch.setattr("builtins.input", fake_selection_input)

    coordinator = CliCoordinator(
        fake_search,
        UnexpectedCallRunPipeline(),
        UnexpectedCallOffersReportGenerator(),
    )

    result = coordinator.select_game(VALID_QUERY)

    assert result == 42
    assert fake_search.called_query == "The Witcher 3"


def test_run_searches_with_normalized_query() -> None:
    game_search_failure = GameSearchFailure(
        outcome=GameSearchFailureOutcome.CONNECTION_FAILED,
    )
    fake_search = FakeSearchGames(game_search_failure)
    coordinator = CliCoordinator(
        fake_search,
        UnexpectedCallRunPipeline(),
        UnexpectedCallOffersReportGenerator(),
    )

    coordinator.run(["--query", " The Witcher 3 "])

    assert fake_search.called_query == "The Witcher 3"


def test_run_displays_search_failure_message_without_executing_pipeline(
    capsys: pytest.CaptureFixture[str],
) -> None:
    game_search_failure = GameSearchFailure(
        outcome=GameSearchFailureOutcome.CONNECTION_FAILED,
    )

    fake_search = FakeSearchGames(game_search_failure)

    run_pipeline = UnexpectedCallRunPipeline()

    coordinator = CliCoordinator(
        fake_search,
        run_pipeline,
        UnexpectedCallOffersReportGenerator(),
    )

    coordinator.run(QUERY_ARGS)

    expected_message = (
        "Could not connect to the game search service. "
        "Check your internet connection and try again."
    )
    expected_output = f"{expected_message}\n"

    captured = capsys.readouterr()

    assert captured.out == expected_output


def test_run_displays_no_games_message_without_executing_pipeline(
    capsys: pytest.CaptureFixture[str],
) -> None:
    search_result = _make_game_search_success(
        candidates=(),
    )

    fake_search = FakeSearchGames(search_result)

    run_pipeline = UnexpectedCallRunPipeline()

    coordinator = CliCoordinator(
        fake_search,
        run_pipeline,
        UnexpectedCallOffersReportGenerator(),
    )

    coordinator.run(QUERY_ARGS)

    expected_message = "No games found for your query."

    expected_output = f"{expected_message}\n"

    captured = capsys.readouterr()

    assert captured.out == expected_output


@pytest.mark.parametrize(
    "raw_input",
    ["q", " Q "],
)
def test_run_does_not_execute_pipeline_when_user_quits(
    monkeypatch: pytest.MonkeyPatch,
    raw_input: str,
) -> None:
    search_result = _make_game_search_success()

    fake_search = FakeSearchGames(search_result)

    def fake_quit_input(_prompt: str) -> str:
        return raw_input

    monkeypatch.setattr("builtins.input", fake_quit_input)

    coordinator = CliCoordinator(
        fake_search,
        UnexpectedCallRunPipeline(),
        UnexpectedCallOffersReportGenerator(),
    )

    coordinator.run(QUERY_ARGS)


@pytest.mark.parametrize(
    "invalid_input",
    ["abc", "1.5", "   "],
)
def test_select_game_retries_after_non_integer_input(
    monkeypatch: pytest.MonkeyPatch,
    invalid_input: str,
) -> None:
    search_result = _make_game_search_success()

    fake_search = FakeSearchGames(search_result)

    responses = iter([invalid_input, "2"])
    received_prompts: list[str] = []

    def fake_input(prompt: str) -> str:
        received_prompts.append(prompt)
        return next(responses)

    monkeypatch.setattr("builtins.input", fake_input)

    coordinator = CliCoordinator(
        fake_search,
        UnexpectedCallRunPipeline(),
        UnexpectedCallOffersReportGenerator(),
    )

    result = coordinator.select_game(VALID_QUERY)

    expected_retry_prompt = (
        "Invalid selection. Enter a listed game number or 'q' to quit: "
    )

    assert result == 42
    assert received_prompts[1] == expected_retry_prompt


@pytest.mark.parametrize(
    "out_of_range_input",
    ["0", "-1", "3"],
)
def test_select_game_retries_after_out_of_range_selection(
    monkeypatch: pytest.MonkeyPatch,
    out_of_range_input: str,
) -> None:
    search_result = _make_game_search_success()

    fake_search = FakeSearchGames(search_result)

    responses = iter([out_of_range_input, "2"])
    received_prompts: list[str] = []

    def fake_input(prompt: str) -> str:
        received_prompts.append(prompt)
        return next(responses)

    monkeypatch.setattr("builtins.input", fake_input)

    coordinator = CliCoordinator(
        fake_search,
        UnexpectedCallRunPipeline(),
        UnexpectedCallOffersReportGenerator(),
    )

    result = coordinator.select_game(VALID_QUERY)

    expected_retry_prompt = (
        "Invalid selection. Enter a listed game number or 'q' to quit: "
    )

    assert result == 42
    assert received_prompts[1] == expected_retry_prompt


def test_run_executes_pipeline_for_selected_game(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    search_result = _make_game_search_success()
    fake_search = FakeSearchGames(search_result)
    monkeypatch.setattr("builtins.input", fake_selection_input)

    run_pipeline_result = RunPipelineResult(
        run_id=42,
        outcome=RunPipelineOutcome.OFFERS_SAVED,
        retry_after_seconds=None,
        source_record_count=1,
        saved_observation_count=1,
        rejected_record_count=0,
    )
    fake_run_pipeline = FakeRunPipeline(run_pipeline_result)
    fake_report_generator = FakeOffersReportGenerator(
        _make_report_saved_result()
    )

    coordinator = CliCoordinator(
        fake_search,
        fake_run_pipeline,
        fake_report_generator,
    )
    coordinator.run(QUERY_ARGS)

    assert fake_run_pipeline.called_game_id == 42


@pytest.mark.parametrize(
    "run_pipeline_result",
    [
        RunPipelineResult(
            run_id=42,
            outcome=RunPipelineOutcome.OFFERS_SAVED,
            retry_after_seconds=None,
            source_record_count=1,
            saved_observation_count=1,
            rejected_record_count=0,
        ),
        RunPipelineResult(
            run_id=42,
            outcome=RunPipelineOutcome.OFFERS_PARTIALLY_SAVED,
            retry_after_seconds=None,
            source_record_count=2,
            saved_observation_count=1,
            rejected_record_count=1,
        ),
    ],
)
def test_run_generates_offers_report_when_pipeline_saves_offers(
    monkeypatch: pytest.MonkeyPatch,
    run_pipeline_result: RunPipelineResult,
) -> None:
    search_result = _make_game_search_success()
    fake_search = FakeSearchGames(search_result)
    monkeypatch.setattr("builtins.input", fake_selection_input)

    fake_run_pipeline = FakeRunPipeline(run_pipeline_result)
    fake_report_generator = FakeOffersReportGenerator(
        _make_report_saved_result()
    )

    coordinator = CliCoordinator(
        fake_search,
        fake_run_pipeline,
        fake_report_generator,
    )

    coordinator.run(QUERY_ARGS)

    assert fake_report_generator.called_run_id == 42
    assert fake_report_generator.called_path == Path("outputs")


@pytest.mark.parametrize(
    "run_pipeline_result",
    [
        _make_run_pipeline_failure_result(
            outcome=RunPipelineOutcome.PROCESSING_FAILED,
        ),
        _make_run_pipeline_failure_result(
            outcome=RunPipelineOutcome.CONNECTION_ERROR,
        ),
        _make_run_pipeline_failure_result(
            outcome=RunPipelineOutcome.RATE_LIMITED,
            retry_after_seconds=30,
        ),
        RunPipelineResult(
            run_id=42,
            outcome=RunPipelineOutcome.NO_OFFERS,
            retry_after_seconds=None,
            source_record_count=0,
            saved_observation_count=0,
            rejected_record_count=0,
        ),
        RunPipelineResult(
            run_id=42,
            outcome=RunPipelineOutcome.ALL_OFFERS_REJECTED,
            retry_after_seconds=None,
            source_record_count=1,
            saved_observation_count=0,
            rejected_record_count=1,
        ),
    ],
)
def test_run_does_not_generate_offers_report_when_pipeline_does_not_save_offers(
    monkeypatch: pytest.MonkeyPatch,
    run_pipeline_result: RunPipelineResult,
) -> None:
    search_result = _make_game_search_success()
    fake_search = FakeSearchGames(search_result)
    monkeypatch.setattr("builtins.input", fake_selection_input)

    fake_run_pipeline = FakeRunPipeline(run_pipeline_result)

    coordinator = CliCoordinator(
        fake_search,
        fake_run_pipeline,
        UnexpectedCallOffersReportGenerator(),
    )

    coordinator.run(QUERY_ARGS)


def test_run_displays_pipeline_result_message(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    search_result = _make_game_search_success()
    fake_search = FakeSearchGames(search_result)
    monkeypatch.setattr("builtins.input", fake_selection_input)

    run_pipeline_result = RunPipelineResult(
        run_id=42,
        outcome=RunPipelineOutcome.NO_OFFERS,
        retry_after_seconds=None,
        source_record_count=0,
        saved_observation_count=0,
        rejected_record_count=0,
    )
    fake_run_pipeline = FakeRunPipeline(run_pipeline_result)

    coordinator = CliCoordinator(
        fake_search,
        fake_run_pipeline,
        UnexpectedCallOffersReportGenerator(),
    )
    coordinator.run(QUERY_ARGS)

    expected_message = "Pipeline completed successfully. No offers found."

    expected_output = f"{expected_message}\n"

    captured = capsys.readouterr()

    assert captured.out == expected_output


def test_run_displays_offers_report_result_message(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    search_result = _make_game_search_success()
    fake_search = FakeSearchGames(search_result)
    monkeypatch.setattr("builtins.input", fake_selection_input)

    run_pipeline_result = RunPipelineResult(
        run_id=42,
        outcome=RunPipelineOutcome.OFFERS_SAVED,
        retry_after_seconds=None,
        source_record_count=1,
        saved_observation_count=1,
        rejected_record_count=0,
    )
    fake_run_pipeline = FakeRunPipeline(run_pipeline_result)
    fake_report_generator = FakeOffersReportGenerator(
        _make_report_saved_result()
    )

    coordinator = CliCoordinator(
        fake_search,
        fake_run_pipeline,
        fake_report_generator,
    )
    coordinator.run(QUERY_ARGS)

    expected_message = (
        "Pipeline completed successfully:\n"
        "\n"
        "Offers found: 1\n"
        "Offers saved: 1\n"
        "\n"
        "Report saved successfully.\n"
        "\n"
        "Exported offers: 1"
    )
    expected_output = f"{expected_message}\n"

    captured = capsys.readouterr()

    assert captured.out == expected_output


def test_run_passes_user_provided_output_directory_to_report_generator(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    search_result = _make_game_search_success()
    fake_search = FakeSearchGames(search_result)
    monkeypatch.setattr("builtins.input", fake_selection_input)

    run_pipeline_result = RunPipelineResult(
        run_id=42,
        outcome=RunPipelineOutcome.OFFERS_SAVED,
        retry_after_seconds=None,
        source_record_count=1,
        saved_observation_count=1,
        rejected_record_count=0,
    )
    fake_run_pipeline = FakeRunPipeline(run_pipeline_result)
    fake_report_generator = FakeOffersReportGenerator(
        _make_report_saved_result()
    )

    coordinator = CliCoordinator(
        fake_search,
        fake_run_pipeline,
        fake_report_generator,
    )
    custom_path_args = [
        "--query",
        "The Witcher 3",
        "--output-dir",
        "reports/custom",
    ]
    coordinator.run(custom_path_args)

    assert fake_report_generator.called_path == Path("reports/custom")


def test_run_generates_report_for_provided_run_id_without_searching_or_running_pipeline(
) -> None:
    unexpected_search_games = UnexpectedCallSearchGames()
    unexpected_run_pipeline = UnexpectedCallRunPipeline()
    fake_generator = FakeOffersReportGenerator(
        _make_report_saved_result()
    )

    coordinator = CliCoordinator(
        unexpected_search_games,
        unexpected_run_pipeline,
        fake_generator,
    )
    coordinator.run(RUN_ID_ARGS)

    assert fake_generator.called_run_id == 13
    assert fake_generator.called_path == Path("outputs")


def test_run_displays_report_result_message_for_provided_run_id(
    capsys: pytest.CaptureFixture[str],
) -> None:
    unexpected_search_games = UnexpectedCallSearchGames()
    unexpected_run_pipeline = UnexpectedCallRunPipeline()
    fake_generator = FakeOffersReportGenerator(
        _make_report_saved_result()
    )

    coordinator = CliCoordinator(
        unexpected_search_games,
        unexpected_run_pipeline,
        fake_generator,
    )
    coordinator.run(RUN_ID_ARGS)

    expected_message = (
        "Report saved successfully.\n"
        "\n"
        "Exported offers: 1"
    )
    expected_output = f"{expected_message}\n"

    captured = capsys.readouterr()

    assert captured.out == expected_output


def test_run_displays_run_not_found_message_for_provided_run_id(
    capsys: pytest.CaptureFixture[str],
) -> None:
    report_result = OffersReportResult(
        outcome=OffersReportOutcome.RUN_NOT_FOUND,
        exported_offer_count=None,
    )
    fake_generator = FakeOffersReportGenerator(report_result)
    coordinator = CliCoordinator(
        UnexpectedCallSearchGames(),
        UnexpectedCallRunPipeline(),
        fake_generator,
    )

    coordinator.run(RUN_ID_ARGS)

    captured = capsys.readouterr()
    assert captured.out == "No run was found for the provided ID.\n"


def test_run_passes_user_provided_output_directory_for_provided_run_id() -> None:
    fake_generator = FakeOffersReportGenerator(
        _make_report_saved_result()
    )
    coordinator = CliCoordinator(
        UnexpectedCallSearchGames(),
        UnexpectedCallRunPipeline(),
        fake_generator,
    )
    args = ["--run-id", "13", "--output-dir", "reports/custom"]

    coordinator.run(args)

    assert fake_generator.called_run_id == 13
    assert fake_generator.called_path == Path("reports/custom")
