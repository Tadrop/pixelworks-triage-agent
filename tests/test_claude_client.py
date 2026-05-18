"""Claude wrapper — mock dispatch + JSON extraction helper."""

from __future__ import annotations

from src.clients.claude import _extract_json, complete_json


def test_complete_json_returns_mock_in_mock_mode():
    payload = complete_json(
        system="x",
        user="y",
        mock_response={"hello": "world"},
    )
    assert payload == {"hello": "world"}


def test_extract_json_strips_code_fences():
    fenced = '```json\n{"a": 1}\n```'
    assert _extract_json(fenced).strip() == '{"a": 1}'


def test_extract_json_passthrough_plain():
    plain = '{"a": 1}'
    assert _extract_json(plain) == '{"a": 1}'
