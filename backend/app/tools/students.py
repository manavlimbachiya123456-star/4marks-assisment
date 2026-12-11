from collections import Counter

from app.tools.common import result


def student_count(db, params, today):
    counts = Counter(s["batch_id"] for s in db.find("students"))
    query = {"_id": params["batch_id"]} if params.get("batch_id") else {}
    batches = sorted(db.find("batches", query), key=lambda b: b["name"])
    rows = [[b["name"], counts[b["_id"]]] for b in batches]
    return result(
        {"students": sum(n for _, n in rows), "batches": len(rows), "batch": params.get("batch_name")},
        ["Batch", "Students"], rows,
    )
