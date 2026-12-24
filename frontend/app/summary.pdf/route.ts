import { cookies } from "next/headers";

export async function GET() {
  const token = (await cookies()).get("session")?.value;
  if (!token) return new Response("Not found", { status: 404 });
  const r = await fetch(`${process.env.BACKEND_URL}/api/summary.pdf`, { headers: { authorization: `Bearer ${token}` }, cache: "no-store" });
  if (!r.ok) return new Response("The summary cannot be made", { status: r.status });
  return new Response(r.body, { headers: { "content-type": "application/pdf", "content-disposition": r.headers.get("content-disposition") ?? "attachment", "cache-control": "private, no-store" } });
}
