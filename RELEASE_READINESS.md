# CareerNavIQ staging release checklist

## Implemented workflow
- Daily saved search, local and nationwide remote job discovery, deduplication, matching, review queue, full evidence-preserving resume drafts.
- One application record per user/job, review tied to current primary resume and job, confirmed minimum salary, one-hour browser package, applicant-reported receipt, seven-day follow-up if no date is set.
- Browser assistant experimental adapters for Greenhouse, Lever, Workday, ADP, iCIMS, Oracle, Rippling and Ashby; UKG opportunity identity only. Download the ZIP artifact from the successful GitHub Actions run, unpack, and load the folder in Chrome/Edge Developer mode. No auto-submit, password handling, CAPTCHA bypass, employer credentials, or unsupported redirect handling.
- Shared Python/JS job identity fixtures, standalone receipt tests, TypeScript/build/test/migration CI and extension packaging.

## Release gates (must be verified before calling production ready)
1. GitHub CI green, Railway API and Vercel preview ready on the same commit.
2. Private authenticated test account: review and export a full resume, confirm all original source lines and readable layout, test wrong-job package rejection, expiration and manual receipt recording. Do not submit a live job as a test.
3. Controlled browser fixtures with synthetic data and actual supported employer forms (only with applicant approval); check no overwrite, no submission, no guessed answers, and actual upload behavior.
4. Verify job search results, master resume, salary floor, Tampa radius/remote eligibility, scheduler runs, source coverage and duplicate records. OFR archive failures are still a coverage gap until repaired.
5. Production domain ownership/DNS, authentication, CORS, secrets, backups, data retention and privacy review, protected staging and environment isolation; promote only a tested production deployment.
6. Recruiter email monitoring needs an authorized mailbox integration (OAuth/scopes, revocation, and confirmed message-to-application mapping). Existing tracker and follow-up notifications work without mailbox access.

Do not represent a prepared draft, a browser fill, or a heuristic confirmation as an actual successful submission. No universal autonomous ATS submission is available; employer APIs may require employer-issued credentials and candidate portals can require manual sign-in or consent. For permitted execution, use verified human-supervised browser workflows or employer-approved APIs, never bypass access controls.
