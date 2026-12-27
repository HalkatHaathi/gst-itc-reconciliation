"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { api } from "@/lib/api";

// The one place the login cookie is set.
const setSession = async (token: string) => (await cookies()).set("session", token, { httpOnly: true, sameSite: "lax", secure: process.env.COOKIE_SECURE === "1", path: "/", maxAge: 8 * 3600 });

export async function login(formData: FormData) {
  const res = await fetch(`${process.env.BACKEND_URL}/api/login`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ email: formData.get("email"), password: formData.get("password") }),
  });
  if (!res.ok) redirect("/login?error=1");
  const { token } = await res.json();
  await setSession(token);
  redirect("/");
}

export async function logout() {
  (await cookies()).delete("session");
  redirect("/login");
}

export async function runMatching(formData: FormData) {
  const id = formData.get("id");
  const res = await api(`/api/months/${id}/match`, { method: "POST" });
  if (!res.ok) throw new Error(`Matching refused (${res.status})`);
  revalidatePath(`/months/${id}`);
  revalidatePath("/");
}

export async function decide(formData: FormData) {
  const res = await api(`/api/proposals/${formData.get("proposal")}/decision`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ decision: formData.get("decision") }),
  });
  if (!res.ok) redirect(`/months/${formData.get("id")}/review?err=${encodeURIComponent(String((await res.json().catch(() => ({}))).detail ?? "That was refused."))}`);
  revalidatePath(`/months/${formData.get("id")}/review`);
  revalidatePath("/");
}

export async function confirmPairs(formData: FormData) {
  const id = formData.get("id");
  const res = await send(`/api/months/${id}/proposals/confirm`, { ids: formData.getAll("pair").map(Number) });
  revalidatePath("/", "layout");
  const left = res.ok && res.out.above_limit ? ` ${res.out.above_limit} above your limit need an approver.` : "";
  redirect(`/months/${id}/review?${res.ok ? "done" : "err"}=${encodeURIComponent(res.ok ? `${res.out.confirmed} confirmed.${left}` : res.error)}`);
}

// Back to the list the person was on, with a word on what happened.
const backTo = (formData: FormData, res: { ok: boolean; error: string }) => {
  const to = String(formData.get("back") ?? "");
  const here = /^\/months\/\d+(\?[\w=&]*)?$/.test(to) ? to : "/";
  revalidatePath("/", "layout");
  redirect(res.ok ? here : `${here}${here.includes("?") ? "&" : "?"}err=${encodeURIComponent(res.error)}`);
};

export async function settleBills(formData: FormData) {
  const items = formData.getAll("bill").map((b) => { const [side, id] = String(b).split(":"); return { side, id: Number(id) }; });
  backTo(formData, items.length ? await send("/api/work/settle", { items, resolution: formData.get("resolution"), note: String(formData.get("note") ?? "") }) : { ok: false, error: "Tick the bills first." });
}

export async function assignBill(formData: FormData) {
  const [side, id] = String(formData.get("bill")).split(":");
  backTo(formData, await send(`/api/work/${side}/${id}`, { assignee: Number(formData.get("assignee")) || null, due_on: String(formData.get("due_on") ?? "") || null, comment: String(formData.get("comment") ?? "") }, "PUT"));
}

export async function ownPassword(formData: FormData) {
  const res = await send("/api/password", { old: String(formData.get("old")), new: String(formData.get("new")) }, "PUT");
  redirect(res.ok ? "/" : `/password?error=${encodeURIComponent(res.error)}`);
}

export async function openCompany(formData: FormData) {
  const res = await send(`/api/companies/${formData.get("company")}/open`, {});
  if (!res.ok) throw new Error(res.error);
  await setSession(res.out.token);
  revalidatePath("/", "layout");
  redirect("/");
}

export async function answerInvite(_: Told, formData: FormData): Promise<Told> {
  const res = await send(`/api/invites/${formData.get("company")}`, { accept: formData.get("act") === "yes", code: String(formData.get("code") ?? "") });
  if (!res.ok) return { error: res.error };
  revalidatePath("/", "layout");
  redirect("/");
}

export type Told = { error?: string; done?: string; password?: string; code?: string };

export async function addCompany(_: Told, formData: FormData): Promise<Told> {
  const res = await send("/api/companies", { business: formData.get("business"), gstin: formData.get("gstin"), registration: formData.get("registration"), sells_exempt: formData.get("sells_exempt") !== "no" });
  if (!res.ok) return { error: res.error };
  await setSession(res.out.token);
  revalidatePath("/", "layout");
  redirect("/");
}

