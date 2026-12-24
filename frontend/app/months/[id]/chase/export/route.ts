import { cookies } from "next/headers";

export async function GET(_: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const token = (await cookies()).get("session")?.value;
  if (!token || !/^\d+$/.test(id)) return new Response("Not found", { status: 404 });
  const r = await fetch(`${process.env.BACKEND_URL}/api/months/${id}/chase.csv`, { headers: { authorization: `Bearer ${token}` }, cache: "no-store" });
  if (!r.ok) return new Response("Not found", { status: 404 });
  return new Response(await r.text(), { headers: { "content-type": "text/csv", "content-disposition": r.headers.get("content-disposition") ?? "attachment" } });
}
