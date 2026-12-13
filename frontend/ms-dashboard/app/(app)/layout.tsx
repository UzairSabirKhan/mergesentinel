import { OrganizationSwitcher, UserButton } from "@clerk/nextjs";
import { auth } from "@clerk/nextjs/server";
import Link from "next/link";
import { Suspense } from "react";
import { Nav } from "@/components/nav";
import { RepoSelector } from "@/components/repo-selector";
import { Search } from "@/components/search";
import { selectedRepository } from "@/lib/repo";

// UI-2: top bar (organization and repository selector, search, user menu) and the left menu.
export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const { orgRole } = await auth();
  const { repos, repo } = await selectedRepository();
  return (
    <div className="min-h-screen">
      <header className="flex h-14 items-center gap-4 border-b border-gray-200 bg-white px-4">
        <Link href="/repositories" className="font-semibold text-blue-700">MergeSentinel</Link>
        <OrganizationSwitcher hidePersonal={false} afterSelectOrganizationUrl="/repositories" />
        <RepoSelector repos={repos} selected={repo?.id ?? null} />
        <div className="ml-auto flex items-center gap-4">
          <Search />
          <UserButton showName />
        </div>
      </header>
      <div className="flex">
        <aside className="w-56 shrink-0 border-r border-gray-200 bg-white" style={{ minHeight: "calc(100vh - 3.5rem)" }}>
          <Suspense>
            <Nav isAdmin={orgRole === "org:admin"} />
          </Suspense>
        </aside>
        <main className="min-w-0 flex-1 p-6">{children}</main>
      </div>
    </div>
  );
}
