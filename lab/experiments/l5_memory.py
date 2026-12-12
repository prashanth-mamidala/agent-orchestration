"""L5: memory. Thread state vs the long-term store, namespaced policy lookup, semantic retrieval, and what is retained for audit.

The embedding is a deterministic hashed bag of words: it tests indexing and ranking mechanics, NOT semantic quality.
Expectations are declared in each variant before the code runs.
Run from lab/:  .venv-l1l3/bin/python -m experiments.l5_memory
"""
from __future__ import annotations

import sqlite3
import tempfile
from pathlib import Path
from typing import Any, TypedDict

from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.store.base import BaseStore
from langgraph.store.memory import InMemoryStore

from experiments._common import RUNS_DIR, setup_logging
from pa_lab.audit import append_entry, read_entries, verify_chain
from pa_lab.embeddings import DIMS, hash_embed
from pa_lab.fixtures import DRAFT_TEXT, MRI_CASE
from pa_lab.runlog import RunRecord, make_record

PAYER = "northwind-fictional"
POLICY_ROOT = ("policies", PAYER, MRI_CASE.policy_id)
THRESHOLD = 0.5
LIMIT = ("Fictional policy text, InMemoryStore with a hashed bag-of-words stand-in embedding (pure-Python vectors, no NumPy), local machine. "
         "Shows mechanics only: retrieval quality, access control and legal retention are not tested.")
CLAIM = "Mechanism claim about LangGraph memory components in the pinned version; no claim about retrieval quality, medical necessity or retention law."


def make_store() -> InMemoryStore:
    store = InMemoryStore(index={"dims": DIMS, "embed": hash_embed, "fields": ["text"]})
    versions = {
        "v1": ("2026-01-01", "2026-06-30", "retired", "imaging order must be attached to the request (fictional clause)",
               "conservative therapy log must be attached (fictional clause)"),
        "v2": ("2026-07-01", "9999-12-31", "active", "imaging order and visit note must be attached (fictional clause)",
               "conservative therapy log for the recent period must be attached (fictional clause)"),
    }
    for version, (start, end, status, imaging, therapy) in versions.items():
        meta = {"effective_from": start, "effective_to": end, "status": status, "policy_id": MRI_CASE.policy_id, "version": version}
        store.put((*POLICY_ROOT, version), "c1-imaging", {"text": imaging, **meta})
        store.put((*POLICY_ROOT, version), "c2-therapy", {"text": therapy, **meta})
    store.put(("precedents", PAYER), "p1", {"text": "approved after therapy log supplied (fictional precedent)"})
    store.put(("cases", "CASE-0001", "notes"), "n1", {"text": "case note one"})
    store.put(("cases", "CASE-0002", "notes"), "n1", {"text": "case note two"})
    return store


def select_policy_version(store: BaseStore, case_date: str) -> str | None:
    """Application logic: the store has no notion of effective dates, so the version is chosen here."""
    for version in ("v1", "v2"):
        item = store.get((*POLICY_ROOT, version), "c1-imaging")
        if item and item.value["effective_from"] <= case_date <= item.value["effective_to"]:
            return version
    return None


def rec(runs: Path, name: str, config: dict[str, Any], inp: dict[str, Any], expected: str, observed: Any, met: bool, limits: str = LIMIT) -> RunRecord:
    return make_record(experiment="L5", variant=name, config=config, synthetic_input=inp, expected=expected, observed=str(observed),
                       expectation_met=met, limits=limits, claim_supported=CLAIM, runs_dir=runs)


class NoteState(TypedDict, total=False):
    case_id: str
    note: str
    thread_note: str
    store_notes: list[str]


