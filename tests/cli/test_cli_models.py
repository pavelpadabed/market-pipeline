from pathlib import Path

import pytest

from market_pipeline.cli.models import CliArguments


@pytest.mark.parametrize(
    "run_id",
    [0, -1],
)
def test_cli_arguments_raises_value_error_with_zero_and_negative_run_id(
    run_id: int,
) -> None:
    with pytest.raises(
        ValueError, match="run_id must be positive"
    ):
        CliArguments(
            run_id=run_id,
            query=None,
            output_dir=Path("outputs"),
        )


def test_cli_arguments_raises_value_error_when_query_and_run_id_are_none() -> None:
    with pytest.raises(
        ValueError,
        match="Exactly one of query and run_id must be provided",
    ):
        CliArguments(
            run_id=None,
            query=None,
            output_dir=Path("outputs"),
        )

def test_cli_arguments_raises_value_error_with_query_and_run_id_provided() -> None:
    with pytest.raises(
        ValueError,
        match="Exactly one of query and run_id must be provided",
    ):
        CliArguments(
            run_id=42,
            query="The Witcher 3",
            output_dir=Path("outputs"),
        )