// The one-time password is shown on the page that asked for it and is not kept anywhere readable.
export async function teamStep(_: Told, formData: FormData): Promise<Told> {
  const act = String(formData.get("act")), who = String(formData.get("email")), url = `/api/team/${formData.get("user")}`;
  const months = String(formData.get("months") ?? "").split(/[\s,]+/).filter(Boolean);
  const role = { role: formData.get("role"), months: formData.get("role") === "auditor" && months.length ? months : null };
  const res = act === "add" ? await send("/api/team", { email: who, ...role }) : act === "role" ? await send(url, role, "PUT")
    : act === "remove" ? await send(url, {}, "DELETE") : await send(`${url}/password`, {});
  if (!res.ok) return { error: res.error };
  revalidatePath("/team");
  const password = res.out.one_time_password ?? undefined;
  return { password, code: res.out.join_code ?? undefined, done: act === "role" ? `${who} now has the new role.` : act === "remove" ? `${who} can no longer sign in here.` : password ? `Give this one-time password to ${who}.` : res.out.invited ? `${who} already signs in for another company, so they were asked to join. Nothing here opens for them until they enter the join code below on their home page. Send it to them yourself.` : `${who} was added. They sign in with the password they already use.` };
}

export async function loadPayments(formData: FormData): Promise<Loaded> {
  const body = await uploadBody(formData, [".xlsx"]);
  if (!body) return { error: "Choose a file first." };
  const res = await send("/api/payments/file", body);
  if (!res.ok) return { error: res.error };
  revalidatePath("/", "layout");
  const left = res.out.unmatched as { invoice_no: string; why: string }[];
  return { done: `${res.out.added} payment${res.out.added === 1 ? "" : "s"} added.${res.out.already ? ` ${res.out.already} already loaded.` : ""}${left.length ? ` ${left.length} not used: ${left.slice(0, 5).map((u) => `${u.invoice_no || "no number"} (${u.why})`).join(", ")}${left.length > 5 ? "…" : ""}` : ""}` };
}

export async function rejectKnown() {
  const res = await send("/api/intake/reject-known", {});
  if (!res.ok) throw new Error(res.error);
  revalidatePath("/", "layout");
}

export async function saveSlot(formData: FormData) {
  const slot = String(formData.get("slot"));
  const body: Record<string, string> = { provider: String(formData.get("provider")), model: String(formData.get("model")) };
  for (const k of ["base_url", "api_key"]) { const v = String(formData.get(k) ?? "").trim(); if (v) body[k] = v; }
  const res = await api(`/api/model-slots/${slot}`, { method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail ?? `Save refused (${res.status})`);
  revalidatePath("/settings");
}

export async function toggleSlot(formData: FormData) {
  const res = await api(`/api/model-slots/${formData.get("slot")}/${formData.get("action")}`, { method: "POST" });
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail ?? `Refused (${res.status})`);
  revalidatePath("/settings");
}

