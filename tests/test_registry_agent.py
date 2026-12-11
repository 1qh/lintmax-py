from __future__ import annotations

import json
import urllib.request
from typing import TYPE_CHECKING

from lintmax_py import staleness

if TYPE_CHECKING:
    import pytest


def test_the_pypi_latest_check_names_itself(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[urllib.request.Request] = []

    class Response:
        def __enter__(self) -> Response:
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def read(self) -> bytes:
            return json.dumps({"info": {"version": "9.9.9"}, "releases": {}}).encode()

    def fake_urlopen(request: urllib.request.Request, timeout: float) -> Response:
        seen.append(request)
        assert timeout == staleness.TIMEOUT
        return Response()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    staleness.latest("ruff")
    assert seen, "latest() made no request"
    assert seen[0].get_header("User-agent") == staleness.USER_AGENT
