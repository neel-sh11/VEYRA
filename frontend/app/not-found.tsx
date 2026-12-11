import Link from "next/link";

export default function NotFound() {
  return (
    <main className="mx-auto flex min-h-[60vh] max-w-md flex-col items-center justify-center px-4 text-center">
      <p className="text-xs font-medium uppercase tracking-widest text-[var(--accent)]">404</p>
      <h1 className="font-editorial mt-1 text-3xl">Page not found</h1>
      <p className="mt-2 text-sm text-[var(--text-muted)]">
        That page doesn&apos;t exist or has moved.
      </p>
      <Link href="/" className="btn-primary mt-6 px-5 py-2.5 text-sm">
        Back to Discover
      </Link>
    </main>
  );
}
