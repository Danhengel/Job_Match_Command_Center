"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { ExecutivePanel, MetricStrip, Notice, PageHeader, SectionHeader } from "@/components/ui";
import { api, downloadApi } from "@/lib/api";

type SavedScreeningAnswer = {key:string;label:string;options:string[];answer:string|null};
type EmployerQuestion = {label:string;required:boolean;field_types:string[];options:string[]};

function comparableLabel(label:string) {
  return label.trim().toLowerCase().replace(/[?!.]+$/, "").replace(/\s+/g, " ");
}

function suggestedAnswer(question:EmployerQuestion, saved:SavedScreeningAnswer[]) {
  // Deliberately use exact question matches only; never infer eligibility,
  // protected demographic information, or answers to ambiguous questions.
  const record = saved.find(a => comparableLabel(a.label) === comparableLabel(question.label));
  if (!record?.answer || !record.options.includes(record.answer)) return null;
  if (question.options?.length) return question.options.includes(record.answer) ? record.answer : null;
  if (question.field_types?.length === 1 && ["input_text","textarea","text"].includes(question.field_types[0])) return record.answer;
  return null;
}

export default function ApplicationDetail() {
  const { id } = useParams<{id:string}>();
  const [d, setD] = useState<any>(null);
  const [pkg, setPkg] = useState<any>(null);
  const [matchExplanation, setMatchExplanation] = useState<any>(null);
  const [checklist, setChecklist] = useState<any>(null);
  const [salaryPlan, setSalaryPlan] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [review, setReview] = useState<any>(null);
  const [reviewError, setReviewError] = useState("");
  const [reviewBusy, setReviewBusy] = useState(false);
  const [confirmedSalary, setConfirmedSalary] = useState("");
  const [reviewed, setReviewed] = useState(false);
  const [screening, setScreening] = useState<any>(null);
  const [savedAnswers, setSavedAnswers] = useState<SavedScreeningAnswer[]>([]);
  const [answerEdits, setAnswerEdits] = useState<Record<string,string>>({});
  const [answersLoaded, setAnswersLoaded] = useState(false);
  const [copyNotice, setCopyNotice] = useState("");

  async function loadAnswers() {
    const rows:SavedScreeningAnswer[] = await api("/api/screening/answers");
    setSavedAnswers(rows);
    setAnswerEdits(Object.fromEntries(rows.map(row => [row.key,row.answer || ""])));
    setAnswersLoaded(true);
  }
  const [receiptReference, setReceiptReference] = useState("");
  const [submitted, setSubmitted] = useState(false);

  async function loadReview() {
    try {
      const result = await api(`/api/submission-review/${id}`);
      setReview(result);
      setConfirmedSalary(result.confirmed_base_salary == null ? "" : String(result.confirmed_base_salary));
      setReviewed(false);
      setReviewError("");
    } catch (e) {
      setReview(null);
      setReviewError(e instanceof Error ? e.message : "Unable to load submission review");
    }
  }

  async function reviewAction(action: () => Promise<void>) {
    setReviewBusy(true); setReviewError("");
    try { await action(); }
    catch (e) { setReviewError(e instanceof Error ? e.message : "Submission review action failed"); }
    finally { setReviewBusy(false); }
  }

  async function load() {
    const app = await api(`/api/applications/${id}`);
    setD(app);
    await loadReview();
    const optionalResults = await Promise.allSettled([
      api(`/api/intelligence/applications/${id}/package`),
      api(`/api/recruiting/applications/${id}/match-explanation`),
      api(`/api/recruiting/applications/${id}/apply-checklist`),
      api(`/api/recruiting/applications/${id}/salary-plan`),
    ]);
    if (optionalResults[0].status === "fulfilled") setPkg(optionalResults[0].value);
    if (optionalResults[1].status === "fulfilled") setMatchExplanation(optionalResults[1].value);
    if (optionalResults[2].status === "fulfilled") setChecklist(optionalResults[2].value);
    if (optionalResults[3].status === "fulfilled") setSalaryPlan(optionalResults[3].value);
  }

  useEffect(() => { setScreening(null); setReceiptReference(""); setSubmitted(false); load().catch((e) => setError(e.message)); }, [id]);

  async function update(values:any) {
    setBusy(true);
    try { await api(`/api/applications/${id}`, { method:"PATCH", body:JSON.stringify(values) }); await load(); }
    catch (e) { setError(e instanceof Error ? e.message : "Update failed"); }
    finally { setBusy(false); }
  }

  async function prep() {
    setBusy(true);
    try { await api(`/api/applications/${id}/interview-prep`, { method:"POST" }); await load(); }
    catch (e) { setError(e instanceof Error ? e.message : "Prep failed"); }
    finally { setBusy(false); }
  }

  async function generatePackage() {
    setBusy(true);
    try { setPkg(await api(`/api/intelligence/applications/${id}/package`, { method:"POST" })); }
    catch (e) { setError(e instanceof Error ? e.message : "Package generation failed"); }
    finally { setBusy(false); }
  }

  async function generateSalaryPlan() {
    setBusy(true); setError("");
    try { setSalaryPlan(await api(`/api/recruiting/applications/${id}/salary-plan`, { method:"POST", body:JSON.stringify({}) })); }
    catch (e) { setError(e instanceof Error ? e.message : "Salary plan failed"); }
    finally { setBusy(false); }
  }

  async function exportPackage() {
    setBusy(true); setError("");
    try { const result = await api(`/api/enterprise/applications/${id}/export`, { method:"POST" }); alert(`Application package manifest created. Export ID: ${result.id}`); }
    catch (e) { setError(e instanceof Error ? e.message : "Export failed"); }
    finally { setBusy(false); }
  }

  async function copy(text:string) { await navigator.clipboard.writeText(text); }

  if (!d) return <ExecutivePanel><p className="eyebrow">OPPORTUNITY PORTFOLIO</p><h2>Loading application…</h2></ExecutivePanel>;
  const p = d.interview_prep;
  const salary = Number(confirmedSalary);
  const salaryValid = Boolean(review?.salary_floor && confirmedSalary.trim() && Number.isInteger(salary) && salary >= review.salary_floor && salary <= 2000000);

  return <>
    <PageHeader
      eyebrow="OPPORTUNITY PORTFOLIO"
      title={d.job.title}
      description={`${d.job.company} · ${d.job.location || "Location not listed"}`}
      actions={<div className="row wrap">
        <Link className="button secondary" href="/applications">Back to portfolio</Link>
        {review?.employer_url ? <a className="button secondary" href={review.employer_url} target="_blank" rel="noopener noreferrer">Original posting</a> : null}
        <button onClick={prep} disabled={busy}>{p ? "Refresh interview prep" : "Generate interview prep"}</button>
      </div>}
    />

    {error ? <Notice title="Application workspace needs attention" tone="error"><p>{error}</p></Notice> : null}

    <MetricStrip
      ariaLabel="Application summary"
      items={[
        { label:"Current stage", value:String(d.status || "Saved").replaceAll("_", " "), detail:"portfolio status" },
        { label:"Alignment", value:d.match_score != null ? `${d.match_score}%` : "—", detail:"evidence-based fit" },
        { label:"ATS preparation", value:d.tailoring?.ats_score ?? "—", detail:d.tailoring ? "tailored résumé" : "no tailored version" },
        { label:"Next action", value:d.next_action || "—", detail:d.next_action ? "recorded priority" : "not set" },
      ]}
    />

    <section className="two-col">
      <ExecutivePanel>
        <SectionHeader eyebrow="APPLICATION MANAGEMENT" title="Portfolio details" description="Keep status, relationship information, next action, and notes current." />
        <label>Status</label>
        <select value={d.status} onChange={(e) => update({ status:e.target.value })}>{["wishlist","applied","recruiter","interview","final","offer","accepted","rejected"].map((x) => <option key={x}>{x}</option>)}</select>
        <label>Recruiter name</label><input defaultValue={d.recruiter_name} onBlur={(e) => update({ recruiter_name:e.target.value })} />
        <label>Recruiter email</label><input defaultValue={d.recruiter_email} onBlur={(e) => update({ recruiter_email:e.target.value })} />
        <label>Next action</label><input defaultValue={d.next_action} onBlur={(e) => update({ next_action:e.target.value })} />
        <label>Notes</label><textarea rows={8} defaultValue={d.notes} onBlur={(e) => update({ notes:e.target.value })} />
      </ExecutivePanel>

      <ExecutivePanel>
        <SectionHeader eyebrow="APPLICATION ASSETS" title="Positioning package" description="Generate or refresh the decision, compensation, and application materials for this opportunity." />
        <p><strong>Résumé:</strong> {d.tailoring?.version_name || "No tailored résumé attached"}</p>
        <p><strong>ATS preparation:</strong> {d.tailoring?.ats_score ?? "Not scored"}</p>
        <div className="row wrap">
          <button onClick={generatePackage} disabled={busy}>{pkg ? "Refresh full package" : "Generate full package"}</button>
          <button className="secondary" onClick={generateSalaryPlan} disabled={busy}>Compensation strategy</button>
          <button className="secondary" onClick={exportPackage} disabled={busy}>Create package manifest</button>
        </div>
      </ExecutivePanel>
    </section>

    <ExecutivePanel>
      <SectionHeader eyebrow="SUBMISSION WORKFLOW" title="Review and submit" description="Prepare your materials, review the employer’s requirements, and record the real submission. No application is sent by this panel." />
      {reviewError ? <Notice title="Submission needs attention" tone="error"><p>{reviewError}</p></Notice> : null}
      {!review ? <button className="secondary" disabled={reviewBusy} onClick={() => void reviewAction(loadReview)}>Load submission review</button> : <>
        <p><strong>Review status:</strong> {review.state === "user_confirmed" ? "Submission reported by applicant" : review.state === "ready" ? "Approved for manual submission" : "Review required"}</p>
        <p><strong>Minimum base salary:</strong> {review.salary_floor ? `${Number(review.salary_floor).toLocaleString()}` : "Not configured"} · <strong>Listed salary:</strong> {review.salary || "Not listed"}</p>
        <div className="row wrap">
          {d.tailoring_id ? <button className="secondary" disabled={reviewBusy} onClick={() => void reviewAction(() => downloadApi(`/api/tailoring/${d.tailoring_id}/download.pdf`, `tailored_resume_${d.tailoring_id}.pdf`))}>Download tailored résumé PDF</button> : <span>No tailored résumé attached.</span>}
          <button className="secondary" disabled={reviewBusy} onClick={() => void reviewAction(async () => { setScreening(await api(`/api/screening/questions/${id}`)); await loadAnswers(); })}>Check employer screening questions</button>
        </div>
        <div>
          <h3>Reusable screening answers</h3>
          <p>Save only answers that are accurate for future applications. Exact matches can be copied into supported employer forms; nothing is sent to an employer.</p>
          {!answersLoaded ? <button className="secondary" disabled={reviewBusy} onClick={() => void reviewAction(loadAnswers)}>Set up reusable answers</button> : savedAnswers.map(row => <div className="prep-item" key={row.key}>
            <label htmlFor={`screening-answer-${row.key}`}>{row.label}</label>
            <select id={`screening-answer-${row.key}`} disabled={reviewBusy} value={answerEdits[row.key] || ""} onChange={e => setAnswerEdits(old => ({...old,[row.key]:e.target.value}))}>
              <option value="">Not selected</option>
              {row.options.map(option => <option key={option} value={option}>{option}</option>)}
            </select>
            <div className="row wrap">
              <button className="secondary" disabled={reviewBusy || !answerEdits[row.key] || answerEdits[row.key] === row.answer} onClick={() => void reviewAction(async () => {
                await api(`/api/screening/answers/${row.key}`, {method:"PUT",body:JSON.stringify({answer:answerEdits[row.key],approved:true})});
                await loadAnswers();
              })}>Save approved answer</button>
              {row.answer ? <button className="secondary" disabled={reviewBusy} onClick={() => void reviewAction(async () => {
                await api(`/api/screening/answers/${row.key}`, {method:"DELETE"}); await loadAnswers();
              })}>Remove saved answer</button> : null}
            </div>
            <p>{row.answer ? `Saved: ${row.answer}` : "No approved answer saved."}</p>
          </div>)}
        </div>
        {copyNotice ? <p role="status">{copyNotice}</p> : null}
        {screening ? <div>
          <h3>Screening questions · {screening.provider}</h3>
          {screening.state === "preview" ? (screening.questions.length ? screening.questions.map((q:EmployerQuestion,i:number) => {
            const suggestion = suggestedAnswer(q,savedAnswers);
            return <div key={i} className="prep-item"><strong>{q.label || "Unlabeled question"}{q.required ? " (required)" : ""}</strong>{q.options?.length ? <p>{q.options.join(" · ")}</p> : null}
              {suggestion ? <div className="row wrap"><span>Approved answer: {suggestion}</span><button className="secondary" disabled={reviewBusy} onClick={() => void reviewAction(async () => { await copy(suggestion); setCopyNotice("Approved answer copied."); })}>Copy answer</button></div> : <p>{q.required ? "Required — answer on employer form." : "No exact approved answer."}</p>}
            </div>;
          }) : <p>No questions returned; check the live employer form.</p>) : <p>Question preview unavailable for this posting. Review the live employer form.</p>}
        </div> : null}
        {review.state === "user_confirmed" ? <p><strong>Recorded confirmation:</strong> {review.confirmation_reference}. Applicant-reported; not independently verified.</p> : d.status === "wishlist" ? <>
          {review.state !== "ready" ? <div>
            <label htmlFor="confirmed-base-salary">Confirmed annual base salary (USD)</label>
            <input id="confirmed-base-salary" type="number" min={review.salary_floor || 1} max={2000000} value={confirmedSalary} onChange={(e) => setConfirmedSalary(e.target.value)} />
            <label><input type="checkbox" checked={reviewed} onChange={(e) => setReviewed(e.target.checked)} /> I reviewed the full résumé, live posting, location, and confirmed base salary.</label>
            <button disabled={reviewBusy || busy || !reviewed || !salaryValid || !d.tailoring_id || !review.employer_url} onClick={() => void reviewAction(async () => {
              await api(`/api/submission-review/${id}/approve`, {method:"POST",body:JSON.stringify({confirmed_base_salary:salary,reviewed:true})});
              await loadReview();
            })}>Approve application for submission</button>
          </div> : <div>
            {review.employer_url ? <a className="button" href={review.employer_url} target="_blank" rel="noopener noreferrer">Open employer application</a> : null}
            {review.browser_package_supported ? <button className="secondary" disabled={reviewBusy || busy} onClick={() => void reviewAction(() => downloadApi(`/api/submission-review/${id}/browser-package`, `careernaviq-application-${id}.json`))}>Download browser assistant package</button> : <p>Browser package unavailable for this posting. Download the full résumé PDF and complete the employer form directly.</p>}
            <p>For supported postings, import this private, one-hour package in the CareerNavIQ browser assistant on the exact job's application page. It contains your account name/email and the full reviewed résumé PDF. Verify the contact details, authorize the fill, then delete the local package when finished. Other platforms require manual submission.</p>
            <p>Complete the employer’s application, upload the approved résumé, and save the confirmation before recording submission here.</p>
            <p>The browser assistant can check for a supported visible confirmation message after you submit. Paste its applicant-observed reference here only after verifying that the correct employer received your application, or enter your actual employer confirmation number/email reference.</p>
            <label htmlFor="submission-receipt">Employer confirmation reference</label>
            <input id="submission-receipt" value={receiptReference} maxLength={500} onChange={(e) => setReceiptReference(e.target.value)} placeholder="Confirmation number or receipt reference" />
            <label><input type="checkbox" checked={submitted} onChange={(e) => setSubmitted(e.target.checked)} /> I actually submitted this application to the employer.</label>
            <button disabled={reviewBusy || busy || !submitted || receiptReference.trim().length < 5} onClick={() => void reviewAction(async () => {
              await api(`/api/submission-review/${id}/receipt`, {method:"POST",body:JSON.stringify({confirmation_reference:receiptReference.trim(),submitted:true})});
              setReceiptReference(""); setSubmitted(false); await load();
            })}>Record confirmed submission</button>
          </div>}
        </> : <p>This opportunity is already beyond the selected stage. Its portfolio stage alone does not verify employer submission.</p>}
      </>}
    </ExecutivePanel>

    {matchExplanation ? <ExecutivePanel>
      <SectionHeader eyebrow="ALIGNMENT EXPLANATION" title={matchExplanation.recommendation} description="A transparent view of the factors contributing to this opportunity score." />
      <div className="score-bars"><span>Title <b>{matchExplanation.details.title}</b></span><span>Keywords <b>{matchExplanation.details.keywords}</b></span><span>Location <b>{matchExplanation.details.location}</b></span><span>Résumé <b>{matchExplanation.details.resume}</b></span></div>
      <div className="two-col"><div><h3>Strengths</h3>{matchExplanation.strengths.map((x:string, i:number) => <p key={i}>✓ {x}</p>)}</div><div><h3>Gaps</h3>{matchExplanation.gaps.map((x:string, i:number) => <p className="warn-text" key={i}>• {x}</p>)}</div></div>
    </ExecutivePanel> : null}

    {checklist ? <ExecutivePanel>
      <SectionHeader eyebrow="APPLICATION READINESS" title="Submission checklist" description="Confirm the core materials before submitting." />
      {checklist.checklist.map((x:any, i:number) => <div className="analytics-row" key={i}><span>{x.item}</span><b>{x.complete ? "Ready" : "Pending"}</b></div>)}
    </ExecutivePanel> : null}

    {salaryPlan ? <ExecutivePanel>
      <SectionHeader eyebrow="COMPENSATION STRATEGY" title="Negotiation framework" description="Use recorded targets and role context to prepare a structured compensation conversation." />
      <MetricStrip items={[
        { label:"Target base", value:salaryPlan.target_base ? `$${salaryPlan.target_base.toLocaleString()}` : "—" },
        { label:"Minimum base", value:salaryPlan.minimum_base ? `$${salaryPlan.minimum_base.toLocaleString()}` : "—" },
        { label:"Target bonus", value:`${salaryPlan.target_bonus_pct}%` },
        { label:"Total comp", value:salaryPlan.total_comp_target ? `$${salaryPlan.total_comp_target.toLocaleString()}` : "—" },
      ]} />
      <h3>Rationale</h3>{salaryPlan.rationale.map((x:string, i:number) => <p key={i}>• {x}</p>)}
      <h3>Negotiation points</h3>{salaryPlan.negotiation_points.map((x:string, i:number) => <p key={i}>• {x}</p>)}
    </ExecutivePanel> : null}

    {pkg ? <ExecutivePanel>
      <SectionHeader eyebrow="APPLICATION PACKAGE" title={pkg.fit_recommendation} description={pkg.fit_summary} />
      <div className="two-col"><div><h3>Strengths</h3>{pkg.strengths.map((x:string, i:number) => <p key={i}>✓ {x}</p>)}</div><div><h3>Gaps to review</h3>{pkg.gaps.map((x:string, i:number) => <p className="warn-text" key={i}>• {x}</p>)}</div></div>
      <h3>Positioning summary</h3><p>{pkg.executive_summary}</p>
      <div className="two-col"><div><h3>Recruiter email</h3><pre className="letter-preview">{pkg.recruiter_email}</pre><button onClick={() => copy(pkg.recruiter_email)}>Copy email</button></div><div><h3>LinkedIn message</h3><pre className="letter-preview">{pkg.linkedin_message}</pre><button onClick={() => copy(pkg.linkedin_message)}>Copy message</button></div></div>
      <h3>30/60/90-day plan</h3>{pkg.plan_30_60_90.map((x:any, i:number) => <div className="prep-item" key={i}><strong>{x.period}</strong><p>{x.focus}</p></div>)}
      <h3>Salary strategy</h3>{pkg.salary_strategy.map((x:string, i:number) => <p key={i}>• {x}</p>)}
    </ExecutivePanel> : null}

    {p ? <ExecutivePanel>
      <SectionHeader eyebrow="INTERVIEW ADVISORY" title="Interview preparation" description="Use these prompts as preparation material and tailor them to the actual conversation." />
      <h3>Opening statement</h3><p>{p.opening_statement}</p>
      <h3>Likely questions</h3>{p.questions.map((q:any, i:number) => <div className="prep-item" key={i}><strong>{q.question}</strong><p>{q.guidance}</p></div>)}
      <h3>STAR story prompts</h3>{p.star_prompts.map((q:any, i:number) => <div className="prep-item" key={i}><strong>{q.theme}</strong><p>{q.prompt}</p>{q.evidence ? <small>Evidence: {q.evidence}</small> : null}</div>)}
      <h3>Questions to ask</h3>{p.questions_to_ask.map((x:string, i:number) => <p key={i}>• {x}</p>)}
      <h3>Negotiation points</h3>{p.negotiation_points.map((x:string, i:number) => <p key={i}>• {x}</p>)}
      <h3>Thank-you email</h3><pre className="letter-preview">{p.thank_you_email}</pre>
    </ExecutivePanel> : null}
  </>;
}
