const $=id=>document.getElementById(id);
const terms='loan servicing, loan operations, lending, credit, commercial banking, mortgage';
let jobs=[], saved=[], shortlist=false, status='Checking employer boards…', loaded=false;
try{saved=JSON.parse(localStorage.getItem('cn-shortlist-v1')||'[]');if(!Array.isArray(saved))saved=[]}catch{saved=[]}
$('q').value=terms;
const money=n=>'$'+n.toLocaleString('en-US');
function render(){
 const words=$('q').value.toLowerCase().split(',').map(s=>s.trim()).filter(Boolean), loc=$('loc').value, floor=Number($('pay').value)||0;
 const query=words.map(w=>'"'+w+'"').join(' OR ');
 const place=loc==='both'?'(Tampa OR remote)':loc==='tampa'?'Tampa FL':loc==='remote'?'remote':'';
 $('indeed').href='https://www.indeed.com/jobs?'+new URLSearchParams({q:[query,loc==='both'?'(remote OR Tampa)':'',floor?money(floor)+'+':''].filter(Boolean).join(' '),l:loc==='tampa'?'Tampa, FL':loc==='remote'?'Remote':''});
 $('google').href='https://www.google.com/search?'+new URLSearchParams({q:'(site:myworkdayjobs.com OR site:greenhouse.io OR site:jobs.lever.co OR site:jobs.ashbyhq.com) ('+(query||'jobs')+') '+place+(floor?' '+money(floor):'')});
 const rows=shortlist?saved:jobs.filter(j=>{
 const t=j.location.toLowerCase(), tampa=/tampa|st\.? petersburg|clearwater|brandon, fl/.test(t), remote=/remote|work from home/.test(t)&&(!/canada|united kingdom|india|mexico|poland|europe|australia/i.test(t)||/united states|\busa?\b/i.test(t));
 return (!words.length||words.some(w=>(j.title+' '+j.company).toLowerCase().includes(w)))&&(loc==='any'||(loc!=='remote'&&tampa)||(loc!=='tampa'&&remote))&&(j.max?j.max>=floor:$('unknown').checked)
 });
 $('filters').hidden=shortlist;$('filters').style.display=shortlist?'none':'';$('reset').hidden=shortlist;
 $('saved').textContent=shortlist?'Back to search':'Shortlist ('+saved.length+')';$('saved').setAttribute('aria-pressed',String(shortlist));$('section').textContent=shortlist?'Your shortlist':'Employer openings';
 $('info').textContent=shortlist?'Saved on this device.':status+(loaded?' · '+rows.length+' matching openings':'');
 const box=$('jobs');box.replaceChildren();
 for(const j of rows){const a=document.createElement('a');a.textContent=j.title;a.href=j.url;a.target='_blank';a.rel='noopener';const meta=document.createElement('small');meta.textContent=[j.company,j.location,j.max?(j.min?money(j.min)+' – ':'Up to ')+money(j.max):'Pay undisclosed'].filter(Boolean).join(' · ');const wrap=document.createElement('div');wrap.append(a,meta);const btn=document.createElement('button');const has=saved.some(x=>x.url===j.url);btn.textContent=has?'Remove':'Save';btn.setAttribute('aria-label',btn.textContent+' '+j.title);btn.onclick=()=>{saved=has?saved.filter(x=>x.url!==j.url):[...saved,j];try{localStorage.setItem('cn-shortlist-v1',JSON.stringify(saved))}catch{status='Browser storage unavailable. Saved roles last for this session.'}render()};const item=document.createElement('article');item.append(wrap,btn);box.append(item)}
 $('count').textContent=rows.length?'':shortlist?'Save an opening to see it here.':loaded?'Try fewer keywords, all locations, or the broader searches above.':'';
}
$('saved').onclick=()=>{shortlist=!shortlist;render()};$('filters').onsubmit=e=>e.preventDefault();$('filters').oninput=render;$('reset').onclick=()=>{$('filters').reset();$('q').value=terms;render()};render();
fetch('/api/openings').then(async r=>{if(!r.ok)throw Error();const d=await r.json();jobs=d.jobs;loaded=true;status=d.sources+' of '+d.totalSources+' employer boards responded';render()}).catch(()=>{status='Employer feeds are unavailable. The broader search links above are ready.';render()});
