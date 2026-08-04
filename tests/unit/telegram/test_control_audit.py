import json

from aurex.telegram.control_audit import ControlAuditRepository


def test_control_audit_is_append_only_and_redacts_secrets(tmp_path):
    path = tmp_path / "control.jsonl"
    audit = ControlAuditRepository(path)
    audit.record(
        "1", "requested", "manual_order", source="telegram", request="buy btc",
        detail={"lot": "0.1", "api_token": "must-not-leak"},
    )
    audit.record("1", "executed", "manual_order", source="aurex", detail={"ticket": "101"})
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 2
    assert rows[0]["detail"]["api_token"] == "[REDACTED]"
    assert "must-not-leak" not in path.read_text(encoding="utf-8")
