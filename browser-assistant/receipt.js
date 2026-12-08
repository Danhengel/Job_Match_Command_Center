"use strict";
// Read-only page inspection. A match is not an independently authenticated receipt.
function inspectReceiptPage(expectedUrl) {
  if (location.href !== expectedUrl) return {found:false};
  const normalize = value => String(value || "").trim().toLowerCase().replace(/\s+/g," ").replace(/[.!]+$/g,"");
  const visible = element => element.getClientRects().length > 0 && getComputedStyle(element).visibility === "visible" && getComputedStyle(element).display !== "none" && !element.closest("[hidden],[aria-hidden='true']");
  // Never treat a still-visible application form or validation error as completion.
  if (Array.from(document.querySelectorAll("form input,form textarea,form select,form button[type='submit'],form input[type='submit']")).some(element => visible(element) && !element.disabled)) return {found:false};
  if (Array.from(document.querySelectorAll("[aria-invalid='true'],[role='alert']")).some(element => visible(element) && /error|failed|required|invalid|try again/i.test(element.textContent || ""))) return {found:false};
  const phrases = ["application submitted successfully","your application has been submitted","thank you for applying","thank you for submitting your application","we have received your application","application received"];
  for (const element of document.querySelectorAll("h1,h2,h3,[role='status'],[role='heading']")) {
    if (!visible(element)) continue;
    const phrase = normalize(element.textContent);
    if (phrases.includes(phrase)) return {found:true,phrase};
  }
  return {found:false};
}
if (typeof module !== "undefined" && module.exports) module.exports = {inspectReceiptPage};
