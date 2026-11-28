#!/usr/bin/env python3
"""CareerAI recommendation evaluator: Precision@5, Recall@5, MAP@5, latency.

IMPORTANT: This script requires real relevance labels. It never invents them.
"""
from __future__ import annotations
import argparse, json, math, statistics, time
from pathlib import Path
from typing import Any
import requests

API_URL = "http://127.0.0.1:8000/api/recommendations"  # CHANGE if needed
PAYLOAD_TEMPLATE = {"user_id": "{user_id}"}             # CHANGE if needed
K = 5
BEARER_TOKEN = None
TIMEOUT_SECONDS = 60


def norm(x: Any) -> str:
    return str(x).strip()


def payload_for(user_id: Any) -> dict[str, Any]:
    return {k: (user_id if v == "{user_id}" else v) for k, v in PAYLOAD_TEMPLATE.items()}


def extract_ids(body: Any) -> list[Any]:
    if isinstance(body, list):
        items = body
    elif isinstance(body, dict):
        items = next((body[k] for k in ("recommendations", "data", "results", "items")
                      if isinstance(body.get(k), list)), None)
        if items is None:
            raise ValueError("No recommendation list found; expected recommendations/data/results/items")
    else:
        raise ValueError("Unexpected API response format")

    ids = []
    for item in items:
        if isinstance(item, dict):
            iid = next((item[k] for k in ("internship_id", "internshipId", "id") if k in item), None)
            if iid is None and isinstance(item.get("internship"), dict):
                iid = item["internship"].get("id")
            if iid is not None:
                ids.append(iid)
        elif isinstance(item, (int, str)):
            ids.append(item)
    if not ids:
        raise ValueError("No internship IDs found in recommendation response")
    return ids[:K]


def p_at_k(recs, relevant, k=K):
    top = [norm(x) for x in recs[:k]]
    return sum(x in relevant for x in top) / k if top else 0.0


def r_at_k(recs, relevant, k=K):
    if not relevant:
        return 0.0
    top = [norm(x) for x in recs[:k]]
    return sum(x in relevant for x in top) / len(relevant)


def ap_at_k(recs, relevant, k=K):
    if not relevant:
        return 0.0
    hits = 0
    total = 0.0
    seen = set()
    for rank, x in enumerate([norm(x) for x in recs[:k]], 1):
        if x in seen:
            continue
        seen.add(x)
        if x in relevant:
            hits += 1
            total += hits / rank
    return total / min(len(relevant), k)


def percentile(values, p):
    values = sorted(values)
    if not values:
        return 0.0
    if len(values) == 1:
        return values[0]
    pos = (len(values) - 1) * p
    lo, hi = math.floor(pos), math.ceil(pos)
    if lo == hi:
        return values[lo]
    return values[lo] + (values[hi] - values[lo]) * (pos - lo)


def load_cases(path: Path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("Ground truth must be a JSON list")
    for i, c in enumerate(data, 1):
        if "user_id" not in c or "relevant_internship_ids" not in c:
            raise ValueError(f"Case {i} needs user_id and relevant_internship_ids")
        if not isinstance(c["relevant_internship_ids"], list) or not c["relevant_internship_ids"]:
            raise ValueError(f"Case {i} has no valid relevance labels")
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ground-truth", default="data/recommendation_ground_truth.json")
    ap.add_argument("--url", default=API_URL)
    ap.add_argument("--token", default=BEARER_TOKEN)
    ap.add_argument("--output", default="recommendation_performance_report.json")
    args = ap.parse_args()

    gt = Path(args.ground_truth)
    if not gt.exists():
        raise SystemExit(f"Ground-truth file not found: {gt}\nCreate it with REAL relevance labels; do not invent labels.")

    cases = load_cases(gt)
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    if args.token:
        headers["Authorization"] = f"Bearer {args.token}"

    rows, latencies = [], []
    session = requests.Session()

    for n, case in enumerate(cases, 1):
        uid = case["user_id"]
        relevant = {norm(x) for x in case["relevant_internship_ids"]}
        start = time.perf_counter()
        try:
            r = session.post(args.url, json=payload_for(uid), headers=headers, timeout=TIMEOUT_SECONDS)
            elapsed = time.perf_counter() - start
            r.raise_for_status()
            recs = extract_ids(r.json())
            p, rec, ap5 = p_at_k(recs, relevant), r_at_k(recs, relevant), ap_at_k(recs, relevant)
            latencies.append(elapsed)
            rows.append({"user_id": uid, "top5": recs, "relevant": sorted(relevant),
                         "hits_at_5": len(set(map(norm, recs)) & relevant),
                         "precision_at_5": p, "recall_at_5": rec, "ap_at_5": ap5,
                         "response_time_seconds": elapsed, "status": "success"})
            print(f"[{n}/{len(cases)}] user={uid}: P@5={p:.4f} R@5={rec:.4f} AP@5={ap5:.4f} latency={elapsed:.4f}s")
        except Exception as e:
            rows.append({"user_id": uid, "status": "error", "error": str(e)})
            print(f"[{n}/{len(cases)}] user={uid}: ERROR: {e}")

    ok = [x for x in rows if x["status"] == "success"]
    if not ok:
        raise SystemExit("No successful evaluation cases. Check endpoint, payload, auth, and response format.")

    p = statistics.mean(x["precision_at_5"] for x in ok)
    rec = statistics.mean(x["recall_at_5"] for x in ok)
    mp = statistics.mean(x["ap_at_5"] for x in ok)
    report = {
        "evaluation": {"k": K, "total_cases": len(cases), "successful_cases": len(ok),
                        "failed_cases": len(cases)-len(ok), "api_url": args.url,
                        "ground_truth_type": "externally supplied relevance labels"},
        "metrics": {"precision_at_5": p, "recall_at_5": rec, "map_at_5": mp},
        "response_time_seconds": {"mean": statistics.mean(latencies), "median": statistics.median(latencies),
                                   "p95": percentile(latencies, .95), "min": min(latencies), "max": max(latencies),
                                   "sample_count": len(latencies)},
        "case_results": rows,
    }
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("\n=== CAREERAI RECOMMENDATION PERFORMANCE ===")
    print(f"Precision@5 : {p:.4f}")
    print(f"Recall@5    : {rec:.4f}")
    print(f"MAP@5       : {mp:.4f}")
    print(f"Mean time   : {statistics.mean(latencies):.4f} s")
    print(f"Median time : {statistics.median(latencies):.4f} s")
    print(f"P95 time    : {percentile(latencies, .95):.4f} s")
    print("\nLaTeX row:")
    print(f"CareerAI (Ours) & {p:.2f} & {rec:.2f} & {mp:.2f} & {statistics.mean(latencies):.2f} \\")
    print(f"\nFull report: {out}")


if __name__ == "__main__":
    main()
