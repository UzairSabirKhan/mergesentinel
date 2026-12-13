import type { Metadata } from "next";
import { notFound } from "next/navigation";

const SECTIONS: Record<string, string> = {
  health: "Health",
  architecture: "Architecture",
  "team-quality": "Team Quality",
  model: "Model",
  configuration: "Configuration",
  members: "Members",
};

export async function generateMetadata({ params }: { params: Promise<{ section: string }> }): Promise<Metadata> {
  return { title: SECTIONS[(await params).section] ?? "Not found" };
}

// Screens outside the demo slice say so instead of showing invented data.
export default async function Placeholder({ params }: { params: Promise<{ section: string }> }) {
  const name = SECTIONS[(await params).section];
  if (!name) notFound();
  return (
    <section>
      <h1 className="text-xl font-semibold">{name}</h1>
      <p className="mt-3 max-w-xl rounded border border-dashed border-gray-300 bg-white p-6 text-sm text-gray-600">
        This screen is not part of the demo release. The CLI covers the same analysis today (<code className="font-mono">msentinel analyze</code>, <code className="font-mono">msentinel retrain</code>).
      </p>
    </section>
  );
}
