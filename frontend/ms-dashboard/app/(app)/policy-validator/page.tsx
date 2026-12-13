import type { Metadata } from "next";
import { Validator } from "@/components/validator";
import { selectedRepository } from "@/lib/repo";

export const metadata: Metadata = { title: "Policy Validator" };

export default async function PolicyValidatorPage({ searchParams }: { searchParams: Promise<{ repo?: string }> }) {
  const { repo } = await selectedRepository((await searchParams).repo);
  if (!repo) return <p className="text-sm text-gray-600">No repository selected.</p>;
  return (
    <section className="max-w-5xl">
      <h1 className="text-xl font-semibold">Policy Validator <span className="font-mono text-base text-gray-500">{repo.full_name}</span></h1>
      <p className="mt-1 text-sm text-gray-600">
        Checks a policy draft together with the other policy files on <span className="font-mono">{repo.default_branch}</span>. Nothing is saved; policies take effect only when committed.
      </p>
      <Validator repositoryId={repo.id} />
    </section>
  );
}
