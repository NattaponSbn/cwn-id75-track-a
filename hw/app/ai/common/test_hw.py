"""Contract tests for the shared CoolerCheck AI helpers."""

from ai.common.hw import (
    CLASS_MAP,
    NONCE,
    SEED,
    TAG,
    answer_from_boxes,
    metrics,
    order,
    status,
    utc_ms,
)


def test_identity_and_nonce_seed():
    assert TAG == "hw-75a-btmz8o"
    assert NONCE == "btmz8o4n23gt"
    assert SEED == 4000224726
    assert CLASS_MAP == {"coca-cola": "cola", "fanta": "fanta", "sprite": "sprite"}


def test_order_uses_nonce_sha256_key():
    import hashlib

    ids = ["img-3", "img-1", "img-2", "img-10"]
    expected = sorted(ids, key=lambda i: hashlib.sha256(f"{NONCE}:{i}".encode()).hexdigest())
    assert order(ids) == expected


def test_utc_ms_is_utc_iso8601_with_milliseconds():
    from datetime import datetime, timezone, timedelta

    value = utc_ms(datetime(2026, 12, 20, 15, 15, 30, 123456, tzinfo=timezone(timedelta(hours=7))))
    assert value == "2026-12-20T08:15:30.123Z"


def test_answer_from_boxes_maps_classes_and_applies_inclusive_threshold():
    boxes = [
        {"cls": "coca-cola", "conf": 0.25},
        {"cls": "cola", "conf": 0.9},
        {"cls": 1, "conf": 0.7},
        {"cls": "sprite", "conf": 0.24},
        {"cls": 99, "conf": 1.0},
    ]
    assert answer_from_boxes(boxes, 0.25) == {"cola": 2, "fanta": 1, "sprite": 0}


def test_status_boundary_and_priority_table_18_points():
    # R1: six boundaries; R2/R3: four; R4: six; G7 collisions: two.
    points = [
        ((3, 3, 3), "ALERT"), ((4, 3, 3), "WARN"), ((5, 3, 3), "WARN"),
        ((7, 6, 6), "WARN"), ((8, 6, 6), "OK"), ((9, 6, 6), "OK"),
        ((12, 12, 0), "ALERT"), ((12, 12, 1), "WARN"), ((12, 12, 2), "WARN"),
        ((12, 12, 3), "OK"),
        ((0, 0, 0), "INVALID"), ((1, 0, 0), "ALERT"), ((1, 1, 0), "ALERT"),
        ((20, 18, 6), "OK"), ((20, 19, 6), "OK"), ((20, 20, 6), "INVALID"),
        ((30, 15, 1), "INVALID"), ((15, 0, 0), "ALERT"),
    ]
    assert len(points) == 18
    for counts, expected in points:
        assert status(*counts) == expected, counts


def test_metrics_match_hand_calculated_example():
    rows = [
        {"truth": {"cola": 8, "fanta": 6, "sprite": 6}, "answer": {"cola": 8, "fanta": 6, "sprite": 5}},
        {"truth": {"cola": 12, "fanta": 12, "sprite": 0}, "answer": {"cola": 12, "fanta": 11, "sprite": 0}},
        {"truth": {"cola": 3, "fanta": 3, "sprite": 3}, "answer": {"cola": 3, "fanta": 3, "sprite": 4}},
        {"truth": {"cola": 10, "fanta": 9, "sprite": 8}, "answer": {"cola": 10, "fanta": 9, "sprite": 8}},
    ]
    result = metrics(rows)
    assert result["status_agreement"] == 50.0
    assert result["wape_sprite"] == 11.8
    assert result["wape_total"] == 3.8


def test_null_answer_counts_as_zero_and_status_mismatch():
    result = metrics([{"truth": {"cola": 8, "fanta": 8, "sprite": 8}, "answer": None}])
    assert result["status_agreement"] == 0.0
    assert result["wape_cola"] == 100.0
    assert result["wape_total"] == 100.0