export async function resolveRule(formData: FormData) {
  const outcome = String(formData.get("outcome"));
  const body: Record<string, unknown> = {
    outcome, source_checked: String(formData.get("source_checked") ?? ""), note: String(formData.get("note") ?? "") || null,
  };
  if (outcome === "revised") {
    const raw = String(formData.get("new_value") ?? "").trim();
    try { body.new_value = JSON.parse(raw); } catch { body.new_value = raw; }
  }
  const res = await api(`/api/rules/${formData.get("id")}/resolve`, {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`Not saved (${res.status}): ${await res.text()}`);
  revalidatePath("/rules");
}

export async function copyRule(formData: FormData) {
  const companies = formData.getAll("company").map(Number);
  if (!companies.length) redirect("/rules?said=" + encodeURIComponent("Tick at least one client."));
  const res = await send(`/api/rules/${formData.get("id")}/copy`, { companies });
  if (!res.ok) redirect("/rules?said=" + encodeURIComponent(res.error));
  const out = res.out as { company: number; done: boolean; why?: string }[];
  revalidatePath("/rules");
  redirect("/rules?said=" + encodeURIComponent(`Applied to ${out.filter((o) => o.done).length} of ${out.length}.${out.filter((o) => !o.done).map((o) => ` One not: ${o.why}.`).join("")}`));
}

export async function runExplain(formData: FormData) {
  const res = await api(`/api/months/${formData.get("id")}/explain`, { method: "POST" });
  if (!res.ok) throw new Error(`Explain refused (${res.status})`);
  revalidatePath(`/months/${formData.get("id")}`);
}

export async function undoDecision(formData: FormData) {
  const res = await send(`/api/proposals/${formData.get("proposal")}/undo`, {});
  if (!res.ok) redirect(`/months/${formData.get("id")}/review?err=${encodeURIComponent(res.error)}`);
  revalidatePath("/", "layout");
}

export async function uploadNotice(formData: FormData): Promise<{ ok: boolean; text: string }> {
  const file = formData.get("file") as File | null;
  if (!file || !file.size) return { ok: false, text: "The file is empty." };
  const res = await send("/api/notices/from-pdf", { name: file.name, base64: Buffer.from(await file.arrayBuffer()).toString("base64") });
  if (!res.ok) return { ok: false, text: res.error };
  revalidatePath("/notices");
  const missing = (res.out.not_found as string[]).map((f) => f.replace("_", " "));
  return { ok: true, text: `${res.out.type} recorded${missing.length ? `. Not found in the PDF: ${missing.join(", ")}` : ""}.` };
}

export async function decideIms(formData: FormData) {
  const body = { decision: String(formData.get("decision")), note: String(formData.get("note") ?? "") || null };
  const res = await api(`/api/ims/${formData.get("portal_id")}/decision`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail ?? `Refused (${res.status})`);
  revalidatePath(`/months/${formData.get("id")}/ims`);
}

export async function bulkAcceptIms(formData: FormData) {
  const ids = JSON.parse(String(formData.get("ids")));
  const res = await api(`/api/months/${formData.get("id")}/ims/bulk-accept`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ portal_ids: ids }) });
  if (!res.ok) throw new Error(`Bulk accept refused (${res.status})`);
  revalidatePath(`/months/${formData.get("id")}/ims`);
}

export async function savePolicy(formData: FormData) {
  const answers: Record<string, unknown> = {};
  for (const [name, raw] of formData.entries()) {
    if (!name.startsWith("a:")) continue;
    const text = String(raw).trim();
    if (text === "" || text === String(formData.get(`was:${name.slice(2)}`))) continue; // blank or unchanged
    const kind = String(formData.get(`kind:${name.slice(2)}`));
    if (kind === "list") { answers[name.slice(2)] = text.split(",").map((x) => x.trim()).filter(Boolean); continue; }
    if (kind === "json") { const [d, m] = text.split(/\D+/).map(Number); answers[name.slice(2)] = { month: m, day: d }; continue; }
    answers[name.slice(2)] = kind === "number" ? Number(text) : kind === "bool" ? text === "true" : kind === "choice" ? text : JSON.parse(text);
  }
  for (const key of formData.getAll("map").map(String)) {
    const names = formData.getAll(`k:${key}`).map((x) => String(x).trim()), values = formData.getAll(`v:${key}`).map((x) => String(x).trim());
    const map = Object.fromEntries(names.map((n, i) => [n, values[i]]).filter(([n, x]) => n && x));
    if (JSON.stringify(map) !== String(formData.get(`was:${key}`))) answers[key] = map;
  }
  const res = await api("/api/policy", { method: "PUT", body: JSON.stringify({ answers, reason: String(formData.get("reason") ?? "") }) });
  const why = (await res.json().catch(() => ({}))).detail;
  revalidatePath("/", "layout");
  redirect(res.ok ? "/policy?saved=1" : `/policy?error=${encodeURIComponent(Array.isArray(why) ? why.map((x) => (typeof x === "string" ? x : "One answer could not be read")).join(". ") : String(why ?? "That was refused."))}`);
}

export async function uploadPolicyDoc(formData: FormData) {
  const res = await api("/api/policy/documents", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ title: String(formData.get("title")), text: String(formData.get("text")) }) });
  if (!res.ok) throw new Error(JSON.stringify((await res.json().catch(() => ({}))).detail ?? `Refused (${res.status})`));
  revalidatePath("/policy");
}

export async function uploadPolicyFile(formData: FormData) {
  const file = formData.get("file") as File;
  if (!file || !file.size) throw new Error("Choose a file");
  const res = await api("/api/policy/documents/file", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ name: file.name, title: String(formData.get("title") ?? ""), base64: Buffer.from(await file.arrayBuffer()).toString("base64") }) });
  if (!res.ok) throw new Error(String((await res.json().catch(() => ({}))).detail ?? `Refused (${res.status})`));
  revalidatePath("/policy");
}

