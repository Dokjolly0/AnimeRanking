import { Suspense, type ReactNode } from "react";

import { AppShell } from "@/components/app-shell";

export default function AppLayout({ children }: { children: ReactNode }) {
  return (
    <Suspense
      fallback={
        <main className="flex min-h-screen items-center justify-center px-6">
          <p role="status" className="text-sm text-muted">
            Caricamento dell&apos;applicazione…
          </p>
        </main>
      }
    >
      <AppShell>{children}</AppShell>
    </Suspense>
  );
}
