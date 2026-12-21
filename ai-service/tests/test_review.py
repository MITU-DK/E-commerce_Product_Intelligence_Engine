import pytest
from tools.judgments import score


def test_paired_query_report():
    cases = [{"query": q, "candidates": [{"id": "a", "grade": 3}, {"id": "b", "grade": 0}]}
             for q in ("one", "two")]
    ratings = {"catalog": "x", "data": cases + [{"query": "none", "candidates": []}]}
    runs = {"catalog": "x", "groups": {"one": "exact", "two": "intent", "none": "intent"},
            "data": {"one": {"keyword": ["a"], "hybrid": ["b"]},
                     "two": {"keyword": ["b"], "hybrid": ["a"]},
                     "none": {"keyword": [], "hybrid": []}}}
    report = score(ratings, runs)
    assert report["empty_queries"] == ["none"]
    paired = report["paired"]["hybrid"]
    assert paired["overall"]["bootstrap_95"] == [-1, 1]
    assert paired["overall"]["mean_delta"] == 0
    assert paired["by_type"]["intent"]["bootstrap_95"] is None
    assert paired["by_type"]["exact"]["regressions"] == [{"query": "one", "delta": -1}]
    runs["data"]["two"]["hybrid"].append("a")
    with pytest.raises(ValueError):
        score(ratings, runs)