export async function runEligibility(formData: FormData) {
  const res = await api(`/api/months/${formData.get("id")}/eligibility/run`, { method: "POST" });
  if (!res.ok) throw new Error(`Run refused (${res.status})`);
  revalidatePath(`/months/${formData.get("id")}/eligibility`);
}

export async function confirmMapping(formData: FormData) {
  const res = await api("/api/eligibility/mappings", { method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify({ ledger: String(formData.get("ledger")), category: String(formData.get("category")), note: String(formData.get("note") ?? "") || null }) });
  if (!res.ok) throw new Error(JSON.stringify((await res.json().catch(() => ({}))).detail ?? `Refused (${res.status})`));
  revalidatePath(`/months/${formData.get("id")}/eligibility`);
}

export async function linkBankLine(formData: FormData) {
  const res = await api(`/api/bank-lines/${formData.get("line_id")}/link`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ book_id: Number(formData.get("book_id")) }) });
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail ?? `Refused (${res.status})`);
  revalidatePath(`/months/${formData.get("id")}/payments`);
}


export async function runRcmImports(formData: FormData) {
  const res = await api(`/api/months/${formData.get("id")}/rcm-imports/run`, { method: "POST" });
  if (!res.ok) throw new Error(`Refused (${res.status})`);
  revalidatePath(`/months/${formData.get("id")}/rcm-imports`);
}

export async function signPartD(formData: FormData) {
  const res = await api(`/api/months/${formData.get("id")}/eligibility-d/sign`, { method: "POST" });
  if (!res.ok) throw new Error(`Refused (${res.status})`);
  revalidatePath(`/months/${formData.get("id")}/eligibility-d`);
}

export type Col = { header: string; field: string | null; how: string };
// What an upload form shows next: a problem, a finished load, or columns a person must name first.
export type Loaded = { error?: string; done?: string; waiting?: number; month?: number; columns?: Col[]; fields?: string[]; missing?: string[] };

async function send(path: string, body: unknown, method = "POST"): Promise<{ ok: boolean; out: any; error: string }> {
  const res = await api(path, { method, body: JSON.stringify(body) });
  const out = await res.json().catch(() => ({}));
  const error = typeof out.detail === "string" ? out.detail : "That was refused. Check the file and the month, then try again.";
  return { ok: res.ok, out, error };
}

async function uploadBody(formData: FormData, binary: string[]): Promise<Record<string, unknown> | null> {
  const file = formData.get("file") as File | null;
  if (!file || !file.size) return null;
  const body: Record<string, unknown> = { name: file.name, period: String(formData.get("period")) };
  if (binary.some((x) => file.name.toLowerCase().endsWith(x)) || binary.includes("*")) body.base64 = Buffer.from(await file.arrayBuffer()).toString("base64");
  else body.text = await file.text();
  return body;
}

// One press: read the file, ask only about columns nobody has named yet, then load it.
export async function loadBooks(formData: FormData): Promise<Loaded> {
  const body = await uploadBody(formData, [".xlsx", ".xml"]);
  if (!body) return { error: "Choose a file first." };
  const named = Object.fromEntries([...formData.entries()].filter(([k, v]) => k.startsWith("col:") && v).map(([k, v]) => [k.slice(4), String(v)]));
  if (Object.keys(named).length) {
    const saved = await send("/api/intake/mapping", { columns: named }, "PUT");
    if (!saved.ok) return { error: saved.error };
  }
  let look = await send("/api/intake/preview", body);
  if (look.ok && look.out.missing.length) look = await send("/api/intake/preview", { ...body, use_model: true });
  if (!look.ok) return { error: look.error };
  const columns: Col[] = look.out.columns;
  if (look.out.missing.length || columns.some((c) => c.field && !["saved", "known", "ignored"].includes(c.how))) return { columns, fields: look.out.fields, missing: look.out.missing };
  const res = await send("/api/intake/commit", body);
  if (!res.ok) return { error: res.error };
  revalidatePath("/", "layout");
  return { done: `${res.out.clean} bill${res.out.clean === 1 ? "" : "s"} added.${res.out.already ? ` ${res.out.already} already loaded before, so not counted again.` : ""}${res.out.month_first ? " Dates in this file have the month first (11/25/2026), so they were all read that way." : ""}`, waiting: res.out.review };
}

export async function loadBill(formData: FormData): Promise<Loaded> {
  const body = await uploadBody(formData, ["*"]);
  if (!body) return { error: "Choose a photo or PDF first." };
  const res = await send("/api/intake/photo", body);
  if (!res.ok) return { error: res.error };
  revalidatePath("/", "layout");
  return res.out.state === "clean" ? { done: "The bill was read and added." } : { done: "The bill was read.", waiting: 1 };
}