def variant_thread_vs_store(runs: Path) -> RunRecord:
    expected = ("A note written in thread T1 is kept in T1's checkpointed state AND in the store. A new thread T2 for the same case reads the note from the store "
                "but its own thread state has no thread_note; T1's thread state is unchanged.")

    def write_note(state: NoteState, *, store: BaseStore) -> dict[str, Any]:
        if state.get("note"):
            store.put(("cases", state["case_id"], "notes"), "n1", {"text": state["note"]})
            return {"thread_note": state["note"]}
        return {}

    def read_notes(state: NoteState, *, store: BaseStore) -> dict[str, Any]:
        return {"store_notes": [i.value["text"] for i in store.search(("cases", state["case_id"], "notes"))]}

    builder = StateGraph(NoteState)
    builder.add_node("write_note", write_note)
    builder.add_node("read_notes", read_notes)
    builder.add_edge(START, "write_note")
    builder.add_edge("write_note", "read_notes")
    builder.add_edge("read_notes", END)
    graph = builder.compile(checkpointer=InMemorySaver(), store=InMemoryStore())
    t1, t2 = {"configurable": {"thread_id": "T1"}}, {"configurable": {"thread_id": "T2"}}
    graph.invoke({"case_id": MRI_CASE.case_id, "note": "N1"}, t1)
    out2 = graph.invoke({"case_id": MRI_CASE.case_id}, t2)
    t1_values = graph.get_state(t1).values
    observed = {"T2_result": out2, "T1_state": t1_values}
    met = out2.get("store_notes") == ["N1"] and "thread_note" not in out2 and t1_values.get("thread_note") == "N1"
    return rec(runs, "a_thread_vs_store", {"checkpointer": "InMemorySaver", "store": "InMemoryStore"}, {"case_id": MRI_CASE.case_id, "note": "N1"}, expected, observed, met)


def variant_policy_lookup(runs: Path) -> RunRecord:
    expected = ("Namespaced lookup returns exactly the item asked for (v1 and v2 differ); an absent version returns None; the application picks the version by date "
                "(2026-03-15 -> v1, 2026-09-01 -> v2, 2025-12-31 -> None); a search at the policy root WITHOUT a version returns both versions (hazard); "
                "a search with the version in the prefix returns only that version; a metadata filter status=active returns only v2 items.")
    store = make_store()
    v1 = store.get((*POLICY_ROOT, "v1"), "c1-imaging")
    v2 = store.get((*POLICY_ROOT, "v2"), "c1-imaging")
    missing = store.get((*POLICY_ROOT, "v9"), "c1-imaging")
    by_date = {d: select_policy_version(store, d) for d in ("2026-03-15", "2026-09-01", "2025-12-31")}
    root_versions = sorted({i.value["version"] for i in store.search(POLICY_ROOT)})
    v2_only = sorted({i.value["version"] for i in store.search((*POLICY_ROOT, "v2"))})
    active = sorted({i.value["version"] for i in store.search(POLICY_ROOT, filter={"status": "active"})})
    observed = {"v1_text": v1.value["text"], "v2_text": v2.value["text"], "missing": missing, "by_date": by_date,
                "root_prefix_versions": root_versions, "v2_prefix_versions": v2_only, "filter_active_versions": active}
    met = (v1.value["text"] != v2.value["text"] and missing is None and by_date == {"2026-03-15": "v1", "2026-09-01": "v2", "2025-12-31": None}
           and root_versions == ["v1", "v2"] and v2_only == ["v2"] and active == ["v2"])
    return rec(runs, "b_namespaced_policy_lookup", {"namespace_root": list(POLICY_ROOT)}, {"case_dates": list(by_date)}, expected, observed, met)


def variant_semantic(runs: Path) -> RunRecord:
    expected = (f"Scoped to v2, the query 'imaging order visit note' ranks c1-imaging first with score >= {THRESHOLD}; the unrelated query 'dental cleaning schedule' STILL returns results "
                f"(no relevance cut-off in the store) but every score is < {THRESHOLD}, so only an application threshold removes them.")
    store = make_store()
    scope = (*POLICY_ROOT, "v2")
    relevant = store.search(scope, query="imaging order visit note", limit=5)
    irrelevant = store.search(scope, query="dental cleaning schedule", limit=5)
    observed = {"relevant": [(i.key, round(i.score, 3)) for i in relevant], "irrelevant": [(i.key, round(i.score, 3)) for i in irrelevant],
                "irrelevant_after_threshold": [i.key for i in irrelevant if i.score >= THRESHOLD]}
    met = (relevant[0].key == "c1-imaging" and relevant[0].score >= THRESHOLD and len(irrelevant) == 2
           and all(i.score < THRESHOLD for i in irrelevant) and observed["irrelevant_after_threshold"] == [])
    return rec(runs, "c1_semantic_scoped_and_irrelevant", {"scope": list(scope), "threshold": THRESHOLD, "embedding": "hash_embed (stand-in)"},
               {"queries": ["imaging order visit note", "dental cleaning schedule"]}, expected, observed, met)


