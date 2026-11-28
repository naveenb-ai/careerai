"""
CareerAI Human Ground-Truth Recommendation Evaluator

Evaluates the already-ranked CareerAI recommendations against
human relevance labels stored in:

    data/recommendation_ground_truth.json

Important:
- Missing/skipped ranks are UNKNOWN, not irrelevant.
- Metrics requiring a complete ranking prefix are only calculated
  when ranks 1..K are fully labeled.
- This script does NOT modify CareerAI production code.
"""

import json
import math
import statistics
from pathlib import Path


GROUND_TRUTH = Path("data/recommendation_ground_truth.json")
REPORT_DIR = Path("data/eval_reports")
JSON_REPORT = REPORT_DIR / "human_ground_truth_evaluation.json"
MD_REPORT = REPORT_DIR / "human_ground_truth_evaluation.md"


def load_data():
    with GROUND_TRUTH.open("r", encoding="utf-8") as f:
        return json.load(f)


def rank_map(user):
    """Return {rank: relevance} for labeled recommendations."""
    return {
        item["rank"]: int(item["human_relevance"])
        for item in user["labeled_recommendations"]
    }


def complete_prefix(user, k):
    """True only if ranks 1..K are all explicitly labeled."""
    labels = rank_map(user)
    return all(rank in labels for rank in range(1, k + 1))


def precision_at_k(user, k):
    """
    Conventional Precision@K.

    Only valid when ranks 1..K are completely labeled.
    """
    if not complete_prefix(user, k):
        return None

    labels = rank_map(user)
    return sum(labels[r] for r in range(1, k + 1)) / k


def average_precision_at_k(user, k):
    """
    AP@K for binary relevance.

    Only valid when ranks 1..K are completely labeled.
    Denominator is min(total relevant items in the labeled top-K,
    K), following the standard truncated AP convention.
    """
    if not complete_prefix(user, k):
        return None

    labels = rank_map(user)
    relevant_total = sum(labels[r] for r in range(1, k + 1))

    if relevant_total == 0:
        return 0.0

    hits = 0
    precision_sum = 0.0

    for rank in range(1, k + 1):
        if labels[rank] == 1:
            hits += 1
            precision_sum += hits / rank

    denominator = min(relevant_total, k)
    return precision_sum / denominator


def ndcg_at_k(user, k):
    """
    Binary-relevance nDCG@K.

    Only valid when ranks 1..K are completely labeled.
    """
    if not complete_prefix(user, k):
        return None

    labels = rank_map(user)

    dcg = 0.0
    for rank in range(1, k + 1):
        relevance = labels[rank]
        dcg += relevance / math.log2(rank + 1)

    relevant_total = sum(labels[r] for r in range(1, k + 1))

    ideal_relevances = [1] * min(relevant_total, k)

    idcg = 0.0
    for rank, relevance in enumerate(ideal_relevances, start=1):
        idcg += relevance / math.log2(rank + 1)

    if idcg == 0:
        return 0.0

    return dcg / idcg


def reciprocal_rank(user):
    """
    MRR contribution.

    Only valid when the ranking prefix through the first relevant
    result is completely labeled.

    If rank 1 is unknown, we cannot safely determine the first
    relevant result.
    """
    labels = rank_map(user)

    if 1 not in labels:
        return None

    for rank in range(1, 11):
        if rank not in labels:
            # We cannot know whether an unknown earlier rank is relevant.
            return None

        if labels[rank] == 1:
            return 1.0 / rank

    return 0.0


def mean(values):
    values = [v for v in values if v is not None]
    return statistics.mean(values) if values else None


