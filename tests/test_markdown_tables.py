# Copyright (c) lintmax-py contributors. Licensed under the MIT License.
from __future__ import annotations

import json
from typing import TYPE_CHECKING
from unittest.mock import patch

from lintmax_py import config, dprint, registry
from lintmax_py.proc import DEFAULT_IO, run

if TYPE_CHECKING:
    from pathlib import Path

PADDED = "# t\n\n| Name | Role |\n| --- | --- |\n| a long cell value | b |\n"


def test_the_formatter_config_writes_tables_with_one_space_per_cell_side(tmp_path: Path) -> None:
    cfg = json.loads(config.dprint_json(tmp_path))
    assert cfg["markdown"] == {"table.cellPadding": "space"}


def test_a_formatted_table_is_never_padded_to_a_column_width(tmp_path: Path) -> None:
    (tmp_path / "doc.md").write_text(PADDED, encoding="utf-8")
    (tmp_path / "dprint.json").write_text(config.dprint_json(tmp_path), encoding="utf-8")
    result = run(["dprint", "fmt", "--config", "dprint.json", "doc.md"], cwd=str(tmp_path), io=DEFAULT_IO)
    assert result.code == 0, result.out
    rows = [line for line in (tmp_path / "doc.md").read_text(encoding="utf-8").splitlines() if line.startswith("|")]
    assert "| a long cell value | b |" in rows
    assert not any("  |" in row or "|  " in row for row in rows)


def test_the_latest_plugin_check_names_itself_to_the_registry() -> None:
    with patch("lintmax_py.registry.HTTPSConnection", autospec=True) as connect:
        connection = connect.return_value
        response = connection.getresponse.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = json.dumps({"url": dprint.HOST + "markdown-9.9.9.wasm"}).encode()
        assert dprint.latest_url("dprint/markdown") == dprint.HOST + "markdown-9.9.9.wasm"
    connect.assert_called_once_with("plugins.dprint.dev", timeout=registry.TIMEOUT)
    connection.request.assert_called_once_with(
        "GET",
        "/dprint/markdown/latest.json",
        headers={"User-Agent": registry.USER_AGENT},
    )
