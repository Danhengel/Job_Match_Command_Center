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

## Optional AI review mode
Set server-side `OPENAI_API_KEY`, `CAREER_AI_MODEL` (a Responses API model supporting strict structured outputs), and `CAREER_AI_OWNER_ID` (the internal numeric ID of the authorized account). Do not expose these in client variables or commit credentials. Paid requests are disabled unless all are configured. The user explicitly selects Create AI resume draft for an existing wishlist application. The server sends resume text and job details to OpenAI with store=false. The model proposes an index permutation; deterministic validation requires every source line once and keeps all non-bullet lines and bullet runs in their original sections. The full text is exported as a plain PDF, not the original layout. PDF extraction may split bullets, so review the draft before use. No automatic employer submission. Tests cover permutations and chronology; live model integration and rendered PDF remain to be tested.

## Application submission review
Migration 0018 adds an application-scoped approval record. A signed-in applicant reviews the current full resume, employer, live posting, work location and verified annual base salary, then approves the draft for manual submission. Resume/job content fingerprints and salary floor invalidate stale approvals. The applicant opens the employer link and completes the form; CareerNavIQ does not send data to an employer or automate browser entry yet. Only an explicit user report with a confirmation reference is recorded as a user-confirmed submission; this is not independent employer verification. Existing manually tracked stages remain separate. Screening-answer storage, permitted ATS integration, and verified receipt ingestion are future work. Apply migrations and validate with CI before any deployment.

## Screening preparation
Migration 0019 adds private account-scoped approved reference preferences. Relocation, travel, notice period, and work arrangement are optional, explicitly selected by the applicant, editable and removable. They are never automatically mapped to an employer question or sent externally. The submission review can request public Greenhouse question previews using its documented read-only Job Board API for standard US-hosted posting URLs. Other ATS hosts are classified for manual handling; this is not a submission integration. The preview uses a fixed API hostname, no redirects, bounded response size and plain-text labels. Employer forms may contain additional questions. No passwords, demographic responses, tax IDs or legal attestations are collected by this feature.

## Conversational assistant
The dashboard includes an authenticated read-only chat panel. Natural-language questions are routed deterministically to stored matches, application stages, upcoming interviews, account-wide recruiter follow-ups, saved search status, or a daily snapshot. Match suggestions use a 70% threshold, exclude inactive postings and known below-floor salaries, and identify remote-reported versus non-remote roles; they do not confirm location or work eligibility. Results are explicitly stored data, not a new search. No external LLM call is needed, chat history remains in the browser session, and action requests link to existing workflow controls rather than executing writes. This is not yet an autonomous conversational agent. Test command routing, ownership isolation, and frontend build before deployment.
