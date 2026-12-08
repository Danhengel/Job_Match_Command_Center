"use strict";
const byId = id => document.getElementById(id);
let target = null;
let imported = null;
let importBlocked = false;
let importGeneration = 0;
let filling = false;
let checkingReceipt = false;
function refreshControls() {
  byId("fill").disabled = !target || !supported(target.url) || importBlocked || filling || checkingReceipt;
  byId("check-receipt").disabled = !target || !imported || importBlocked || filling || checkingReceipt;
}
function clearReceipt() { byId("receipt-result").textContent = ""; byId("receipt-copy").value = ""; }
function packageValid(pack) {
  const expiration = Date.parse(pack?.expires_at);
  return pack?.format === "careernaviq.browser-package.v1" && target &&
    postingKey(pack.employer_url) !== null && postingKey(pack.employer_url) === postingKey(target.url) &&
    Number.isFinite(expiration) && expiration > Date.now() && expiration <= Date.now()+3605000;
}
byId("package").addEventListener("change", async () => {
  const generation = ++importGeneration;
  clearReceipt();
  imported = null;
  importBlocked = true;
  byId("consent").checked = false;
  refreshControls();
  byId("package-status").textContent = "";
  byId("saved-answer-summary").textContent="";
  byId("screening-consent").checked=false;
  for (const key of ["firstName","lastName","fullName","email","phone"]) byId(key).value = "";
  byId("resume").value = "";
  try {
    const file = byId("package").files[0];
    if (!file || file.size > 8*1024*1024) throw Error("Select a CareerNavIQ package smaller than 8 MB.");
    const pack = JSON.parse(await file.text());
    if (generation !== importGeneration) return;
    if (!packageValid(pack)) throw Error("Package expired, invalid or belongs to a different posting.");
    if (typeof pack.resume_base64 !== "string" || pack.resume_base64.length > 7000000) throw Error("Invalid résumé data.");
    const raw = atob(pack.resume_base64);
    if (raw.length > 5*1024*1024 || !raw.startsWith("%PDF-")) throw Error("Invalid résumé PDF.");
    const fullName = typeof pack.contact?.fullName === "string" ? pack.contact.fullName.trim().slice(0,200) : "";
    const email = typeof pack.contact?.email === "string" ? pack.contact.email.trim().slice(0,254) : "";
    byId("fullName").value = fullName;
    byId("email").value = email;
    const names = fullName.split(/\s+/);
    if (names.length === 2) { byId("firstName").value = names[0]; byId("lastName").value = names[1]; }
    imported = {pack,pdf:{name:"tailored_resume.pdf",bytes:Array.from(raw,c=>c.charCodeAt(0))}};
    const answers=Array.isArray(pack.screening_answers)?pack.screening_answers.filter(row=>row && typeof row.label==="string" && typeof row.answer==="string").slice(0,4):[];
    byId("saved-answer-summary").textContent=answers.length ? answers.map(row=>row.label+" "+row.answer).join("\n") : "No saved screening answers in package.";
    byId("screening-consent").checked=false;
    byId("package-status").textContent = "Loaded for "+String(pack.company || "")+" — "+String(pack.title || "")+". Verify contact details and screening answers; the package includes a résumé PDF.";
    importBlocked = false;
    refreshControls();
  } catch (error) {
    if (generation !== importGeneration) return;
    byId("package-status").textContent = error.message || "Package could not be loaded.";
  }
});
byId("clear-package").addEventListener("click", () => {
  ++importGeneration;
  clearReceipt();
  imported = null; importBlocked = false;
  byId("package").value = ""; byId("consent").checked = false;
  for (const key of ["firstName","lastName","fullName","email","phone","resume"]) byId(key).value = "";
  byId("package-status").textContent = "Package cleared.";
  byId("saved-answer-summary").textContent="";
  byId("screening-consent").checked=false;
  refreshControls();
});
async function initialize() {
  const [tab] = await chrome.tabs.query({active:true,currentWindow:true});
  if (!tab || !postingKey(tab.url)) {
    byId("destination").textContent = "Open a recognized employer posting or its supported application page first.";
    return;
  }
  target = {id:tab.id,url:tab.url};
  byId("destination").textContent = "Destination: " + tab.url;
  refreshControls();
}
byId("form").addEventListener("submit", async event => {
  event.preventDefault();
  if (filling || checkingReceipt || !target || !supported(target.url)) return;
  if (importBlocked || (imported && !packageValid(imported.pack))) {
    byId("result").textContent = "The package is invalid or expired. Export a fresh package or clear it.";
    return;
  }
  if (!target || !byId("consent").checked) {
    byId("result").textContent = "Confirm the destination and authorization first.";
    return;
  }
  filling = true;
  clearReceipt();
  refreshControls();
  const controls = Array.from(document.querySelectorAll("input, #clear-package"));
  const prior = controls.map(control => control.disabled);
  controls.forEach(control => { control.disabled = true; });
  try {
    const tab = await chrome.tabs.get(target.id);
    if (tab.url !== target.url || !tab.active) throw Error("The active employer page changed. Reopen the helper.");
    const details = {};
    for (const key of ["firstName","lastName","fullName","email","phone"]) details[key] = byId(key).value.trim();
    let pdf = imported && byId("attach-package-resume").checked ? imported.pdf : null;
    const file = byId("resume").files[0];
    if (file && imported) throw Error("Clear the imported package before selecting a different PDF.");
    if (file) {
      if (!/\.pdf$/i.test(file.name) || file.size < 5 || file.size > 5*1024*1024) throw Error("Select a PDF of 5 MB or less.");
      const bytes = new Uint8Array(await file.arrayBuffer());
      if (String.fromCharCode(...bytes.slice(0,5)) !== "%PDF-") throw Error("The selected file is not a PDF.");
      pdf = {name:"tailored_resume.pdf",bytes:Array.from(bytes)};
    }
    if (!byId("consent").checked || (imported && !packageValid(imported.pack))) throw Error("Authorization or package expired; reopen the helper.");
    const approved = imported && byId("screening-consent").checked ? imported.pack.screening_answers || [] : [];
    const results = await chrome.scripting.executeScript({target:{tabId:target.id},func:fillPage,args:[target.url,details,pdf,approved]});
    byId("result").textContent = results[0]?.result || "No result. Review the employer page.";
  } catch (error) { byId("result").textContent = error.message || "Unable to fill this page."; }
  finally {
    controls.forEach((control,index) => { control.disabled = prior[index]; });
    filling = false;
    refreshControls();
  }
});
function fillPage(expectedUrl, details, pdf, approved = []) {
  if (location.href !== expectedUrl) return "Destination changed; nothing filled.";
  const isWorkday = /^[a-z0-9-]+\.wd[0-9]+\.myworkdayjobs\.com$/.test(location.hostname);
  const normalize = value => (value || "").trim().toLowerCase().replace(/\s+/g," ").replace(/[ *:]+$/g,"");
  const aliases = {firstName:["first name","given name","given name(s)","legal first name"],lastName:["last name","family name","surname","legal last name"],fullName:["full name"],email:["email","email address"],phone:["phone","phone number","mobile phone","mobile number","phone number (without country code)"],resume:["resume","résumé","resume/cv","resume / cv","resume (pdf)","cv"]};
  const label = input => [...new Set([...Array.from(input.labels || []).map(x => normalize(x.textContent)),normalize(input.getAttribute("aria-label"))].filter(Boolean))];
  const fieldKey = input => {
    const labels = label(input);
    if (labels.length !== 1) return null;
    return Object.keys(aliases).find(key => aliases[key].includes(labels[0])) || null;
  };
  const visibleField = input => !input.disabled && !input.readOnly && input.getClientRects().length > 0 && getComputedStyle(input).visibility === "visible";
  const usable = input => visibleField(input) && !input.value;
  if (Array.from(document.querySelectorAll("input[type=password]")).some(input => input.getClientRects().length > 0)) return "Sign in to the employer yourself. No fields were changed.";
  const forms = Array.from(document.forms).filter(form => {
    const keys = new Set(Array.from(form.querySelectorAll("input")).filter(visibleField).map(fieldKey));
    const hasNames = keys.has("fullName") || (keys.has("firstName") && keys.has("lastName"));
    return hasNames && (keys.has("email") || (isWorkday && keys.has("phone")));
  });
  let scope = forms.length === 1 ? forms[0] : null;
  if (!scope && isWorkday && forms.length === 0) {
    const heading = Array.from(document.querySelectorAll("h1,h2,[role=heading]")).filter(h => h.getClientRects().length > 0 && normalize(h.textContent) === "my information");
    const main = heading.length === 1 ? heading[0].closest("main,[role=main]") : null;
    if (main) {
      const keys = new Set(Array.from(main.querySelectorAll("input")).filter(visibleField).map(fieldKey));
      if (keys.has("firstName") && keys.has("lastName") && (keys.has("email") || keys.has("phone"))) scope = main;
    }
  }
  if (!scope) return "No unique supported contact form found. Nothing changed; complete this step manually.";
  const inputs = Array.from(scope.querySelectorAll("input"));
  const filled = [];
  for (const [key,value] of Object.entries(details)) {
    if (location.href !== expectedUrl) return "Destination changed; stop and review the page.";
    if (!value || !Object.hasOwn(aliases,key) || key === "resume") continue;
    const matches = inputs.filter(input => usable(input) && fieldKey(input) === key && (key==="email" ? ["email","text"].includes(input.type) : key==="phone" ? ["tel","text"].includes(input.type) : input.type==="text"));
    if (matches.length !== 1) continue;
    const input = matches[0];
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(input,value);
    input.dispatchEvent(new Event("input",{bubbles:true}));
    input.dispatchEvent(new Event("change",{bubbles:true}));
    if (input.value === value) filled.push(key);
  }
  const approvedOptions={
    "willing to relocate":["Yes","No","Depends on location"],
    "willing to travel for work":["Yes","No","Depends on frequency"],
    "typical notice period":["Immediately","Two weeks","Four weeks","Negotiable"],
    "preferred work arrangement":["Remote","Hybrid","On-site","Flexible"]
  };
  const normalizeQuestion=value=>normalize(value).replace(/[?!]+$/,"");
  for (const row of Array.isArray(approved)?approved.slice(0,4):[]) {
    if (location.href!==expectedUrl) return "Destination changed; stop and review the page.";
    if (!row || typeof row.label!=="string" || typeof row.answer!=="string") continue;
    const key=normalizeQuestion(row.label);
    if (!Object.hasOwn(approvedOptions,key) || !approvedOptions[key].includes(row.answer)) continue;
    const selects=Array.from(scope.querySelectorAll("select")).filter(select => visibleField(select) && !select.multiple &&
      label(select).length===1 && normalizeQuestion(label(select)[0])===key);
    if (selects.length!==1) continue;
    const select=selects[0];
    const current=select.options[select.selectedIndex];
    if (current && current.value && !current.disabled) continue;
    const matches=Array.from(select.options).filter(option=>!option.disabled && option.value && option.textContent.trim()===row.answer);
    if (matches.length!==1) continue;
    Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,"value").set.call(select,matches[0].value);
    select.dispatchEvent(new Event("input",{bubbles:true}));
    select.dispatchEvent(new Event("change",{bubbles:true}));
    if (select.value===matches[0].value) filled.push("screening: "+key);
  }
  let attached = false;
  const allowAttachment=["boards.greenhouse.io","job-boards.greenhouse.io","job-boards.eu.greenhouse.io","jobs.lever.co","jobs.eu.lever.co","ats.rippling.com","jobs.ashbyhq.com"].includes(location.hostname);
  if (pdf && allowAttachment && location.href === expectedUrl) {
    const candidates = inputs.filter(input => input.type==="file" && !input.disabled && input.isConnected && !input.files?.length && fieldKey(input)==="resume");
    if (candidates.length === 1) {
      const transfer = new DataTransfer();
      transfer.items.add(new File([new Uint8Array(pdf.bytes)],pdf.name,{type:"application/pdf"}));
      candidates[0].files = transfer.files;
      candidates[0].dispatchEvent(new Event("change",{bubbles:true}));
      attached = candidates[0].files?.length === 1;
    }
  }
  return "Filled: " + (filled.join(", ") || "none") + (pdf ? "\nRésumé: " + (attached ? "attached; verify employer upload" : "not attached; upload manually") : "") + "\nReview all fields and submit yourself. No submission attempted.";
}
byId("check-receipt").addEventListener("click", async () => {
  clearReceipt();
  if (checkingReceipt || filling || !imported || !packageValid(imported.pack)) {
    byId("receipt-result").textContent = "Import the current job's unexpired package first.";
    return;
  }
  checkingReceipt = true;
  refreshControls();
  const generation = importGeneration;
  const applicationId = imported.pack.application_id;
  try {
    if (!Number.isSafeInteger(applicationId) || applicationId < 1) throw Error("Invalid application ID.");
    const tab = await chrome.tabs.get(target.id);
    if (!tab.active || tab.url !== target.url) throw Error("Page changed; reopen the assistant.");
    const results = await chrome.scripting.executeScript({target:{tabId:target.id},func:inspectReceiptPage,args:[target.url]});
    if (generation !== importGeneration || !imported || !packageValid(imported.pack)) return;
    const signal = results[0]?.result;
    if (!signal?.found) {
      byId("receipt-result").textContent = "No unambiguous confirmation found. Use the employer's actual confirmation email or reference instead.";
      return;
    }
    byId("receipt-result").textContent = "Possible employer confirmation detected. Verify the page and job yourself before recording it.";
    byId("receipt-copy").value = "Applicant-observed confirmation | application "+applicationId+" | "+signal.phrase+" | "+new Date().toISOString();
  } catch (error) {
    if (generation === importGeneration) byId("receipt-result").textContent = error.message || "Unable to inspect confirmation.";
  } finally { checkingReceipt = false; refreshControls(); }
});
initialize().catch(() => { byId("destination").textContent = "Unable to inspect active tab."; });
