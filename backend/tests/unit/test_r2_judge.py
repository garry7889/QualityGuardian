"""Pure evidence checks, independent of provider and persistence."""

import pytest

from backend.evaluation.judge import faithfulness, relevancy

SUPPORTED = {"id": 1, "statement": "甲类", "supported": True, "context_index": 0, "quote": "甲类"}
UNSUPPORTED = {"id": 2, "statement": "免检", "supported": False, "context_index": None, "quote": None}


def test_ratio_and_absence():
    result = faithfulness({"facts": [SUPPORTED, UNSUPPORTED], "reason": "一条有据"}, ["产品是甲类"])
    assert result["value"] == 0.5
    assert faithfulness({"facts": [], "reason": "无事实"}, ["上下文"])["value"] is None


@pytest.mark.parametrize(
    "fact",
    [
        dict(SUPPORTED, context_index=-1),
        dict(SUPPORTED, context_index=1),
        dict(SUPPORTED, quote="伪造"),
        dict(SUPPORTED, quote=" "),
        dict(SUPPORTED, id=2),
        dict(SUPPORTED, supported=False),
    ],
)
def test_reject_invalid_evidence(fact):
    with pytest.raises(ValueError):
        faithfulness({"facts": [fact, UNSUPPORTED], "reason": "有据"}, ["甲类"])


@pytest.mark.parametrize("value", [0, 0.5, 1])
def test_scale(value):
    assert relevancy({"value": value, "reason": "核对诉求"})["value"] == value


@pytest.mark.parametrize("value", [0.25, True, 1.5, "1", None])
def test_reject_invalid_scale(value):
    with pytest.raises(ValueError):
        relevancy({"value": value, "reason": "遗漏"})
