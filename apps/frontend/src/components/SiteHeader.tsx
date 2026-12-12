import Link from "next/link";

export function SiteHeader() {
  return (
    <header className="border-b border-line bg-white">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3">
        <Link href="/" className="text-xl font-semibold tracking-tight text-brick-dark">
          Zeus<span className="sr-only">, home</span>
        </Link>
        <nav aria-label="Main">
          <ul className="flex gap-4 text-sm">
            <li>
              <Link className="text-lake underline" href="/">Home</Link>
            </li>
            <li>
              <Link className="text-lake underline" href="/about">About &amp; limits</Link>
            </li>
          </ul>
        </nav>
      </div>
    </header>
  );
}
