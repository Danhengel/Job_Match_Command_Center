"use strict";
const allowedHosts = new Set(["boards.greenhouse.io","job-boards.greenhouse.io","job-boards.eu.greenhouse.io","jobs.lever.co","jobs.eu.lever.co"]);
function workdayHost(host) { return /^[a-z0-9-]+\.wd[0-9]+\.myworkdayjobs\.com$/.test(host); }
function postingKey(raw) {
  try {
    if (typeof raw !== "string" || /[\s\\]/.test(raw) || /(?:\/\.{1,2}(?:\/|$)|%2e|%2f|%5c|%25)/i.test(raw.split(/[?#]/)[0])) return null;
    const u = new URL(raw);
    if (u.protocol !== "https:" || u.username || u.password || u.port) return null;
    let path = u.pathname.replace(/\/$/,"");
    const uuid="[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}";
    const one = (name, pattern) => {
      const values=u.searchParams.getAll(name);
      return values.length===1 && pattern.test(values[0]) ? values[0] : null;
    };
    const host=u.hostname;
    if (host==="workforcenow.adp.com") {
      if (!["/mascsr/default/mdf/recruitment/recruitment.html","/mascsr/applicant/mdf/recruitment/postLogin.html"].includes(path)) return null;
      const cid=one("cid",new RegExp("^"+uuid+"$"));
      const job=one("jobId",/^[0-9]{1,24}(?:_[0-9]{1,10})?$/);
      const cc=one("ccId",/^[0-9]+_[0-9]+$/);
      return cid && job && (!u.searchParams.has("ccId") || cc) ? host+"/"+cid.toLowerCase()+"/"+job+"/"+(cc||"") : null;
    }
    if (/^[a-z0-9-]+\.icims\.com$/.test(host)) {
      const m=path.match(/^\/jobs\/([0-9]{1,20})\/[A-Za-z0-9_.%~+-]+\/(?:job|apply)$/);
      return m ? host+"/jobs/"+m[1] : null;
    }
    if (/^[a-z0-9-]+(?:\.[a-z0-9-]+){1,5}\.oraclecloud\.com$/.test(host)) {
      const m=path.match(/^\/hcmUI\/CandidateExperience\/[a-zA-Z-]+\/sites\/([A-Za-z0-9_-]+)\/job\/([A-Za-z0-9_-]+)(?:\/apply)?$/);
      return m ? host+"/"+m[1]+"/job/"+m[2] : null;
    }
    if (host==="recruiting.ultipro.com") {
      const m=path.match(new RegExp("^/([A-Za-z0-9_-]+)/JobBoard/("+uuid+")/(?:Opportunity/)?OpportunityDetail$"));
      const id=one("opportunityId",new RegExp("^"+uuid+"$"));
      return m && id ? host+"/"+m[1].toLowerCase()+"/"+m[2].toLowerCase()+"/"+id.toLowerCase() : null;
    }
    if (host==="ats.rippling.com" || host==="jobs.ashbyhq.com") {
      const middle=host==="ats.rippling.com"?"/jobs/":"/";
      const m=path.match(new RegExp("^/([A-Za-z0-9_-]+)"+middle+"("+uuid+")(?:/apply|/application)?$"));
      return m ? host+"/"+m[1]+"/"+m[2].toLowerCase() : null;
    }
    if (workdayHost(u.hostname)) {
      path = path.replace(/^\/[a-z]{2}-[A-Z]{2}(?=\/)/,"");
      path = path.replace(/\/apply(?:\/(?:applyManually|autofillWithResume|manual))?$/,"");
      if (!/^\/[A-Za-z0-9_-]+\/job\/(?:[A-Za-z0-9_.%~+-]+\/)*[A-Za-z0-9_.%~+-]+_[A-Za-z0-9-]+$/.test(path)) return null;
      return u.hostname+path;
    }
    if (!allowedHosts.has(u.hostname)) return null;
    if (u.hostname.includes("greenhouse")) return /^\/[A-Za-z0-9_-]+\/jobs\/\d+$/.test(path) ? u.hostname+path : null;
    path = path.replace(/\/apply$/,"");
    return /^\/[A-Za-z0-9_-]+\/[0-9a-f-]{36}$/i.test(path) ? u.hostname+path : null;
  } catch { return null; }
}
function supported(raw) {
  if (!postingKey(raw)) return false;
  const u = new URL(raw);
  if (workdayHost(u.hostname)) return /\/apply(?:\/(?:applyManually|autofillWithResume|manual))?\/?$/.test(u.pathname);
  if (u.hostname==="workforcenow.adp.com") return u.pathname.endsWith("/postLogin.html");
  if (u.hostname==="recruiting.ultipro.com") return false; // job identity supported; no verified application route
  if (u.hostname.endsWith(".icims.com") || u.hostname.endsWith(".oraclecloud.com")) return /\/apply\/?$/.test(u.pathname);
  if (u.hostname==="ats.rippling.com" || u.hostname==="jobs.ashbyhq.com") return /\/(?:apply|application)\/?$/.test(u.pathname);
  return u.hostname.includes("greenhouse") || /\/apply\/?$/.test(u.pathname);
}
if (typeof module !== "undefined" && module.exports) module.exports = {postingKey,supported};
