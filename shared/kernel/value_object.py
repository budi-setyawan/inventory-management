"""Base type for immutable value objects."""
from dataclasses import dataclass

@dataclass(frozen=True)
class ValueObject:
    pass
