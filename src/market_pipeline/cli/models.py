from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class CliArguments:
    run_id: int | None
    query: str | None
    output_dir: Path

    def __post_init__(self) -> None:
        if self.run_id is not None and self.run_id <= 0:
            raise ValueError("run_id must be positive")

        if (
            (self.run_id is None and self.query is None)
            or (self.run_id is not None and self.query is not None)
        ):
            raise ValueError("Exactly one of query and run_id must be provided")
