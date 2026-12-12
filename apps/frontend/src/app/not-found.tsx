import Link from "next/link";

export default function NotFound() {
  return (
    <main id="main" className="mx-auto max-w-3xl px-4 py-16">
      <h1 className="text-2xl font-semibold text-ink">We couldn&apos;t find that page</h1>
      <p className="mt-2">
        <Link href="/" className="text-accent underline">Go back home</Link> and pick a Journey.
      </p>
    </main>
  );
}