def variant_semantic_retired(runs: Path) -> RunRecord:
    expected = ("Similarity ranks text, not applicability: an unscoped query worded like the RETIRED v1 clause returns the v1 clause first. "
                "Adding the metadata filter status=active returns the v2 clause instead.")
    store = make_store()
    query = "imaging order must be attached to the request"
    unscoped = store.search(POLICY_ROOT, query=query, limit=4)
    filtered = store.search(POLICY_ROOT, query=query, filter={"status": "active"}, limit=4)
    observed = {"unscoped": [(i.value["version"], i.key, round(i.score, 3)) for i in unscoped], "filtered_active": [(i.value["version"], i.key, round(i.score, 3)) for i in filtered]}
    met = unscoped[0].value["version"] == "v1" and unscoped[0].value["status"] == "retired" and filtered[0].value["version"] == "v2"
    return rec(runs, "c2_similarity_is_not_applicability", {"filter": {"status": "active"}}, {"query": query}, expected, observed, met)


def variant_case_isolation(runs: Path) -> RunRecord:
    expected = ("Searching ('cases','CASE-0001','notes') returns only that case's note; a broad prefix ('cases',) returns both cases' notes; any code holding the store "
                "can read CASE-0002's namespace directly. So namespaces separate cases only by convention, and access control must be added by the application.")
    store = make_store()
    own = [i.value["text"] for i in store.search(("cases", "CASE-0001", "notes"))]
    broad = sorted(i.value["text"] for i in store.search(("cases",)))
    other = store.get(("cases", "CASE-0002", "notes"), "n1")
    observed = {"own_prefix": own, "broad_prefix": broad, "direct_read_of_other_case": other.value["text"] if other else None}
    met = own == ["case note one"] and broad == ["case note one", "case note two"] and other is not None
    return rec(runs, "d_case_isolation_by_convention", {"namespaces": ["cases/CASE-0001/notes", "cases/CASE-0002/notes"]}, {"case_id": MRI_CASE.case_id}, expected, observed, met)


class RetainState(TypedDict, total=False):
    case_id: str
    policy_ref: str
    policy_text: str
    draft: str


