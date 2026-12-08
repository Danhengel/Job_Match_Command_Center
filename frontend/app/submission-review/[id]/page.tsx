"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect,useState } from "react";
import { api } from "@/lib/api";
type Review={state:string;approval_pending:boolean;application_status:string;company:string;title:string;location:string;salary:string;salary_floor:number|null;employer_url:string|null;confirmed_base_salary:number|null;confirmation_reference:string|null};
type Question={label:string;required:boolean;field_types:string[];options:string[]};
type Preview={provider:string;state:string;questions:Question[]};
export default function SubmissionReview(){
 const {id}=useParams<{id:string}>();
 const [data,setData]=useState<Review|null>(null);
 const [salary,setSalary]=useState("");
 const [reviewed,setReviewed]=useState(false);
 const [reference,setReference]=useState("");
 const [submitted,setSubmitted]=useState(false);
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState("");
 const [preview,setPreview]=useState<Preview|null>(null);
 const [checking,setChecking]=useState(false);
 async function checkQuestions(){setChecking(true);setError("");try{setPreview(await api("/api/screening/questions/"+id))}catch(e){setError(e instanceof Error?e.message:"Unable to retrieve questions")}finally{setChecking(false)}}
 async function load(){const r=await api("/api/submission-review/"+id);setData(r);setSalary(r.confirmed_base_salary?String(r.confirmed_base_salary):"")}
 useEffect(()=>{if(id)load().catch(e=>setError(e.message))},[id]);
 async function openApproved(){
  setBusy(true);setError("");
  try{const result=await api("/api/submission-review/"+id+"/handoff",{method:"POST"});window.location.assign(result.employer_url)}
  catch(e){setError(e instanceof Error?e.message:"Application no longer ready");await load().catch(()=>{})}
  finally{setBusy(false)}
 }
 async function withdraw(){
  setBusy(true);setError("");
  try{await api("/api/submission-review/"+id+"/withdraw",{method:"POST"});setReviewed(false);await load()}
  catch(e){setError(e instanceof Error?e.message:"Unable to withdraw approval")}
  finally{setBusy(false)}
 }
 async function act(kind:"approve"|"receipt"){
  setBusy(true);setError("");
  try{await api("/api/submission-review/"+id+"/"+kind,{method:"POST",body:JSON.stringify(kind==="approve"?{confirmed_base_salary:Number(salary),reviewed}:{confirmation_reference:reference,submitted})});await load()}
  catch(e){setError(e instanceof Error?e.message:"Request failed")}
  finally{setBusy(false)}
 }
 return <main><Link href="/career-assistant">Back to assistant</Link><h1>Application submission review</h1>
 {error&&<p role="alert">{error}</p>}
 {!data&&!error&&<p>Loading…</p>}
 {data&&<section className="executive-panel"><h2>{data.title}</h2><p>{data.company} · {data.location}</p>
 <p>Published salary: {data.salary||"Not disclosed"} · Minimum: {data.salary_floor?"$"+data.salary_floor.toLocaleString():"Not configured"}</p>
 {data.state==="user_confirmed"?<><h3>Submission reported by you</h3><p>Confirmation reference: {data.confirmation_reference}</p><p>Not independently verified by employer integration.</p></>:
 data.application_status!=="wishlist"?<p>Already tracked as {data.application_status}. No additional submission requested.</p>:
 <>{data.state!=="ready"&&<><label>Verified annual base salary (USD)<input type="number" min={data.salary_floor||1} value={salary} onChange={e=>setSalary(e.target.value)}/></label>
 <label><input type="checkbox" checked={reviewed} onChange={e=>setReviewed(e.target.checked)}/> I reviewed the current full resume, verified the employer and live opening, confirmed work location eligibility and base salary.</label>
 <button className="button" disabled={busy||!reviewed||!data.salary_floor||!Number.isInteger(Number(salary))||Number(salary)<data.salary_floor} onClick={()=>act("approve")}>Approve for manual submission</button></>}
 <p><Link href="/screening-answers">Manage approved screening preferences</Link></p>
 <button className="button secondary" disabled={checking} onClick={checkQuestions}>{checking?"Checking…":"Preview employer questions"}</button>
 {preview&&<section><h3>{preview.provider} application</h3><p>{preview.state==="preview"?"Public form preview; additional questions may appear on the employer site.":"Question preview unavailable for this posting. Complete the employer form directly."}</p>{preview.questions.map((q,i)=><div key={i}><strong>{q.label||"Unlabeled field"}{q.required?" (required)":""}</strong>{q.options.length>0&&<p>{q.options.join(" · ")}</p>}</div>)}</section>}
 {data.state!=="ready"&&data.employer_url&&<p><a className="button secondary" href={data.employer_url} target="_blank" rel="noopener noreferrer">Verify employer posting</a></p>}
 {data.state==="ready"&&<p><button className="button" disabled={busy} onClick={openApproved}>Open approved employer posting</button></p>}
 {data.approval_pending&&<p><button className="button secondary" disabled={busy} onClick={withdraw}>Withdraw approval</button></p>}
 {data.state==="ready"&&<><h3>Ready for manual submission</h3><p>The approved employer link is rechecked before opening. Complete the form on the employer site, then return here to record the confirmation. This does not automatically submit your application.</p><label>Employer confirmation reference<input value={reference} maxLength={500} onChange={e=>setReference(e.target.value)}/></label><label><input type="checkbox" checked={submitted} onChange={e=>setSubmitted(e.target.checked)}/> I submitted the application and received confirmation.</label><button className="button" disabled={busy||!submitted||reference.trim().length<5} onClick={()=>act("receipt")}>Record confirmed submission</button></>}
 </>}</section>}
 </main>
}