export async function loadStatement(formData: FormData): Promise<Loaded> {
  const body = await uploadBody(formData, [".xlsx"]);
  if (!body) return { error: "Choose the GSTR-2B file first." };
  const res = await send("/api/intake/gstr2b", body);
  if (!res.ok) return { error: res.error };
  revalidatePath("/", "layout");
  const left = Object.entries(res.out.skipped as Record<string, number>).map(([what, n]) => `${what} (${n})`);
  return { month: res.out.month_id, done: `${res.out.loaded} entries loaded and compared with your bills.`
    + (res.out.said_period ? "" : " The file does not say which month it is for, so check that you chose the right one.")
    + (left.length ? ` Not counted, because this app does not handle them yet: ${left.join(", ")}. Ask a CA about these.` : "") };
}

export async function signup(_: { error?: string }, formData: FormData): Promise<{ error?: string }> {
  const exempt = String(formData.get("sells_exempt"));
  const res = await fetch(`${process.env.BACKEND_URL}/api/signup`, {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ business: formData.get("business"), gstin: formData.get("gstin"), email: formData.get("email"), password: formData.get("password"),
      registration: formData.get("registration"), sells_exempt: exempt !== "no" }),
  });
  const out = await res.json().catch(() => ({}));
  if (!res.ok) return { error: typeof out.detail === "string" ? out.detail : "Check what you typed and try again." };
  await setSession(out.token);
  redirect("/");
}

export async function saveAnswers(formData: FormData) {
  const rest = String(formData.get("rest") ?? "");
  const answers: Record<string, string> = {};
  for (const [k, v] of formData.entries()) if (k.startsWith("s:") && (v || rest)) answers[k.slice(2)] = String(v || rest);
  if (Object.keys(answers).length) {
    const res = await send("/api/owner/answers", { answers }, "PUT");
    if (!res.ok) throw new Error(res.error);
  }
  revalidatePath("/", "layout");
}

export async function saveBusiness(formData: FormData) {
  const res = await send("/api/owner/business", { sells_exempt: formData.get("sells_exempt") !== "no" }, "PUT");
  if (!res.ok) throw new Error(res.error);
  revalidatePath("/", "layout");
}

export async function decideIntakeRow(formData: FormData) {
  const res = await api(`/api/intake/rows/${formData.get("row")}/decision`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({
    decision: String(formData.get("decision")),
    checked: formData.get("checked") === "on",
    fix: formData.get("invoice_no") === null ? undefined : Object.fromEntries(["supplier_name", "supplier_gstin", "invoice_no", "invoice_date", "taxable", "igst", "cgst", "sgst", "total", "doc_type"].map((f) => [f, String(formData.get(f) ?? "").trim()])),
  }) });
  if (!res.ok) redirect(`/intake?error=${encodeURIComponent(String((await res.json().catch(() => ({}))).detail ?? res.status))}`);
  revalidatePath("/intake");
}

export async function buildChase(formData: FormData) {
  const id = formData.get("id");
  if (formData.get("simulate")) await api(`/api/months/${id}/supplier-feed/simulate`, { method: "POST" });
  const res = await api(`/api/months/${id}/chase/build`, { method: "POST" });
  if (!res.ok) throw new Error(`Refused (${res.status})`);
  revalidatePath(`/months/${id}/chase`);
  if (formData.get("open")) redirect(`/months/${id}/chase`);
}

export async function chaseMessage(formData: FormData) {
  const id = formData.get("id");
  const act = String(formData.get("act"));
  const mid = formData.get("mid");
  const path = act === "draft" ? `/api/chase/${formData.get("item")}/draft` : act === "edit" ? `/api/chase/messages/${mid}` : `/api/chase/messages/${mid}/${act}`;
  const body = act === "edit" ? { body: String(formData.get("body")) } : act === "approve" ? { override_reason: String(formData.get("reason") || "") || null } : {};
  const res = await api(path, { method: act === "edit" ? "PUT" : "POST", body: JSON.stringify(body) });
  if (!res.ok) {
    const d = (await res.json().catch(() => ({}))).detail;
    redirect(`/months/${id}/chase?error=${encodeURIComponent(typeof d === "string" ? d : JSON.stringify(d?.problems ?? d ?? res.status))}`);
  }
  revalidatePath(`/months/${id}/chase`);
}

