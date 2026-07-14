"""Synchronous in-process event bus."""
from collections import defaultdict
from typing import Callable
class EventBus:
    def __init__(self) -> None: self._handlers = defaultdict(list)
    def subscribe(self, event_type: type, handler: Callable[[object], None]) -> None: self._handlers[event_type].append(handler)
    def publish(self, event: object) -> None:
        for handler in self._handlers[type(event)]: handler(event)