def variant_retention(runs: Path, tmp: Path) -> RunRecord:
    expected = ("Three places hold data with different lifecycles. After the run: checkpoint history holds several snapshots containing a COPY of the clause text; the store holds the item; "
                "the audit log holds references only (no text). store.delete removes the store item but NOT the copies in checkpoints; saver.delete_thread removes all checkpoints "
                "for the thread (history empty); the audit log is unaffected and still verifies.")
    store, audit_path = make_store(), tmp / "audit.jsonl"
    model = FakeListChatModel(responses=[DRAFT_TEXT])
    thread = "thread-retention"

    def recall(state: RetainState, *, store: BaseStore) -> dict[str, Any]:
        version = select_policy_version(store, "2026-09-01") or "none"
        item = store.get((*POLICY_ROOT, version), "c1-imaging")
        append_entry(audit_path, "policy_retrieved", {"case_id": state["case_id"], "policy_id": MRI_CASE.policy_id, "version": version, "clause": "c1-imaging"})
        return {"policy_ref": f"{MRI_CASE.policy_id}/{version}/c1-imaging", "policy_text": item.value["text"]}

    def draft(state: RetainState) -> dict[str, Any]:
        append_entry(audit_path, "draft_created", {"case_id": state["case_id"], "draft_version": "1"})
        return {"draft": model.invoke("draft").content}

    builder = StateGraph(RetainState)
    builder.add_node("recall", recall)
    builder.add_node("draft", draft)
    builder.add_edge(START, "recall")
    builder.add_edge("recall", "draft")
    builder.add_edge("draft", END)
    saver = SqliteSaver(sqlite3.connect(str(tmp / "cp.sqlite"), check_same_thread=False))
    graph = builder.compile(checkpointer=saver, store=store)
    cfg = {"configurable": {"thread_id": thread}}
    graph.invoke({"case_id": MRI_CASE.case_id}, cfg)

    def census() -> dict[str, Any]:
        history = list(graph.get_state_history(cfg))
        entries = read_entries(audit_path)
        return {"snapshots": len(history), "snapshots_with_policy_text": sum(1 for h in history if h.values.get("policy_text")),
                "store_item_present": store.get((*POLICY_ROOT, "v2"), "c1-imaging") is not None, "audit_entries": len(entries),
                "audit_contains_policy_text": any("fictional clause" in str(e.refs) for e in entries), "audit_chain_ok": verify_chain(audit_path)[0]}

    before = census()
    store.delete((*POLICY_ROOT, "v2"), "c1-imaging")
    after_store_delete = census()
    saver.delete_thread(thread)
    after_thread_delete = census()
    observed = {"before": before, "after_store_delete": after_store_delete, "after_delete_thread": after_thread_delete}
    met = (before["snapshots_with_policy_text"] >= 1 and before["store_item_present"] and before["audit_entries"] == 2 and not before["audit_contains_policy_text"]
           and not after_store_delete["store_item_present"] and after_store_delete["snapshots_with_policy_text"] == before["snapshots_with_policy_text"]
           and after_thread_delete["snapshots"] == 0 and after_thread_delete["audit_entries"] == 2 and after_thread_delete["audit_chain_ok"])
    return rec(runs, "e_retention_across_stores", {"checkpointer": "SqliteSaver (file)", "store": "InMemoryStore", "audit": "hash-chained JSONL"}, {"case_id": MRI_CASE.case_id, "case_date": "2026-09-01"},
               expected, observed, met, LIMIT + " Whether and when any of these stores may be deleted is a legal and policy question this run does not address.")


def variant_audit_tamper(runs: Path, tmp: Path) -> RunRecord:
    expected = ("A hash-chained audit log verifies when untouched; editing entry 2's references on disk is detected at seq 2; restoring it verifies again; "
                "deleting the LAST entry is NOT detected by the chain alone (limit: the head hash must be anchored elsewhere).")
    path = tmp / "audit_tamper.jsonl"
    for event in ("policy_retrieved", "draft_created", "review_approved", "notice_sent"):
        append_entry(path, event, {"case_id": MRI_CASE.case_id, "event": event})
    original = path.read_text()
    clean = verify_chain(path)
    lines = original.splitlines()
    path.write_text("\n".join([lines[0], lines[1].replace(MRI_CASE.case_id, "CASE-9999"), *lines[2:]]) + "\n")
    edited = verify_chain(path)
    path.write_text(original)
    restored = verify_chain(path)
    path.write_text("\n".join(lines[:-1]) + "\n")
    truncated = verify_chain(path)
    observed = {"clean": clean, "edited_entry_2": edited, "restored": restored, "last_entry_deleted": truncated, "entries_after_truncation": len(read_entries(path))}
    met = clean == (True, None) and edited == (False, 2) and restored == (True, None) and truncated == (True, None) and len(read_entries(path)) == 3
    return rec(runs, "f_audit_tamper_evidence", {"hash": "sha256 chain, genesis prev_hash of 64 zeros"}, {"entries": 4}, expected, observed, met,
               "A demonstration of chaining, not a compliance control: no signatures, no external anchor, no access control on the file.")


def run(runs: Path = RUNS_DIR) -> list[RunRecord]:
    setup_logging("L5", runs)
    with tempfile.TemporaryDirectory(prefix="l5_") as tmpdir:
        tmp = Path(tmpdir)
        return [variant_thread_vs_store(runs), variant_policy_lookup(runs), variant_semantic(runs), variant_semantic_retired(runs),
                variant_case_isolation(runs), variant_retention(runs, tmp), variant_audit_tamper(runs, tmp)]


if __name__ == "__main__":
    for r in run():
        print(f"{r.variant:36} met={r.expectation_met!s:5} observed={r.observed[:220]}")