def median(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def stdev(values):
    values = [v for v in values if v is not None]

    if len(values) < 2:
        return None

    return statistics.stdev(values)


def fmt(value):
    if value is None:
        return "N/A"
    return f"{value:.4f}"


def main():
    data = load_data()
    users = data.get("users", [])

    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    per_user = []

    total_labeled = 0
    total_relevant = 0

    for user in users:
        labels = user.get("labeled_recommendations", [])

        total_labeled += len(labels)
        total_relevant += sum(
            int(item["human_relevance"]) == 1
            for item in labels
        )

        ranks = sorted(item["rank"] for item in labels)

        result = {
            "user_id": user["user_id"],
            "skill_count": len(user.get("user_skills", [])),
            "labeled_count": len(labels),
            "relevant_count": sum(
                int(item["human_relevance"]) == 1
                for item in labels
            ),
            "ranks_labeled": ranks,
            "complete_top_1": complete_prefix(user, 1),
            "complete_top_5": complete_prefix(user, 5),
            "complete_top_10": complete_prefix(user, 10),
            "P@1": precision_at_k(user, 1),
            "P@5": precision_at_k(user, 5),
            "P@10": precision_at_k(user, 10),
            "AP@5": average_precision_at_k(user, 5),
            "AP@10": average_precision_at_k(user, 10),
            "nDCG@5": ndcg_at_k(user, 5),
            "nDCG@10": ndcg_at_k(user, 10),
            "MRR": reciprocal_rank(user),
        }

        flags = []

        if len(labels) < 10:
            flags.append(
                f"incomplete labeling: {len(labels)}/10 recommendations labeled"
            )

        if len(user.get("user_skills", [])) == 0:
            flags.append("no recorded user skills")

        if result["relevant_count"] == len(labels) and len(labels) > 0:
            flags.append("all labeled recommendations marked relevant")

        if flags:
            result["data_quality_flags"] = flags
        else:
            result["data_quality_flags"] = []

        per_user.append(result)

    def collect(metric, condition=None):
        values = []

        for result in per_user:
            if condition is not None and not condition(result):
                continue

            value = result.get(metric)

            if value is not None:
                values.append(value)

        return values

    metrics = {}

    for metric in [
        "P@1",
        "P@5",
        "P@10",
        "AP@5",
        "AP@10",
        "nDCG@5",
        "nDCG@10",
        "MRR",
    ]:
        values = collect(metric)

        metrics[metric] = {
            "mean": mean(values),
            "median": median(values),
            "std": stdev(values),
            "n": len(values),
        }

    # Label coverage
    coverage = []

    for user in users:
        coverage.append(len(user.get("labeled_recommendations", [])) / 10)

    # Dataset-level flags
    dataset_flags = []

    if any(len(u.get("user_skills", [])) == 0 for u in users):
        dataset_flags.append(
            "At least one evaluated user has no recorded skills."
        )

    if any(
        len(u.get("labeled_recommendations", [])) < 10
        for u in users
    ):
        dataset_flags.append(
            "Some recommendation ranks were skipped and therefore remain unknown."
        )

    if len(users) < 10:
        dataset_flags.append(
            "Small human-evaluation sample; results should be treated as descriptive."
        )

    report = {
        "metadata": {
            "ground_truth_file": str(GROUND_TRUTH),
            "evaluation_type": "human-judged offline ranking evaluation",
            "relevance_source": "human_relevance",
            "missing_labels": "excluded as unknown; never treated as irrelevant",
        },
        "dataset": {
            "users": len(users),
            "total_labeled_recommendations": total_labeled,
            "total_relevant_labels": total_relevant,
            "total_irrelevant_labels": total_labeled - total_relevant,
            "mean_label_coverage": mean(coverage),
        },
        "metrics": metrics,
        "per_user": per_user,
        "data_quality_flags": dataset_flags,
    }

    with JSON_REPORT.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    # Markdown report
    lines = []

    lines.append("# CareerAI Human Ground-Truth Recommendation Evaluation")
    lines.append("")
    lines.append("## Dataset")
    lines.append("")
    lines.append(f"- Users evaluated: **{len(users)}**")
    lines.append(f"- Labeled recommendations: **{total_labeled}**")
    lines.append(f"- Relevant labels: **{total_relevant}**")
    lines.append(
        f"- Irrelevant labels: **{total_labeled - total_relevant}**"
    )
    lines.append(
        f"- Mean label coverage: **{mean(coverage):.2%}**"
    )
    lines.append("")
    lines.append(
        "Missing/skipped recommendations are treated as **unknown** and "
        "are never treated as irrelevant."
    )
    lines.append("")

    lines.append("## Aggregate Metrics")
    lines.append("")
    lines.append(
        "| Metric | Mean | Median | Std | Users with valid metric |"
    )
    lines.append("|---|---:|---:|---:|---:|")

    for metric, values in metrics.items():
        lines.append(
            f"| {metric} | {fmt(values['mean'])} | "
            f"{fmt(values['median'])} | {fmt(values['std'])} | "
            f"{values['n']} |"
        )

    lines.append("")
    lines.append("## Per-User Results")
    lines.append("")
    lines.append(
        "| User | Skills | Labeled | Relevant | P@1 | P@5 | "
        "P@10 | AP@5 | AP@10 | nDCG@5 | nDCG@10 | MRR |"
    )
    lines.append(
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"
    )

    for result in per_user:
        lines.append(
            f"| {result['user_id']} | "
            f"{result['skill_count']} | "
            f"{result['labeled_count']} | "
            f"{result['relevant_count']} | "
            f"{fmt(result['P@1'])} | "
            f"{fmt(result['P@5'])} | "
            f"{fmt(result['P@10'])} | "
            f"{fmt(result['AP@5'])} | "
            f"{fmt(result['AP@10'])} | "
            f"{fmt(result['nDCG@5'])} | "
            f"{fmt(result['nDCG@10'])} | "
            f"{fmt(result['MRR'])} |"
        )

    lines.append("")
    lines.append("## Data Quality Notes")
    lines.append("")

    for result in per_user:
        if result["data_quality_flags"]:
            lines.append(
                f"### User {result['user_id']}"
            )

            for flag in result["data_quality_flags"]:
                lines.append(f"- {flag}")

            lines.append("")

    for flag in dataset_flags:
        lines.append(f"- {flag}")

    lines.append("")
    lines.append("## Scientific Interpretation")
    lines.append("")
    lines.append(
        "These results measure agreement between CareerAI's existing "
        "ranking and human-judged relevance among the evaluated "
        "recommendation lists."
    )
    lines.append("")
    lines.append(
        "Because only recommended items were human-labeled, this is not "
        "an exhaustive full-corpus retrieval evaluation over all active "
        "internships. Recall over the complete internship corpus therefore "
        "cannot be established from this dataset alone."
    )
    lines.append("")
    lines.append(
        "Metrics requiring a complete rank prefix are reported only when "
        "all positions from rank 1 through K were explicitly labeled. "
        "Skipped positions are unknown and are not assumed to be "
        "irrelevant."
    )
    lines.append("")
    lines.append(
        "The sample is small and was labeled by a single human reviewer. "
        "Results should therefore be presented as descriptive evaluation "
        "results. Inter-annotator agreement would strengthen future work."
    )

    with MD_REPORT.open("w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    # Console output
    print("=" * 70)
    print("CareerAI Human Ground-Truth Recommendation Evaluation")
    print("=" * 70)

    print()
    print("Dataset")
    print("-" * 70)
    print(f"Users evaluated              : {len(users)}")
    print(f"Labeled recommendations      : {total_labeled}")
    print(f"Relevant labels              : {total_relevant}")
    print(f"Irrelevant labels            : {total_labeled - total_relevant}")
    print(f"Mean label coverage          : {mean(coverage):.2%}")

    print()
    print("Aggregate Metrics")
    print("-" * 70)

    for metric, values in metrics.items():
        print(
            f"{metric:10} mean={fmt(values['mean'])} "
            f"median={fmt(values['median'])} "
            f"std={fmt(values['std'])} "
            f"n={values['n']}"
        )

    print()
    print("Per-User")
    print("-" * 70)

    for result in per_user:
        print(
            f"User {result['user_id']:>2}: "
            f"skills={result['skill_count']:>2}, "
            f"labeled={result['labeled_count']:>2}/10, "
            f"relevant={result['relevant_count']:>2}, "
            f"P@5={fmt(result['P@5'])}, "
            f"nDCG@5={fmt(result['nDCG@5'])}, "
            f"MRR={fmt(result['MRR'])}"
        )

        for flag in result["data_quality_flags"]:
            print(f"         FLAG: {flag}")

    print()
    print("Reports written to:")
    print(f"  {JSON_REPORT}")
    print(f"  {MD_REPORT}")

    print()
    print("=" * 70)
    print("Evaluation complete.")
    print("=" * 70)


if __name__ == "__main__":
    main()