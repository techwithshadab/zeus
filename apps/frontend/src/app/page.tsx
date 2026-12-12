import { HomeForm } from "@/components/HomeForm";
import { serverConfig } from "@/lib/config";

export const dynamic = "force-dynamic";

export default function Home() {
  const { mockMode } = serverConfig();
  return (
    <main id="main" className="mx-auto max-w-4xl px-4 py-10 sm:py-14">
      <h1 className="text-3xl font-semibold tracking-tight text-brick-dark sm:text-4xl">
        Your neighbor who knows how Chicago works
      </h1>
      <p className="mt-3 text-lg text-ink">
        Ask about a Property, your rights or who to call. Zeus looks up public City and Cook County records and shows
        you the source for every fact.
      </p>
      <HomeForm />
      {mockMode && (
      <p className="mt-10 text-sm text-muted">
        Try an address like <strong>4821 N Example Ave</strong>, <strong>1500 W Sample</strong> (two matches) or{" "}
        <strong>2210 S Fixture Blvd</strong> in demo mode. Ask “is it safe?”, “no heat” or “I smell gas” to see other answers.
      </p>
      )}
    </main>
  );
}
