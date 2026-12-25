"""Regression checks for the standalone survey draft."""

import json
from pathlib import Path

import pytest

from netdeck.modules.survey.validate import check

ROOT = Path(__file__).resolve().parents[1] / "docs" / "survey"


@pytest.fixture
def catalog():
    return json.loads((ROOT / "library.json").read_text(encoding="utf-8"))


def test_library_and_conditional_fields(catalog):
    check(catalog)
    questions = {item["id"]: item for item in catalog["questions"]}
    for key in ("lan.ports.used", "vendor.xiq.radio"):
        assert not questions[key]["required"]
    for key in ("power.ups.independent", "passive.rack.utilization", "commercial.budget.scope"):
        assert questions[key]["activation"] == "conditional"
    assert questions["commercial.budget.scope"]["visibility"] == "review"
    assert "open" in questions["commercial.budget.procurement"]["answer"]["exclusive_choices"]
    assert "cisco" in questions["vendor.meraki.policies"]["vendors"]["current"]


@pytest.mark.parametrize("relation", [None, "objects", "anywhere"])
def test_project_answer_must_be_requested_once_per_project(catalog, relation):
    rule = next(r for r in catalog["rules"] if r["id"] == "rule.wlan.meraki")
    action = next(a for a in rule["actions"] if a["target"] == "management.cloud.allowed")
    if relation is None:
        del action["apply_to"]
    else:
        action["apply_to"] = relation
    with pytest.raises(ValueError, match="apply_to"):
        check(catalog)
