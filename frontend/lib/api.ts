import { cookies } from "next/headers";
import { redirect } from "next/navigation";

// Server-side call to the backend with the signed-in user's token; no token or an expired one means sign in again.
export async function api(path: string, init: RequestInit = {}) {
  const token = (await cookies()).get("session")?.value;
  if (!token) redirect("/login");
  const res = await fetch(`${process.env.BACKEND_URL}${path}`, {
    ...init,
    cache: "no-store",
    headers: { "content-type": "application/json", ...init.headers, authorization: `Bearer ${token}` },
  });
  if (res.status === 401) redirect("/login");
  if (res.status === 428) redirect("/password"); // signed in with a one-time password
  return res;
}
