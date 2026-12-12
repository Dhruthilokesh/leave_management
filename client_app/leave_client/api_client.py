"""Server-side HTTP client for the REST API.

The browser never talks to the API directly; this module attaches the bearer
token from the server-side session. A custom ``transport`` can be injected
(the test-suite uses this to route calls into the real API app in-process).
"""
import logging
from dataclasses import dataclass, field

import requests
from flask import g

log = logging.getLogger("leave_client.api")


class ApiUnavailable(Exception):
    pass


@dataclass
class ApiResponse:
    status: int
    data: dict
    headers: dict = field(default_factory=dict)

    @property
    def ok(self):
        return 200 <= self.status < 300


class ApiClient:
    def __init__(self, base_url, timeout=5.0, transport=None):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._transport = transport or self._http_transport
        self._session = requests.Session()

    def _http_transport(self, method, path, headers, json, params):
        try:
            resp = self._session.request(method, self.base_url + path, headers=headers, json=json,
                                         params=params, timeout=self.timeout)
        except requests.RequestException as exc:
            raise ApiUnavailable(str(exc)) from exc
        try:
            data = resp.json()
        except ValueError:
            data = {}
        return resp.status_code, data, dict(resp.headers)

    def request(self, method, path, token=None, json=None, params=None):
        headers = {"Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        request_id = g.get("request_id") if g else None
        if request_id:
            headers["X-Request-ID"] = request_id
        status, data, resp_headers = self._transport(method.upper(), path, headers, json, params)
        if not isinstance(data, dict):
            data = {}
        log.debug("API call", extra={"event": "api.call", "method": method.upper(), "path": path, "status": status})
        return ApiResponse(status, data, resp_headers)
