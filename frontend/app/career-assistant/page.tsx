"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, downloadApi } from "@/lib/api";

type Profile = { id: number; name: string };
type Job = {job_id:number; title:string; company:string; location:string; remote:boolean; salary:string; score:number; state:string; freshness:string; application_id:number|null; tailoring_id:number|null; application_status:string|null; full_draft:boolean};
type ChatResult={intent:string;answer:string;items:{title:string;detail:string;href:string}[];links:{label:string;href:string}[]};
type Queue = {salary_floor:number|null; primary_resume_ready:boolean; ai_enabled:boolean; items:Job[]};
const labels: Record<string,string> = {tracked:"Already tracked",closed:"Closed or stale",below_floor:"Below salary floor",verify_salary:"Verify base salary",review_location_and_opening:"Review location and opening"};
export default function CareerAssistant(){
  const [profiles,setProfiles]=useState<Profile[]>([]);
  const [profile,setProfile]=useState(0);
  const [queue,setQueue]=useState<Queue|null>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [floor,setFloor]=useState(70);
  const [filter,setFilter]=useState("all");
  const [message,setMessage]=useState("");
  const [chatBusy,setChatBusy]=useState(false);
  const [chatError,setChatError]=useState("");
  const [chat,setChat]=useState<{question:string;result:ChatResult}[]>([]);
  useEffect(()=>{setChat([]);setChatError("");setMessage("")},[profile]);
  async function ask(question:string){
    if(!profile||!question.trim()||chatBusy)return;
    setChatBusy(true);setChatError("");setMessage("");
    try{const result:ChatResult=await api("/api/assistant-chat",{method:"POST",body:JSON.stringify({profile_id:profile,message:question.trim()})});setChat(old=>[...old.slice(-9),{question,result}])}
    catch(e){setChatError(e instanceof Error?e.message:"Assistant unavailable")}
    finally{setChatBusy(false)}
  }
  useEffect(()=>{let active=true;api("/api/profiles").then((data:Profile[])=>{if(active){setProfiles(data);setProfile(data[0]?.id||0)}}).catch((e:Error)=>{if(active)setError(e.message)});return()=>{active=false}},[]);
  async function load(id:number, score:number){
    setBusy(true);setError("");setQueue(null);
    try{setQueue(await api("/api/career-assistant/queue/"+id+"?score_floor="+score))}
    catch(e){setError(e instanceof Error?e.message:"Unable to load queue")}
    finally{setBusy(false)}
  }
  useEffect(()=>{if(profile)void load(profile,floor)},[profile,floor]);
  async function enableDaily(){
    setBusy(true);setError("");setNotice("");
    try{const result=await api("/api/career-assistant/daily-searches/"+profile,{method:"POST"});setNotice(result.searches.length+" daily searches configured. Timing follows automation preferences.")}
    catch(e){setError(e instanceof Error?e.message:"Unable to configure searches")}
    finally{setBusy(false)}
  }
  async function prepare(job:Job){
    setBusy(true);setError("");
    try{await api("/api/career-assistant/prepare/"+profile+"/"+job.job_id,{method:"POST"});await load(profile,floor)}
    catch(e){setError(e instanceof Error?e.message:"Unable to prepare draft")}
    finally{setBusy(false)}
  }
  async function generateAI(job:Job){
    setBusy(true);setError("");setNotice("");
    try{await api("/api/career-assistant/ai-draft/"+profile+"/"+job.job_id,{method:"POST"});await load(profile,floor);setNotice("Full resume review draft saved. No application submitted.")}
    catch(e){setError(e instanceof Error?e.message:"AI draft failed")}
    finally{setBusy(false)}
  }
  async function download(id:number, full:boolean){
    try{await downloadApi((full?"/api/career-assistant/ai-draft/":"/api/tailoring/")+id+"/download.pdf","review-draft-"+id+".pdf")}
    catch(e){setError(e instanceof Error?e.message:"Unable to download draft")}
  }
  const items=queue?.items.filter(j=>filter==="all"|| (filter==="remote"?j.remote:!j.remote))||[];
  return <main>
    <header><p>PERSONAL CAREER COMMAND CENTER</p><h1>Career assistant</h1><p>Review matches, prepare evidence-based drafts and track opportunities. No application is submitted from this page.</p></header>
    <div className="row wrap"><Link className="button secondary" href="/jobs">Find jobs</Link><Link className="button secondary" href="/applications">Application tracker</Link><Link className="button secondary" href="/screening-answers">Screening preferences</Link><Link className="button secondary" href="/getting-started">Install application assistant</Link></div>
    <section className="executive-panel">
      <h2>Ask your career assistant</h2>
      <p>Ask about saved career records. Chat is read-only and does not start searches or submit applications.</p>
      <div className="row wrap">{["Give me my daily briefing","Show me remote jobs","Which jobs have I applied to?","Upcoming interviews","Daily search status","Recruiter follow-ups"].map(q=><button className="button secondary" key={q} disabled={!profile||chatBusy} onClick={()=>ask(q)}>{q}</button>)}</div>
      <div aria-live="polite">{chat.map((entry,i)=><article key={i} className="executive-panel"><p><strong>You:</strong> {entry.question}</p><p><strong>CareerNavIQ:</strong> {entry.result.answer}</p>{entry.result.items.map((item,n)=><div key={n}><Link href={item.href}>{item.title}</Link><p>{item.detail}</p></div>)}<div className="row wrap">{entry.result.links.map(l=><Link key={l.href} href={l.href}>{l.label}</Link>)}</div></article>)}</div>
      {chatError&&<p role="alert">{chatError}</p>}
      <form onSubmit={e=>{e.preventDefault();void ask(message)}}><label>Ask a career question<input value={message} maxLength={1000} onChange={e=>setMessage(e.target.value)} placeholder="What should I do next?" /></label><button className="button" disabled={!profile||chatBusy||!message.trim()} type="submit">{chatBusy?"Checking…":"Ask assistant"}</button></form>
    </section>
    <section className="executive-panel">
      <div className="row wrap">
        <label>Career profile <select value={profile} disabled={busy||chatBusy} onChange={e=>setProfile(Number(e.target.value))}>{profiles.length===0&&<option value={0}>No profile</option>}{profiles.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
        <label>Minimum match <select value={floor} disabled={busy} onChange={e=>setFloor(Number(e.target.value))}>{[0,55,70,85].map(n=><option key={n} value={n}>{n}%</option>)}</select></label>
        <label>Work arrangement <select value={filter} onChange={e=>setFilter(e.target.value)}><option value="all">All</option><option value="remote">Remote</option><option value="local">Non-remote</option></select></label>
        <button className="button" disabled={busy||!profile} onClick={()=>load(profile,floor)}>Refresh matches</button>
        <button className="button secondary" disabled={busy||!profile} onClick={enableDaily}>Enable daily searches</button>
      </div>
      {error&&<p role="alert">{error}</p>}
      {notice&&<p role="status">{notice}</p>}
      {busy&&<p role="status">Working…</p>}
      {queue&&<><p>Salary floor: {queue.salary_floor?"$"+queue.salary_floor.toLocaleString():"Not configured"} · {items.length} stored matches</p>
        {!queue.primary_resume_ready&&<p>Upload and designate one approved master resume before preparing drafts.</p>}
        <p>{queue.ai_enabled?"AI drafting is enabled. Selecting AI draft sends your approved resume text and the job description to OpenAI for relevance-based bullet ordering. Review the result before use.":"AI drafting is not configured for this account."}</p>
        <p>Salary and location information may be incomplete. Confirm base compensation, eligibility and job availability before submitting.</p>
        {items.length===0&&<p>No matching stored jobs. Run a job search first.</p>}
        {items.map(job=><article key={job.job_id} className="executive-panel">
          <h2>{job.title}</h2><p>{job.company} · {job.location||"Location unspecified"} · {job.remote?"Remote reported":"Non-remote or unspecified"}</p>
          <p>{job.score}% match · {labels[job.state]||job.state} · {job.salary||"Salary not disclosed"}</p>
          <p>Opening status: {job.freshness||"Unverified"}</p>
          <div className="row wrap">{job.application_id?<Link className="button secondary" href={"/applications/"+job.application_id}>Tracked opportunity</Link>:<button className="button" disabled={busy||!queue.primary_resume_ready||["closed","below_floor"].includes(job.state)} onClick={()=>prepare(job)}>Prepare review draft</button>}
          {queue.ai_enabled&&queue.primary_resume_ready&&job.application_status==="wishlist"&&!job.full_draft&&<button className="button" disabled={busy} onClick={()=>generateAI(job)}>Create AI resume draft</button>}
          {job.application_id&&job.full_draft&&<Link className="button secondary" href={"/applications/"+job.application_id}>Review application submission</Link>}
          {job.tailoring_id&&<button className="button secondary" onClick={()=>download(job.tailoring_id!,job.full_draft)}>{job.full_draft?"Download full resume draft":"Download review PDF"}</button>}</div>
        </article>)}</>}
    </section>
  </main>
}
