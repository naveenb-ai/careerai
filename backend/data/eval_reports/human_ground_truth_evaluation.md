# CareerAI Human Ground-Truth Recommendation Evaluation

## Dataset

- Users evaluated: **6**
- Labeled recommendations: **55**
- Relevant labels: **49**
- Irrelevant labels: **6**
- Mean label coverage: **91.67%**

Missing/skipped recommendations are treated as **unknown** and are never treated as irrelevant.

## Aggregate Metrics

| Metric | Mean | Median | Std | Users with valid metric |
|---|---:|---:|---:|---:|
| P@1 | 0.8333 | 1.0000 | 0.4082 | 6 |
| P@5 | 0.9600 | 1.0000 | 0.0894 | 5 |
| P@10 | 0.9250 | 1.0000 | 0.1500 | 4 |
| AP@5 | 0.9775 | 1.0000 | 0.0503 | 5 |
| AP@10 | 0.9684 | 1.0000 | 0.0632 | 4 |
| nDCG@5 | 0.9912 | 1.0000 | 0.0198 | 5 |
| nDCG@10 | 0.9873 | 1.0000 | 0.0254 | 4 |
| MRR | 1.0000 | 1.0000 | 0.0000 | 5 |

## Per-User Results

| User | Skills | Labeled | Relevant | P@1 | P@5 | P@10 | AP@5 | AP@10 | nDCG@5 | nDCG@10 | MRR |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0 | 6 | 3 | 0.0000 | N/A | N/A | N/A | N/A | N/A | N/A | N/A |
| 4 | 10 | 10 | 10 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| 5 | 10 | 10 | 10 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| 3 | 1 | 9 | 9 | 1.0000 | 1.0000 | N/A | 1.0000 | N/A | 1.0000 | N/A | 1.0000 |
| 9 | 0 | 10 | 10 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| 2 | 15 | 10 | 7 | 1.0000 | 0.8000 | 0.7000 | 0.8875 | 0.8736 | 0.9558 | 0.9493 | 1.0000 |

## Data Quality Notes

### User 1
- incomplete labeling: 6/10 recommendations labeled
- no recorded user skills

### User 4
- all labeled recommendations marked relevant

### User 5
- all labeled recommendations marked relevant

### User 3
- incomplete labeling: 9/10 recommendations labeled
- all labeled recommendations marked relevant

### User 9
- no recorded user skills
- all labeled recommendations marked relevant

- At least one evaluated user has no recorded skills.
- Some recommendation ranks were skipped and therefore remain unknown.
- Small human-evaluation sample; results should be treated as descriptive.

## Scientific Interpretation

These results measure agreement between CareerAI's existing ranking and human-judged relevance among the evaluated recommendation lists.

Because only recommended items were human-labeled, this is not an exhaustive full-corpus retrieval evaluation over all active internships. Recall over the complete internship corpus therefore cannot be established from this dataset alone.

Metrics requiring a complete rank prefix are reported only when all positions from rank 1 through K were explicitly labeled. Skipped positions are unknown and are not assumed to be irrelevant.

The sample is small and was labeled by a single human reviewer. Results should therefore be presented as descriptive evaluation results. Inter-annotator agreement would strengthen future work.