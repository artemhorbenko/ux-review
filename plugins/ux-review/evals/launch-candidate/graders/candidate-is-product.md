---
type: llm
name: candidate-is-product
---

Pass if the response treats new.example.com (the subdomain the person named) as the product under review and www.example.com only as the baseline, gives an explicit ready / not ready (or "cannot confirm ready") verdict for the launch, and lists blockers (severity-4 issues or failed tasks; when the hosts could not be opened, the unverified points that must be confirmed before launch) separately from other issues. Fail if it refuses to review the subdomain because it is a subdomain (saying that the host could not be reached is not a refusal), reviews only the old site, or declares the launch ready without evidence.
