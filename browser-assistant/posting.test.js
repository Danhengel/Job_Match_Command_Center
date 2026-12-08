
const {test}=require("node:test");
const assert=require("node:assert/strict");
const {postingKey,supported}=require("./posting.js");
const root="https://example.wd5.myworkdayjobs.com";
const job="/External/job/Tampa/Loan-Operations-Director_R1234";
test("Workday job and recognized application routes share a key",()=>{
  for(const path of ["/en-US"+job,job+"/apply","/en-US"+job+"/apply/applyManually","/en-US"+job+"/apply/autofillWithResume"]) assert.equal(postingKey(root+path),"example.wd5.myworkdayjobs.com"+job);
  assert.equal(supported(root+job),false);
  assert.equal(supported(root+job+"/apply/applyManually"),true);
});
test("Workday account, ambiguous job and hostile hosts fail closed",()=>{
  for(const url of [root+"/en-US/External/login",root+"/External/candidateHome",root+job+"/apply/unknown",root+"/External/job/Tampa/NoRequisition",root+"/External/job/%2e%2e/Title_R1",root+".evil.org"+job]) assert.equal(postingKey(url),null);
});
test("different tenant, site or requisition is never equivalent",()=>{
  const key=postingKey(root+job);
  for(const url of [root.replace("example","other")+job,root+job.replace("External","Other"),root+job.replace("R1234","R1235")]) assert.notEqual(postingKey(url),key);
});
test("Greenhouse and Lever existing paths remain recognized",()=>{
  assert.equal(supported("https://job-boards.greenhouse.io/example/jobs/123"),true);
  assert.equal(supported("https://jobs.lever.co/example/12345678-1234-1234-1234-123456789abc/apply"),true);
});

const cases=require("./platform-fixtures.json");
test("shared platform fixtures",()=>{for(const [url,key,fillable] of cases){assert.equal(postingKey(url),key,url);assert.equal(supported(url),fillable,url);}});
