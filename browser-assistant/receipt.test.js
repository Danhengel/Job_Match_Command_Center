const {test}=require("node:test");
const assert=require("node:assert/strict");
const {inspectReceiptPage}=require("./receipt.js");
function fixture({heading="Thank you for applying!",form=false,error=false,hidden=false,url="https://jobs.lever.co/example/job/apply"}={}) {
  const element=(textContent,hide=false)=>({textContent,disabled:false,getClientRects:()=>hide?[]:[{}],closest:()=>null});
  global.location={href:url};
  global.getComputedStyle=()=>({visibility:"visible",display:"block"});
  global.document={querySelectorAll(selector){
    if(selector.startsWith("form")) return form?[element("")]:[];
    if(selector.startsWith("[aria-invalid")) return error?[element("Submission failed")]:[];
    return [element(heading,hidden)];
  }};
  return inspectReceiptPage("https://jobs.lever.co/example/job/apply");
}
test("visible explicit success is a candidate signal",()=>assert.deepEqual(fixture(),{found:true,phrase:"thank you for applying"}));
test("generic thanks is not enough",()=>assert.deepEqual(fixture({heading:"Thank you"}),{found:false}));
test("visible form prevents detection",()=>assert.deepEqual(fixture({form:true}),{found:false}));
test("errors prevent detection",()=>assert.deepEqual(fixture({error:true}),{found:false}));
test("hidden text cannot confirm",()=>assert.deepEqual(fixture({hidden:true}),{found:false}));
test("navigation invalidates the check",()=>assert.deepEqual(fixture({url:"https://example.com"}),{found:false}));
