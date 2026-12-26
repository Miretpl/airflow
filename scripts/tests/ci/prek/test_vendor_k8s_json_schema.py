# Licensed to the Apache Software Foundation (ASF) under one
# or more contributor license agreements.  See the NOTICE file
# distributed with this work for additional information
# regarding copyright ownership.  The ASF licenses this file
# to you under the Apache License, Version 2.0 (the
# "License"); you may not use this file except in compliance
# with the License.  You may obtain a copy of the License at
#
#   http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied.  See the License for the
# specific language governing permissions and limitations
# under the License.

from __future__ import annotations

from unittest import mock

import pytest
import requests
from vendor_k8s_json_schema import (
    MAX_RETRIES,
    REQUEST_TIMEOUT_SECONDS,
    get_remote_schema,
)


def _response(status_code: int, payload: dict | None = None) -> mock.Mock:
    response = mock.Mock(spec=requests.Response)
    response.status_code = status_code
    response.json.return_value = payload
    return response


def test_get_remote_schema_retries_transient_http_error():
    responses = [_response(503), _response(200, {"definitions": {}})]

    with (
        mock.patch("vendor_k8s_json_schema.requests.get", autospec=True, side_effect=responses) as get,
        mock.patch("vendor_k8s_json_schema.time.sleep", autospec=True) as sleep,
    ):
        assert get_remote_schema("https://example.com/schema") == {"definitions": {}}

    assert get.call_args_list == [
        mock.call("https://example.com/schema", timeout=REQUEST_TIMEOUT_SECONDS),
        mock.call("https://example.com/schema", timeout=REQUEST_TIMEOUT_SECONDS),
    ]
    sleep.assert_called_once_with(1)


def test_get_remote_schema_does_not_retry_permanent_http_error():
    response = _response(404)
    response.raise_for_status.side_effect = requests.HTTPError("404")

    with (
        mock.patch("vendor_k8s_json_schema.requests.get", autospec=True, return_value=response) as get,
        mock.patch("vendor_k8s_json_schema.time.sleep", autospec=True) as sleep,
    ):
        with pytest.raises(requests.HTTPError, match="404"):
            get_remote_schema("https://example.com/schema")

    get.assert_called_once_with("https://example.com/schema", timeout=REQUEST_TIMEOUT_SECONDS)
    sleep.assert_not_called()


def test_get_remote_schema_retries_connection_error_until_limit():
    with (
        mock.patch(
            "vendor_k8s_json_schema.requests.get",
            autospec=True,
            side_effect=requests.ConnectionError("temporary failure"),
        ) as get,
        mock.patch("vendor_k8s_json_schema.time.sleep", autospec=True) as sleep,
    ):
        with pytest.raises(requests.ConnectionError, match="temporary failure"):
            get_remote_schema("https://example.com/schema")

    assert get.call_count == MAX_RETRIES + 1
    assert sleep.call_args_list == [mock.call(1), mock.call(2), mock.call(4)]
