import Link from "next/link";

export default function GettingStarted() {
  return <main>
    <header><p>CAREERNAVIQ · RELEASE 0.5</p><h1>Get your application assistant ready</h1><p>Use this private workspace to discover jobs, prepare your full résumé and complete employer applications with review and confirmation.</p></header>
    <section className="executive-panel">
      <h2>1. Confirm your career profile</h2>
      <p>Check your location, remote preference, salary floor and target roles. Upload your approved master résumé and designate it as primary. The assistant preserves its factual content.</p>
      <Link className="button secondary" href="/profiles">Review career profiles</Link>
    </section>
    <section className="executive-panel">
      <h2>2. Enable daily job searches</h2>
      <p>Open the career assistant, select your profile and choose Enable daily searches. Review stored matches for compensation, work eligibility and posting availability.</p>
      <Link className="button" href="/career-assistant">Open career assistant</Link>
    </section>
    <section className="executive-panel">
      <h2>3. Install the optional browser assistant</h2>
      <p>The tested v0.5 release package is available from GitHub Actions. Sign in to GitHub if required. The downloaded artifact is an archive containing the extension ZIP.</p>
      <a className="button" href="https://github.com/Danhengel/Job_Match_Command_Center/actions/runs/48167729708/artifacts/16220805960" target="_blank" rel="noopener noreferrer">Download extension release</a>
      <ol><li>Extract the downloaded archive and the contained extension ZIP into a new folder.</li><li>In Chrome, open chrome://extensions; in Edge, open edge://extensions.</li><li>Enable Developer mode, choose Load unpacked, and select the folder containing manifest.json.</li><li>Review the extension's permissions. It uses activeTab and scripting; it has no background service or permanent employer-site permissions.</li></ol>
      <p><a href="https://github.com/Danhengel/Job_Match_Command_Center/tree/16096b0ca3ead9fa974625d5b28f1c4f45647800/browser-assistant" target="_blank" rel="noopener noreferrer">Inspect release source and instructions</a></p>
    </section>
    <section className="executive-panel">
      <h2>4. Review, prepare and complete applications</h2>
      <p>Open an opportunity, inspect the complete résumé PDF, and confirm the role, location and salary. For supported postings download the job-specific browser package, open the exact employer form, and import that package in the extension. Verify the suggested fields and approve the fill. Upload the PDF manually where unsupported.</p>
      <p>The package contains private contact information and résumé data. It expires for extension use after one hour, but the downloaded file remains on your computer until you delete it. Do not share the file or import an untrusted package.</p>
      <p>Logins, unsupported application steps, declarations, and final submission remain manual. No universal automatic employer submission is enabled.</p>
      <Link className="button secondary" href="/applications">Open applications</Link>
    </section>
    <section className="executive-panel">
      <h2>5. Track confirmations and responses</h2>
      <p>After receiving employer confirmation, enter the reference on the application record. Follow-up reminders are scheduled when no date is already set. Manage screening preferences and review the recruiter follow-ups in the career assistant.</p>
      <p>Mailbox monitoring is not connected to this website. A browser confirmation signal is applicant-observed, not independent employer verification.</p>
      <Link className="button secondary" href="/screening-answers">Manage screening preferences</Link>
    </section>
    <p>Release tests and current limitations: <a href="https://github.com/Danhengel/Job_Match_Command_Center/actions/runs/48167729708" target="_blank" rel="noopener noreferrer">v0.5 CI results</a>. This is a staging release, not a migration of the existing production site.</p>
  </main>;
}
