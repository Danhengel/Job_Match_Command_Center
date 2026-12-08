"use strict";
const allowedHosts = new Set(["boards.greenhouse.io","job-boards.greenhouse.io","job-boards.eu.greenhouse.io","jobs.lever.co","jobs.eu.lever.co"]);
function workdayHost(host) { return /^[a-z0-9-]+\.wd[0-9]+\.myworkdayjobs\.com$/.test(host); }
function postingKey(raw) {
  try {
    if (typeof raw !== "string" || /[\s\\]/.test(raw) || /(?:\/\.{1,2}(?:\/|$)|%2e|%2f|%5c|%25)/i.test(raw.split(/[?#]/)[0])) return null;
    const u = new URL(raw);
    if (u.protocol !== "https:" || u.username || u.password || u.port) return null;
    let path = u.pathname.replace(/\/$/,"");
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
  return u.hostname.includes("greenhouse") || /\/apply\/?$/.test(u.pathname);
}
if (typeof module !== "undefined" && module.exports) module.exports = {postingKey,supported};
