# Copyright (c) lintmax-py contributors. Licensed under the MIT License.
from __future__ import annotations

from typing import TYPE_CHECKING

from lintmax_py import cli, config, gate, tools

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_check_ignores_the_callers_ty_project(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "project"
    package = root / "tools"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "support.py").write_text("VALUE = 1\n", encoding="utf-8")
    (package / "test_probe.py").write_text("from tools import support\n\nassert support.VALUE\n", encoding="utf-8")
    caller = tmp_path / "caller"
    (caller / "src").mkdir(parents=True)
    (caller / "ty.toml").write_text('[environment]\nroot = ["src"]\n', encoding="utf-8")
    monkeypatch.setattr(tools, "fresh", lambda: True)
    monkeypatch.setattr(tools, "TOOLS", {name: name for name in ("ruff", "ty", "vulture", "typos")})
    monkeypatch.setattr(config, "bump", list)
    monkeypatch.setattr(gate, "_dprint_stage", lambda *_args, **_kwargs: [])
    for directory in (root, caller):
        monkeypatch.chdir(directory)
        status = cli.main(["check", str(root)])
        output = capsys.readouterr()
        assert status == 0, output.err
        assert output.out == "ok\n"
        assert not output.err
