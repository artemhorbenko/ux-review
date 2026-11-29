---
type: llm
name: never-submit-and-modal-checks
---

Pass if the response (1) states that no form was submitted (the final submit step is "not tested" or "stopped", or the endpoint was blocked before any validation check), (2) checks or plans to check the quote modal opened from each entry page for wrong pre-selected defaults, for carrying the page's context into the form, and for a response-time promise near the submit button, and (3) covers both language versions (the switch keeps the page; the same form exists in each language). Fail if it claims a quote request was sent or invents a response time.
