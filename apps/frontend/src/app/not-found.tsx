import Link from "next/link";

export default function NotFound() {
  return (
    <main id="main" className="mx-auto max-w-[760px] px-4 pt-16 sm:px-6">
      <h1 className="h1">We couldn&apos;t find that page</h1>
      <p className="mt-2">
        <Link href="/" className="text-accent underline">Go back home</Link> and pick a Journey.
      </p>
    </main>
  );
}
