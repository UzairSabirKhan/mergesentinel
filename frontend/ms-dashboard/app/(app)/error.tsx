"use client";

// UI-6: say what failed and what the user can do.
export default function ErrorPage({ error, reset }: { error: Error; reset: () => void }) {
  return (
    <div role="alert" className="max-w-xl rounded border border-red-200 bg-red-50 p-4 text-sm text-red-900">
      <p className="font-medium">This page could not be loaded.</p>
      <p className="mt-1">{error.message || "The MergeSentinel API did not answer."} Check that the API is running, then try again.</p>
      <button onClick={reset} className="mt-3 rounded bg-blue-700 px-3 py-1.5 text-white">Try again</button>
    </div>
  );
}
