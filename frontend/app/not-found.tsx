import Link from "next/link";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export default function NotFound() {
  return (
    <main className="page page-narrow">
      <h1>Page not found</h1>
      <p className="lede">This page does not exist, or the return period was removed.</p>
      <Link href="/" className={cn(buttonVariants(), "mt-4")}>Back to home</Link>
    </main>
  );
}
