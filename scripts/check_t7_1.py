"""Offline QA for the archived T7-1 export, PO mappings and Q5 rankings. No publication or calls."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from backend.adapters.knowledge import SNAPSHOT, Export
from backend.datasets.service import ImportBody, validate_rows
from backend.evaluation.retrieval import evaluate_retrieval

PRODUCT = SNAPSHOT.parents[2] / "product"
ANNOTATIONS = PRODUCT / "T7-3-评测集-50题标注草稿.json"


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def source_anchor(case, sources):
    """Identify original positions independently of retrieval IDs and their order."""
    if case["scenario"] == "refusal":
        # This identifies the reviewed scope, never a positive reference.
        review = case["negative_check"]
        nearby = review["nearby_clause"]
        scope = sorted(review["scope"])
        assert review["status"] == "po_reviewed" and set(scope) == sources.keys()
        assert nearby["source_id"] in scope and nearby["excerpt"].strip()
        location = f"negative:{nearby['source_id']}#{review['topic']}"
        basis = [nearby["excerpt"], review["missing"], sorted(review["search_terms"])]
    else:
        refs = [r for r in case["source_refs"] if r.get("role") != "cross_reference_note"]
        assert refs and all(r["locator"].strip() and r["excerpt"].strip() for r in refs)
        scope = sorted({r["source_id"] for r in refs})
        location = "|".join(sorted({f"{r['source_id']}#{r['locator']}" for r in refs}))
        basis = sorted((r["source_id"], r["locator"], r["excerpt"]) for r in refs)
    originals = [(key, sources[key]["sha256"]) for key in scope]
    data = json.dumps([originals, basis], ensure_ascii=False, separators=(",", ":"))
    return location + "@" + sha256(data.encode()).hexdigest()


def project(case, evidence, version):
    row = {
        k: case[k]
        for k in ("case_id", "scenario", "question", "ground_truth", "kb", "source_anchor")
    }
    row["index_version"] = version
    row["reference_chunk_ids"] = list(dict.fromkeys(k for ids in evidence.values() for k in ids))
    row["history"] = [f"{m['role']}: {m['content']}" for m in case["history"]]
    if case["scenario"] == "multi_hop":
        row["point_evidence"] = {
            p["point_id"]: list(dict.fromkeys(k for e in p["evidence_ids"] for k in evidence[e]))
            for p in case["required_points"]
        }
    return row


def check_cases(dataset, export, locations):
    assert dataset["publishable"] is True
    sources = dataset["sources"]
    docs = {d["doc_id"]: d for d in export.baseline["documents"]}
    assert len(sources) == len(docs) == 11
    assert {s["t7_1_doc_id"] for s in sources.values()} == docs.keys()
    for source in sources.values():
        doc = docs[source["t7_1_doc_id"]]
        assert doc["kb_id"] == source["t7_1_kb_id"] and doc["active"] == source["t7_1_generation"]
        assert doc["children"] == source["t7_1_children"]

    rows = []
    evidence_count = 0
    for case in dataset["cases"]:
        key = case["case_id"]
        assert case["source_anchor"] == source_anchor(case, sources), key
        assert case["index_version"] == export.index_version, key
        assert case["expect_refusal"] == (case["scenario"] == "refusal"), key
        evidence = {}
        for ref in case["source_refs"]:
            ids = ref["chunk_ids"]
            if ref.get("role") == "cross_reference_note":
                assert not ids, key
                continue
            source = sources[ref["source_id"]]
            assert ids and ref["evidence_id"] not in evidence, key
            evidence[ref["evidence_id"]] = ids
            for chunk, digest in zip(ids, ref["t7_1_content_hashes"], strict=True):
                loc = locations[chunk]
                assert loc["kb"] == source["kb"] == case["kb"] and loc["content_hash"] == digest, (
                    key
                )
                assert loc["doc_id"] == ref["t7_1_doc_id"] == source["t7_1_doc_id"], key
                assert loc["generation"] == ref["t7_1_generation"] == source["t7_1_generation"], key
        evidence_count += len(evidence)
        row = project(case, evidence, export.index_version)
        assert set(case["reference_chunk_ids"]) == set(row["reference_chunk_ids"]), key
        # Keep the original PO order for the archived version.
        row["reference_chunk_ids"] = case["reference_chunk_ids"]
        rows.append(row)
    body = ImportBody(cases=rows, chunks=export)
    _, report = validate_rows(body)
    assert not report["errors"] and not report["requires_review"], report
    assert report["valid"] == 50 and report["scenario_counts"]["refusal"] == 10
    assert evidence_count == 61
    print("PASS 50 projected cases and anchors, 40 answerable, 10 refusal, 61 evidence mappings")
    return body


def check_q5(q5, sources, locations):
    assert (q5["kb_alias"], q5["query"], q5["top_k"]) == ("it", "整机质保期是多久？", 3)
    refs = q5["reference_chunk_ids"]
    assert len(refs) == 2
    assert {locations[k]["doc_id"] for k in refs} == {
        sources[d]["t7_1_doc_id"] for d in ("D09", "D06")
    }
    assert sorted(run["mode"] for run in q5["runs"]) == ["bm25", "hybrid", "vector"]
    for run in q5["runs"]:
        mode, hits = run["mode"], run["hits"]
        assert [hit["rank"] for hit in hits] == [1, 2, 3], mode
        for hit in hits:
            loc = locations[hit["chunk_id"]]
            assert loc["kb_id"] == q5["kb_id"] and loc["kb"] == "it", mode
            assert all(
                hit[k] == loc[k] for k in ("doc_id", "generation", "parent_id", "content_hash")
            ), mode
        ranking = [hit["chunk_id"] for hit in hits]
        score = evaluate_retrieval(refs, ranking, 3)
        if mode == "bm25":
            assert (score.recall, score.precision) == (1, 2 / 3)
        else:
            assert (score.recall, score.precision) == (0.5, 1 / 3)
            assert hits[2]["evidence"] == "parent_only" and ranking[2] not in refs
            assert hits[2]["parent_id"] == locations[score.missed[0]]["parent_id"]
        print(f"PASS archived Q5 {mode} Recall@3={score.recall} Precision@3={score.precision}")


def verified_import():
    dataset = load(ANNOTATIONS)
    q5 = load(SNAPSHOT.with_name("t7-1-q5-three-mode-retrieve-2026-12-28.json"))
    rows = load(SNAPSHOT.with_name("t7-1-11docs-170-child-chunks-2026-12-28.json"))
    version = f"t7-1:{q5['snapshot_at']}:{q5['model']}"
    export = Export.model_validate({"index_version": version, "rows": rows})
    assert q5["snapshot_at"] == export.baseline["snapshot_at"] == dataset["t7_1_snapshot_at"]
    assert q5["model"] == export.baseline["health"]["model"] == dataset["t7_1_model"]
    locations = export.locations()
    assert len(locations) == 170 and len({r.parent_id for r in export.rows}) == 88
    for child in export.rows:
        assert sha256(child.content.encode()).hexdigest() == child.content_hash, child.chunk_id
    print(f"PASS {version} 11 documents, 88 parents, 170 unique children and content hashes")
    body = check_cases(dataset, export, locations)
    check_q5(q5, dataset["sources"], locations)
    return body


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="New local JSON file for POST /datasets/import")
    args = parser.parse_args()
    body = verified_import()
    if args.output:
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(body.model_dump_json(exclude_unset=True))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so validation assertions are enabled.")
    main()
