"use server";
import { redirect } from "next/navigation";

// A supplier has no sign-in: the link itself is the permission, and it opens only their own bills.
export async function answer(formData: FormData) {
  const token = String(formData.get("token"));
  if (!/^[\w-]{20,64}$/.test(token)) redirect("/login");
  const body: Record<string, string | null> = { answer: String(formData.get("answer")) };
  for (const k of ["filed_on", "as_filed", "note"]) body[k] = String(formData.get(k) ?? "").trim() || null;
  const r = await fetch(`${process.env.BACKEND_URL}/api/reply/${token}`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body), cache: "no-store" });
  const d = r.ok ? null : (await r.json().catch(() => ({}))).detail;
  redirect(`/reply/${token}?${r.ok ? "done=1" : `error=${encodeURIComponent(typeof d === "string" ? d : "Please check the answer and try again.")}`}`);
}
