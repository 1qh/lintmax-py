from __future__ import annotations

import json
import urllib.request
from typing import TYPE_CHECKING

from lintmax_py import config, dprint
from lintmax_py.proc import DEFAULT_IO, run

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

PADDED = "# t\n\n| Name | Role |\n| --- | --- |\n| a long cell value | b |\n"


def test_the_formatter_config_writes_tables_with_one_space_per_cell_side(tmp_path: Path) -> None:
    cfg = json.loads(config.dprint_json(tmp_path))
    assert cfg["markdown"] == {"table.cellPadding": "space"}


def test_a_formatted_table_is_never_padded_to_a_column_width(tmp_path: Path) -> None:
    (tmp_path / "doc.md").write_text(PADDED, encoding="utf-8")
    (tmp_path / "dprint.json").write_text(config.dprint_json(tmp_path), encoding="utf-8")
    result = run(["dprint", "fmt", "--config", "dprint.json", "doc.md"], cwd=tmp_path, io=DEFAULT_IO)
    assert result.code == 0, result.stderr
    rows = [line for line in (tmp_path / "doc.md").read_text(encoding="utf-8").splitlines() if line.startswith("|")]
    assert "| a long cell value | b |" in rows
    assert not any("  |" in row or "|  " in row for row in rows)


def test_the_latest_plugin_check_names_itself_to_the_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[urllib.request.Request] = []

    class Response:
        def __enter__(self) -> Response:
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def read(self) -> bytes:
            return json.dumps({"url": dprint.HOST + "markdown-9.9.9.wasm"}).encode()

    def fake_urlopen(request: urllib.request.Request, timeout: float) -> Response:
        seen.append(request)
        assert timeout == dprint.TIMEOUT
        return Response()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert dprint.latest_url("dprint/markdown") == dprint.HOST + "markdown-9.9.9.wasm"
    assert seen[0].get_header("User-agent") == dprint.USER_AGENT
