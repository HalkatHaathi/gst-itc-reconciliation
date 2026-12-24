"use client";
import { Button } from "@/components/ui/button";

export default function Error({ reset }: { error: Error; reset: () => void }) {
  return (
    <main className="page page-narrow" role="alert">
      <h1>That did not work</h1>
      <p className="lede">Something went wrong loading this page, or the action was refused (for example, your role may not allow it). Nothing was filed or sent. Try again; if it keeps happening, tell your administrator.</p>
      <Button className="mt-4" onClick={reset}>Try again</Button>
    </main>
  );
}