export async function addNotice(formData: FormData) {
  const body: Record<string, unknown> = { type: String(formData.get("type")), month_id: Number(formData.get("month_id")), head: String(formData.get("head")) };
  for (const k of ["served_on", "deadline", "stated_excess"]) { const v = String(formData.get(k) || ""); if (v) body[k] = v; }
  const res = await api("/api/notices", { method: "POST", body: JSON.stringify(body) });
  if (!res.ok) redirect(`/notices?error=${encodeURIComponent((await res.json().catch(() => ({}))).detail ?? res.status)}`);
  const n = await res.json();
  await api(`/api/notices/${n.id}/recompute`, { method: "POST" });
  redirect(`/notices/${n.id}`);
}

export async function noticeStep(formData: FormData) {
  const id = formData.get("id");
  const act = String(formData.get("act"));
  const rid = formData.get("rid");
  const path = act === "text" ? `/api/notices/${id}/text` : act === "recompute" ? `/api/notices/${id}/recompute` : act === "draft" ? `/api/notices/${id}/reply`
    : act === "edit" ? `/api/notices/${id}/reply/${rid}` : `/api/notices/${id}/reply/${rid}/ready`;
  const body = act === "text" ? { text: String(formData.get("text")) } : act === "edit" ? { body: String(formData.get("body")) } : undefined;
  const res = await api(path, { method: act === "edit" ? "PUT" : "POST", ...(body ? { body: JSON.stringify(body) } : {}) });
  if (!res.ok) {
    const d = (await res.json().catch(() => ({}))).detail;
    redirect(`/notices/${id}?error=${encodeURIComponent(typeof d === "string" ? d : JSON.stringify(d?.problems ?? d ?? res.status))}`);
  }
  revalidatePath(`/notices/${id}`);
}

export async function linkExhibit(formData: FormData) {
  const id = formData.get("id");
  const res = await api("/api/evidence/link", { method: "POST", body: JSON.stringify({ book_id: Number(formData.get("book_id")), kind: String(formData.get("kind")), ref: String(formData.get("ref")), note: String(formData.get("note") || "") || null }) });
  if (!res.ok) redirect(`/notices/${id}?error=${encodeURIComponent(JSON.stringify((await res.json().catch(() => ({}))).detail ?? res.status))}`);
  revalidatePath(`/notices/${id}`);
}

export async function rollCarry(formData: FormData) {
  const res = await api(`/api/months/${formData.get("id")}/carry-forward`, { method: "POST" });
  if (!res.ok) throw new Error(`Carry-forward refused (${res.status})`);
  revalidatePath(`/months/${formData.get("id")}/leakage`);
}

export async function decideExplanation(formData: FormData) {
  const decision = String(formData.get("decision"));
  const body: Record<string, unknown> = { decision, note: String(formData.get("note") ?? "") || null };
  if (decision === "edit") {
    body.cause = String(formData.get("cause") ?? "") || null;
    body.action = String(formData.get("action") ?? "") || null;
  }
  const res = await api(`/api/explanations/${formData.get("explanation")}/decision`, {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`Decision refused (${res.status}): ${await res.text()}`);
  revalidatePath(`/months/${formData.get("id")}`);
}

export async function setStatus(formData: FormData) {
  const res = await api(`/api/months/${formData.get("id")}/status`, {
    method: "POST",
    body: JSON.stringify({ status: formData.get("status"), confirm_open: formData.get("confirm_open") === "1" }),
  });
  if (!res.ok) throw new Error(`Status change refused (${res.status})`);
  revalidatePath("/", "layout");
}

async function changeBook(formData: FormData, init: RequestInit) {
  const month = formData.get("id");
  const res = await api(`/api/books/${formData.get("book")}`, init);
  if (!res.ok) {
    const detail = (await res.json().catch(() => null))?.detail;
    redirect(`/months/${month}?err=${encodeURIComponent(typeof detail === "string" ? detail : `Not saved (${res.status}). Check the numbers.`)}`);
  }
  revalidatePath(`/months/${month}`);
  revalidatePath("/");
  redirect(`/months/${month}`);
}

export async function fixBook(formData: FormData) {
  const body = Object.fromEntries(["supplier_gstin", "invoice_no", "taxable", "igst", "cgst", "sgst", "doc_type"].map((f) => [f, String(formData.get(f) ?? "").trim()]));
  await changeBook(formData, { method: "PATCH", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
}

export async function removeBook(formData: FormData) {
  await changeBook(formData, { method: "DELETE" });
}
