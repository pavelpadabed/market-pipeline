import argparse
from pathlib import Path

from market_pipeline.cli.models import CliArguments


def _parse_non_blank_query(raw_query: str) -> str:
    stripped_query = raw_query.strip()
    if not stripped_query:
        raise argparse.ArgumentTypeError("Query must not be blank")
    return stripped_query


def parse_cli_arguments(args: list[str]) -> CliArguments:
    parser = argparse.ArgumentParser()

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--query",
        type=_parse_non_blank_query,
        help="Game title to search for",
    )
    group.add_argument(
        "--run-id",
        type=int,
        help="Generate an offers report for a saved run by ID",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("outputs"),
        help="Directory where the report will be saved",
    )

    parsed_args = parser.parse_args(args)

    try:
        return CliArguments(
            run_id=parsed_args.run_id,
            query=parsed_args.query,
            output_dir=parsed_args.output_dir,
        )
    except ValueError as exc:
        parser.error(str(exc))
