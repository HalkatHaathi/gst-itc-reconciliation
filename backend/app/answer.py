from dataclasses import dataclass, field


@dataclass
class Answer:
    kind: str
    value: str | None
    p: float
    probs: dict = field(default_factory=dict)
    refused: bool = False
