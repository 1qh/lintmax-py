# Copyright (c) lintmax-py contributors. Licensed under the MIT License.
from __future__ import annotations

import json
from unittest.mock import patch

from lintmax_py import registry, staleness


def test_the_pypi_latest_check_names_itself() -> None:
    with patch("lintmax_py.registry.HTTPSConnection", autospec=True) as connect:
        connection = connect.return_value
        response = connection.getresponse.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = json.dumps({"info": {"version": "9.9.9"}, "releases": {}}).encode()
        assert staleness.latest("ruff") == "9.9.9"
    connect.assert_called_once_with("pypi.org", timeout=registry.TIMEOUT)
    connection.request.assert_called_once_with(
        "GET",
        "/pypi/ruff/json",
        headers={"User-Agent": registry.USER_AGENT},
    )
