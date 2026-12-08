from pathlib import Path

import pytest

from market_pipeline.cli.argument_parser import parse_cli_arguments
from market_pipeline.cli.models import CliArguments


def test_parse_cli_arguments_returns_normalized_query_and_default_output_dir(
) -> None:
    cli_arguments = parse_cli_arguments(["--query", " The Witcher 3 "])

    assert isinstance(cli_arguments, CliArguments)
    assert cli_arguments.run_id is None
    assert cli_arguments.query == "The Witcher 3"
    assert cli_arguments.output_dir == Path("outputs")


def test_parse_cli_arguments_returns_user_provided_output_dir() -> None:
    cli_arguments = parse_cli_arguments(
        [
            "--query",
            "The Witcher 3",
            "--output-dir",
            "reports/custom",
        ]
    )

    assert cli_arguments.run_id is None
    assert cli_arguments.output_dir == Path("reports/custom")


def test_parse_cli_arguments_rejects_blank_query() -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_cli_arguments(["--query", "   "])

    assert exc_info.value.code == 2


@pytest.mark.parametrize(
    "args",
    [[], ["--output-dir", "reports/custom"]],
)
def test_parse_cli_arguments_rejects_missing_query_and_run_id(
    args: list[str],
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_cli_arguments(args)

    assert exc_info.value.code == 2


def test_parse_cli_arguments_rejects_missing_query_value() -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_cli_arguments(["--query"])

    assert exc_info.value.code == 2


def test_parse_cli_arguments_rejects_unexpected_positional_argument() -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_cli_arguments(["--run-id", "42", "The Witcher 3"])

    assert exc_info.value.code == 2


def test_parse_cli_arguments_rejects_missing_output_dir_value() -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_cli_arguments(["--query", "The Witcher 3", "--output-dir"])

    assert exc_info.value.code == 2


def test_parse_cli_arguments_returns_run_id_and_default_output_dir() -> None:
    cli_arguments = parse_cli_arguments(["--run-id", "42"])

    assert isinstance(cli_arguments, CliArguments)
    assert cli_arguments.run_id == 42
    assert cli_arguments.query is None
    assert cli_arguments.output_dir == Path("outputs")


def test_parse_cli_arguments_returns_run_id_and_user_provided_output_dir() -> None:
    cli_arguments = parse_cli_arguments(
        ["--run-id", "42", "--output-dir", "reports/custom"],
    )

    assert isinstance(cli_arguments, CliArguments)
    assert cli_arguments.run_id == 42
    assert cli_arguments.query is None
    assert cli_arguments.output_dir == Path("reports/custom")


@pytest.mark.parametrize(
    "non_positive_value",
    ["0", "-1"],
)
def test_parse_cli_arguments_rejects_non_positive_run_id(
    non_positive_value: str,
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_cli_arguments(["--run-id", non_positive_value])

    assert exc_info.value.code == 2


def test_parse_cli_arguments_rejects_query_and_run_id_together() -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_cli_arguments(
            [
                "--query",
                "The Witcher 3",
                "--run-id",
                "42",
            ]
        )

    assert exc_info.value.code == 2


def test_parse_cli_arguments_rejects_missing_run_id_value() -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_cli_arguments(["--run-id"])

    assert exc_info.value.code == 2


def test_parse_cli_arguments_rejects_non_numeric_run_id_value() -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_cli_arguments(["--run-id", "test"])

    assert exc_info.value.code == 2
