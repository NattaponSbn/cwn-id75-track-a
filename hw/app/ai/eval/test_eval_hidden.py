"""Contract tests for the hidden-evaluation runner."""
from __future__ import annotations

import asyncio
import csv
import json
import sys
import types
from pathlib import Path

from ai.common.hw import TAG, answer_from_boxes, order
from ai.eval import eval_hidden


def test_read_manifest_rejects_duplicate_ids(tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.csv"
    manifest.write_text("id,sha256\na,one\na,two\n", encoding="utf-8")
    try:
        eval_hidden.read_manifest(manifest)
    except SystemExit as exc:
        assert "duplicate" in str(exc)
    else:
        raise AssertionError("duplicate manifest ids must be rejected")


def test_parse_response_recomputes_answer_and_rejects_mismatch() -> None:
    boxes = [{"cls": "coca-cola", "conf": 0.9}, {"cls": "sprite", "conf": 0.2}]
    payload = {"raw": {"boxes": boxes, "conf_threshold": 0.5},
               "answer": answer_from_boxes(boxes, 0.5)}
    raw, answer, error = eval_hidden.parse_response(200, json.dumps(payload).encode())
    assert raw == payload["raw"]
    assert answer == {"cola": 1, "fanta": 0, "sprite": 0}
    assert error is None

    payload["answer"] = {"cola": 0, "fanta": 0, "sprite": 0}
    raw, answer, error = eval_hidden.parse_response(200, json.dumps(payload).encode())
    assert raw == payload["raw"]
    assert answer is None
    assert "mismatch" in error


def test_parse_response_marks_http_and_unparsable_as_errors() -> None:
    assert eval_hidden.parse_response(503, b"{}")[1:] == (None, "http 503")
    raw, answer, error = eval_hidden.parse_response(200, b"not json")
    assert raw is None and answer is None and error.startswith("unparsable response:")


def test_run_writes_one_flushed_record_per_id_in_order(tmp_path: Path, monkeypatch) -> None:
    ids = ["item-a", "item-b", "item-c", "item-d"]
    manifest = tmp_path / "manifest.csv"
    with manifest.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["id", "sha256"])
        writer.writerows((item, "unused") for item in ids)
    hidden = tmp_path / "hidden"
    hidden.mkdir()
    for item in ids:
        (hidden / f"{item}.jpg").write_bytes(b"image")
    out = tmp_path / "predictions.jsonl"

    class AsyncContext:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

    session_kwargs = []
    monkeypatch.setenv("AI_API_KEY", "test-key-not-real")
    fake_aiohttp = types.SimpleNamespace(
        ClientTimeout=lambda **kwargs: kwargs,
        TCPConnector=lambda **kwargs: kwargs,
        ClientSession=lambda **kwargs: (session_kwargs.append(kwargs), AsyncContext())[1],
    )
    monkeypatch.setitem(sys.modules, "aiohttp", fake_aiohttp)

    started = []

    async def fake_one(session, aiohttp, url, model, item_id, path):
        started.append(item_id)
        # Finish in reverse order to ensure output ordering is independent of latency.
        await asyncio.sleep((len(ids) - ids.index(item_id)) * 0.001)
        return {"tag": TAG, "id": item_id, "model": model, "request_id": f"req-{item_id}",
                "x_upstream": "127.0.0.1:8201", "t_send": "t0", "t_recv": "t1",
                "status": 200, "raw": {"boxes": [], "conf_threshold": 0.25},
                "answer": {"cola": 0, "fanta": 0, "sprite": 0}, "error": None}

    monkeypatch.setattr(eval_hidden, "one", fake_one)
    args = types.SimpleNamespace(hidden=str(hidden), manifest=str(manifest), out=str(out),
                                 url="http://127.0.0.1:8080/v1/count", model="trained")
    assert asyncio.run(eval_hidden.run(args)) == 0

    records = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    expected = order(ids)
    # spec: requests are SENT in ORDER; file lines follow completion order (flushed as they finish)
    assert started == expected
    assert sorted(row["id"] for row in records) == sorted(expected)
    assert len(records) == len(set(row["id"] for row in records)) == len(ids)
    assert all(row["tag"] == TAG and row["model"] == "trained" for row in records)
    assert all(row["answer"] == answer_from_boxes(row["raw"]["boxes"],
                                                    row["raw"]["conf_threshold"])
               for row in records)
    # regression: NGINX answers 401 unless the bearer key is sent
    assert session_kwargs and session_kwargs[0]["headers"] == {"Authorization": "Bearer test-key-not-real"}
