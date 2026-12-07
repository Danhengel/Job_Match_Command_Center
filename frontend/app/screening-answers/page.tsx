"use client";
import Link from "next/link";
import { useEffect,useState } from "react";
import { api } from "@/lib/api";
type Item={key:string;label:string;options:string[];answer:string|null};
export default function ScreeningAnswers(){
 const [items,setItems]=useState<Item[]>([]);
 const [drafts,setDrafts]=useState<Record<string,string>>({});
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState("");
 async function load(){const rows:Item[]=await api("/api/screening/answers");setItems(rows);setDrafts(Object.fromEntries(rows.map(q=>[q.key,q.answer||""])))}
 useEffect(()=>{load().catch(e=>setError(e.message))},[]);
 async function save(key:string,remove=false){
  setBusy(true);setError("");
  try{await api("/api/screening/answers/"+key,remove?{method:"DELETE"}:{method:"PUT",body:JSON.stringify({answer:drafts[key],approved:true})});await load()}
  catch(e){setError(e instanceof Error?e.message:"Could not save preference")}
  finally{setBusy(false)}
 }
 return <main><Link href="/career-assistant">Back to assistant</Link><h1>Approved screening preferences</h1>
 <p>Save only answers you explicitly approve. These are private reference answers, not authorization to send them to an employer. Always verify the exact wording and context of each employer question.</p>
 {error&&<p role="alert">{error}</p>}
 {items.map(q=><section className="executive-panel" key={q.key}><label>{q.label}<select disabled={busy} value={drafts[q.key]||""} onChange={e=>setDrafts({...drafts,[q.key]:e.target.value})}><option value="">Not answered</option>{q.options.map(o=><option key={o} value={o}>{o}</option>)}</select></label>
 <p>Approved answer: {q.answer||"None"}</p>
 <button className="button" disabled={busy||!drafts[q.key]||drafts[q.key]===q.answer} onClick={()=>save(q.key)}>Approve and save</button>{q.answer&&<button className="button secondary" disabled={busy} onClick={()=>save(q.key,true)}>Remove saved answer</button>}</section>)}
 </main>
}
