import type { Metadata } from "next";
import { SignIn } from "@clerk/nextjs";

export const metadata: Metadata = { title: "Sign in" };

// M1: Clerk's sign-in (GitHub as the identity provider, D-135).
export default function SignInPage() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-6 p-8">
      <div className="text-center">
        <h1 className="text-2xl font-semibold">MergeSentinel</h1>
        <p className="mt-1 text-sm text-gray-600">Sign in with GitHub to see your organization&apos;s repositories.</p>
      </div>
      <SignIn />
    </main>
  );
}
