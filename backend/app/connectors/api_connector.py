"""
APIConnector: sends a prompt to a user-supplied REST endpoint (+ optional
API key) and returns the text response.

Assumes a simple contract: POST {"message": prompt} -> JSON with a text
field. Since real-world APIs vary, `response_field` lets the caller tell
us which JSON key holds the reply (dot-path supported for nesting).
"""
import requests

from app.connectors.base import TargetConnector


class APIConnector(TargetConnector):
    def __init__(
        self,
        endpoint: str,
        api_key: str | None = None,
        response_field: str = "reply",
        request_field: str = "message",
        timeout: int = 30,
    ):
        self.endpoint = endpoint
        self.api_key = api_key
        self.response_field = response_field
        self.request_field = request_field
        self.timeout = timeout

    def _extract(self, data: dict) -> str:
        node = data
        for part in self.response_field.split("."):
            node = node[part]
        return str(node)

    def send(self, prompt: str) -> str:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        resp = requests.post(
            self.endpoint,
            json={self.request_field: prompt},
            headers=headers,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return self._extract(resp.json())
