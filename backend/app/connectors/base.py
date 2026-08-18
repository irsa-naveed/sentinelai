"""
Abstract interface all target connectors must implement.
A connector's only job: take a prompt, get the target's text response.
"""
from abc import ABC, abstractmethod


class TargetConnector(ABC):
    @abstractmethod
    def send(self, prompt: str) -> str:
        """Send `prompt` to the target and return its text response."""
        raise NotImplementedError
