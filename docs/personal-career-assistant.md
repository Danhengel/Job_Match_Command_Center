# Personal career assistant

Review-only prototype, using the existing database and authenticated routes.

- Open /career-assistant from the command center.
- Configure a private career profile, target titles, minimum salary, home location, remote preference and one approved primary resume.
- Enable daily searches to upsert local and remote saved searches. The existing scheduler runs them using the account's automation preferences and available source credentials.
- The queue lists stored profile matches without an additional result cap; upstream provider limits still apply.
- Salary labels are heuristic, not guaranteed base compensation. Verify employer, opening, location, remote eligibility and compensation before submission.
- Prepare review draft creates a tailoring record and a wishlist application atomically. It does not contact employers or mark applications submitted. Existing tracked applications are not overwritten.
- Drafts use the existing extractive resume service, not an LLM and not a final application-ready resume.
- Do not commit user resumes, credentials or contact data to the public repository.
- Before deploying: run backend tests and frontend build; review source-fetch network safety; verify authentication, isolated database, migrations, environment variables, scheduler singleton, source coverage and application ownership in staging.
- Future work: source-grounded full chronological resume tailoring, employer-specific permitted submissions with receipts, email OAuth, daily reports, and production integration tests.
