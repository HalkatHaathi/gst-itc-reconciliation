import { cookies } from "next/headers";

export async function GET(_: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const token = (await cookies()).get("session")?.value;
  if (!token || !/^\d+$/.test(id)) return new Response("Not found", { status: 404 });
  const r = await fetch(`${process.env.BACKEND_URL}/api/notices/${id}/evidence.zip`, { headers: { authorization: `Bearer ${token}` }, cache: "no-store" });
  if (!r.ok) return new Response("Not found", { status: 404 });
  return new Response(await r.arrayBuffer(), { headers: { "content-type": "application/zip", "content-disposition": r.headers.get("content-disposition") ?? "attachment" } });
}
