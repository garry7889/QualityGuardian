"""Pure evidence checks, independent of provider and persistence."""

import pytest

from backend.evaluation.judge import faithfulness, relevancy

SUPPORTED = {"id": 1, "statement": "甲类", "supported": True, "context_index": 0, "quote": "甲类"}
UNSUPPORTED = {"id": 2, "statement": "免检", "supported": False, "context_index": None, "quote": None}


def test_ratio_and_absence():
    result = faithfulness({"facts": [SUPPORTED, UNSUPPORTED], "reason": "一条有据"}, ["产品是甲类"])
    assert result["value"] == 0.5
    assert faithfulness({"facts": [], "reason": "无事实"}, ["上下文"])["value"] is None


def test_faithfulness_normalizes_whitespace_only_for_matching():
    quote = "  产品 |   甲类  "
    fact = dict(SUPPORTED, quote=quote)
    contexts = ["| 产品\n    |  甲类\t|"]
    result = faithfulness({"facts": [fact], "reason": "表格有据"}, contexts)
    assert result["value"] == 1
    assert result["facts"][0]["quote"] == quote


@pytest.mark.parametrize(
    "fact",
    [
        dict(SUPPORTED, context_index=-1),
        dict(SUPPORTED, context_index=1),
        dict(SUPPORTED, quote="伪造"),
        dict(SUPPORTED, quote="甲 类"),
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
