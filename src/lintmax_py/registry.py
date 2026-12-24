# Copyright (c) lintmax-py contributors. Licensed under the MIT License.
from __future__ import annotations

import json
from contextlib import closing
from http import HTTPStatus
from http.client import HTTPException, HTTPSConnection

TIMEOUT = 15
USER_AGENT = "lintmax-py"


def fetch(host: str, path: str) -> dict[str, object]:
    with closing(HTTPSConnection(host, timeout=TIMEOUT)) as connection:
        connection.request("GET", path, headers={"User-Agent": USER_AGENT})
        with connection.getresponse() as response:
            if response.status != HTTPStatus.OK:
                msg = f"{host} returned HTTP {response.status}"
                raise HTTPException(msg)
            body = json.load(response)
    if not isinstance(body, dict):
        msg = f"{host} returned a non-object response"
        raise TypeError(msg)
    return {str(key): value for key, value in body.items()}
