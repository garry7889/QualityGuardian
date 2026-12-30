"""Re-slice the verified archive for local mock comparisons only, never T7-1 imports."""

import argparse
import csv
import re
from hashlib import sha256
from pathlib import Path

from backend.datasets.service import ImportBody, validate_rows
from scripts.check_t7_1 import (
    ANNOTATIONS,
    load,
    project,
    source_anchor,
    verified_import,
)

SIZES = (160, 96)
# Only the first sentence of these excerpts was selected in the PO boundary decisions.
FIRST_SENTENCE = {("QG-011", "E1"), ("QG-030", "E1"), ("QG-031", "E1")}


def locate(rows, ref, excerpt):
    """Locate text in this document only. Prefer the reviewed occurrence on overlap."""
    excerpt = re.sub(r"^(?:p\d+|故障代码\d+|指示灯状态\d+)\s+", "", excerpt)
    needle = re.sub(r"[\s|]", "", excerpt)
    if not needle:
        raise ValueError("empty_evidence")
    matches = []
    for n, child in enumerate(rows, 1):
        if child.doc_id != ref["t7_1_doc_id"]:
            continue
        offsets = [i for i, ch in enumerate(child.content) if not ch.isspace() and ch != "|"]
        text = "".join(child.content[i] for i in offsets)
        start = text.find(needle)
        if start < 0:
            continue
        if text.rfind(needle) != start:
            raise ValueError("ambiguous_span")
        bounds = n, offsets[start], offsets[start + len(needle) - 1] + 1
        if child.chunk_id in ref["chunk_ids"]:
            return bounds
        matches.append(bounds)
    if len(matches) != 1:
        raise ValueError("missing_or_ambiguous_evidence")
    return matches[0]


def local_import(archive, size):
    """Use real character windows within each archived text, keeping original offsets."""
    if size not in SIZES:
        raise ValueError("unsupported_window")
    dataset = load(ANNOTATIONS)
    rows = archive.chunks.rows
    signature = "\n".join(f"{r.doc_id}:{r.chunk_id}:{r.content_hash}" for r in rows)
    digest = sha256(signature.encode()).hexdigest()
    version = f"local-r3-v1-{size}-{digest[:16]}"
    children, cases, mapping = [], [], []
    windows = {}
    for n, child in enumerate(rows, 1):
        for start in range(0, len(child.content), size):
            text = child.content[start : start + size]
            if text.strip():
                key = f"L{size}-{n:03}-{start}"
                windows[n, start] = key
                children.append({"id": key, "text": text})

    for case in dataset["cases"]:
        key = case["case_id"]
        assert source_anchor(case, dataset["sources"]) == case["source_anchor"], key
        evidence = {}
        for ref in case["source_refs"]:
            if ref.get("role") == "cross_reference_note":
                continue
            eid = ref["evidence_id"]
            excerpt = ref["excerpt"]
            if (key, eid) in FIRST_SENTENCE:
                excerpt = excerpt.split("。")[0] + "。"
            header = ref.get("header")
            if (key, eid) == ("QG-024", "E2"):
                header = "验收项 | 合格标准 | 检查方式"
            spans = [locate(rows, ref, s) for s in (header, excerpt) if s]
            ids = {}
            for n, first, end in spans:
                for start in range(first // size * size, end, size):
                    ids[windows[n, start]] = None
            evidence[eid] = list(ids)
            mapping.append(
                (
                    key,
                    eid,
                    ref["source_id"],
                    ref["locator"],
                    "|".join(f"{n}:{a}-{b}" for n, a, b in spans),
                    "|".join(ids),
                )
            )
        if not evidence:
            assert case["expect_refusal"]
            mapping.append((key, "", "", "negative_check", "", ""))
        cases.append(project(case, evidence, version))

    body = ImportBody(
        cases=cases,
        chunks={
            "source": "local-recut:" + digest,
            "index_version": version,
            "chunk_size": size,
            "parent_id": version,
            "children": children,
        },
    )
    _, report = validate_rows(body)
    assert report["valid"] == 50 and not report["errors"] and not report["requires_review"], report
    return body, mapping


def write_mapping(stream, mapping):
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        ["case_id", "evidence_id", "source_id", "locator", "archive_spans", "local_ids"]
    )
    writer.writerows(mapping)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "directory", type=Path, help="New private directory for local imports and maps"
    )
    destination = parser.parse_args().directory
    archive = verified_import()
    destination.mkdir()
    for size in SIZES:
        body, mapping = local_import(archive, size)
        (destination / f"import-{size}.json").write_text(
            body.model_dump_json(exclude_unset=True), encoding="utf-8"
        )
        with (destination / f"map-{size}.csv").open("x", encoding="utf-8", newline="") as stream:
            write_mapping(stream, mapping)
        print(
            body.chunks.index_version,
            len(body.chunks.children),
            "local chunks",
            len(body.cases),
            "cases",
        )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so validation assertions are enabled.")
    main()
