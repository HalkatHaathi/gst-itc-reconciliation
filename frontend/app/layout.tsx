import { cookies } from "next/headers";
import "./globals.css";
import { Frame } from "@/components/frame";

export const metadata = { title: "GST ITC reconciliation" };

// The frame needs the signed-in user; a missing or rejected session simply shows the page bare (the page redirects to sign-in itself).
async function whoAmI() {
  const token = (await cookies()).get("session")?.value;
  if (!token) return null;
  try {
    const res = await fetch(`${process.env.BACKEND_URL}/api/me`, { cache: "no-store", headers: { authorization: `Bearer ${token}` } });
    return res.ok ? await res.json() : null;
  } catch {
    return null;
  }
}

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const me = await whoAmI();
  return (
    <html lang="en">
      <body><Frame me={me}>{children}</Frame></body>
    </html>
  );
}
