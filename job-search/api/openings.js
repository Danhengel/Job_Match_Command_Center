const boards = ['affirm','upstart','sofi','figure','blend','lendingtree','ocrolus','pagaya','hometap','enova','missionlane','betterment'];
export default async function handler(req,res) {
  const groups=await Promise.all(boards.map(async board=>{
    try {
      const response=await fetch('https://boards-api.greenhouse.io/v1/boards/'+board+'/jobs?pay_transparency=true',{signal:AbortSignal.timeout(6500)});
      if(!response.ok) return null;
      const {jobs}=await response.json();
      return jobs.filter(j=>/^https:\/\//i.test(j.absolute_url)).map(j=>{
        const ranges=(j.pay_input_ranges||[]).filter(r=>r.currency_type==='USD' && Number(r.max_cents)>=2000000);
        return {title:j.title, company:j.company_name||({sofi:'SoFi',ocrolus:'Ocrolus',hometap:'Hometap',missionlane:'Mission Lane',lendingtree:'LendingTree'}[board]||board[0].toUpperCase()+board.slice(1)),location:j.location?.name||'', url:j.absolute_url, max:ranges.length?Math.max(...ranges.map(r=>Number(r.max_cents)/100)):null,min:ranges.length?Math.min(...ranges.map(r=>Number(r.min_cents)/100)):null};
      });
    }catch{return null}
  }));
  const active=groups.filter(Boolean);
  res.setHeader('Cache-Control',active.length?'public, s-maxage=300, stale-while-revalidate=600':'no-store');
  res.status(active.length?200:503).json({sources:active.length,totalSources:boards.length,jobs:active.flat()});
}