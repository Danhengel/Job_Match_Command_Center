import { redirect } from "next/navigation";
export default async function SubmissionReviewRedirect({params}:{params:Promise<{id:string}>}) {
  const {id}=await params;
  if(!/^\d+$/.test(id)) redirect("/applications");
  redirect("/applications/"+id);
}
