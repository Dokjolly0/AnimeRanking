import { Suspense } from "react";

import { RegisterForm } from "./register-form";

function RegisterFallback() {
  return (
    <main className="flex min-h-screen flex-1 items-center justify-center px-4 py-10">
      <p role="status" className="text-sm text-muted">
        Caricamento del modulo di registrazione…
      </p>
    </main>
  );
}

export default function RegisterPage() {
  return (
    <Suspense fallback={<RegisterFallback />}>
      <RegisterForm />
    </Suspense>
  );
}
