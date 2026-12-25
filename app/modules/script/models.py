from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PreparedScript:
    text: str
    source: str
    path: Path
    word_count: int
    preparation_status: str = "prepared"
