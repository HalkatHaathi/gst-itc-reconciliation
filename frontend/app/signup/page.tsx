import Link from "next/link";
import { SignupForm } from "@/components/signup-form";

export default function SignUp() {
  return (
    <main className="mx-auto w-full max-w-md px-6 py-12">
      <p className="text-sm font-semibold">ITC Reconciliation</p>
      <h1 className="mt-6">Create an account for your business</h1>
      <p className="mt-2 text-sm text-muted-foreground">Find out how much GST you can safely claim back each month. You do not need a CA to start. Already have an account? <Link href="/login">Sign in</Link>.</p>
      <SignupForm />
    </main>
  );
}
