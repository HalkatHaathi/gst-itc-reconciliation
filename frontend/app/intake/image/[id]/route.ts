import { cookies } from "next/headers";

// Passes the picture through with the signed-in user's token; the browser never holds the backend token.
export async function GET(_: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const token = (await cookies()).get("session")?.value;
  if (!token || !/^\d+$/.test(id)) return new Response("Not found", { status: 404 });
  const r = await fetch(`${process.env.BACKEND_URL}/api/intake/images/${id}`, { headers: { authorization: `Bearer ${token}` }, cache: "no-store" });
  if (!r.ok) return new Response("Not found", { status: 404 });
  return new Response(await r.arrayBuffer(), { headers: { "content-type": r.headers.get("content-type") ?? "image/png", "cache-control": "private, no-store" } });
}
