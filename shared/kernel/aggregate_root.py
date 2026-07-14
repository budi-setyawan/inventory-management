"""Base aggregate root with pending domain events."""
from dataclasses import dataclass, field
from .entity import Entity

@dataclass
class AggregateRoot(Entity):
    _events: list[object] = field(default_factory=list, init=False, repr=False)
    def add_event(self, event: object) -> None: self._events.append(event)
    def pull_events(self) -> list[object]:
        events, self._events = self._events, []
        return events
