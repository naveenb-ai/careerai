# CareerAI Recommendation Baseline Comparison

Evaluation population: users 2, 4, 5, and 9.
All 10 candidates per user have human labels.

| Baseline | P@1 | P@5 | P@10 | AP@5 | AP@10 | nDCG@5 | nDCG@10 | MRR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| CareerAI | 1.0000 | 0.9500 | 0.9250 | 0.9719 | 0.9684 | 0.9890 | 0.9873 | 1.0000 |
| Skill-overlap | 1.0000 | 1.0000 | 0.9250 | 1.0000 | 0.9921 | 1.0000 | 0.9978 | 1.0000 |
| Embedding-only | 0.7500 | 0.9000 | 0.9250 | 0.8694 | 0.8927 | 0.9046 | 0.9257 | 0.8333 |
| TF-IDF | 0.6667 | 0.8000 | 0.9000 | 0.8333 | 0.8601 | 0.8836 | 0.9101 | 0.8333 |
| Match-percentage | 1.0000 | 1.0000 | 0.9250 | 1.0000 | 0.9921 | 1.0000 | 0.9978 | 1.0000 |
