"use client";

import { useEffect } from "react";

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <main className="mx-auto flex min-h-[60vh] max-w-md flex-col items-center justify-center px-4 text-center">
      <h1 className="font-editorial text-3xl">Something went wrong</h1>
      <p className="mt-2 text-sm text-[var(--text-muted)]">
        An unexpected error occurred. You can try again, and your conversations are safe.
      </p>
      <button type="button" onClick={reset} className="btn-primary mt-6 px-5 py-2.5 text-sm">
        Try again
      </button>
    </main>
  );
}
