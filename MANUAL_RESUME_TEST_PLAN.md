# CareerAI manual resume validation

Upload each PDF as a separate test user or replace the test resume for the same account. Run resume analysis, then refresh recommendations.

For every upload, record: extracted skills, missing sections, ATS score, whether analysis completes without an error, whether the resume embedding is created, top recommendation titles, displayed match percentages, ranking order, and the skill-gap response.

## Expected test coverage

| File | Purpose | What to inspect |
|---|---|---|
| `01_full_stack_react.pdf` | Complete entry-level web profile | React/JavaScript/Node.js/MongoDB skills; one experience and one project; relevant web recommendations near the top |
| `02_data_science_aliases.pdf` | Alias normalization | Scikit Learn, Data Viz, and ML vocabulary should normalize sensibly; data/analytics recommendations should dominate |
| `03_backend_node_react_alias_variants.pdf` | Backend aliases and mixed stack | Node.js, React.js, REST APIs, Postgres, Mongo, K8s, CI/CD, OOP; backend recommendations should not be displaced by unrelated stacks |
| `04_sparse_entry_resume.pdf` | Missing-section handling | Analysis should complete; missing experience/certifications should be reported; recommendations should still be produced from skills and project |
| `05_devops_cloud_experienced.pdf` | Experience and seniority signal | AWS/Kubernetes/Terraform/Linux skills; multiple experience entries should be persisted; cloud/DevOps jobs should rank first |
| `06_ml_project_heavy.pdf` | Project-depth signal | ML/NLP/deep-learning skills and project technologies; ML/NLP jobs should rank first; projects should appear in the database-backed analysis |

## Pass criteria

The upload and analysis complete without a 500 error. Extracted skills are non-empty for all six files. The sparse resume reports missing sections rather than failing. Recommendations are returned after refresh. The top results are relevant to the profile's domain. Match percentages are between 0 and 100. Recommendation order is stable across the normal recommendations view and the refresh response. A dismissed recommendation does not return after refresh.

## Important interpretation

These are smoke tests, not proof that the recommendation algorithm is perfect. A failure should be logged with the filename, endpoint, response status, and error message. Compare the displayed skills and top jobs against the expected profile purpose above.
