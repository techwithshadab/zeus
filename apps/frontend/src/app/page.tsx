import { serverConfig } from "@/lib/config";

export const dynamic = "force-dynamic";

const JOURNEYS = [
  { id: "buyer", title: "I'm buying a home", blurb: "Neighborhood, the building's history, inspections, paperwork, insurance, true cost." },
  { id: "renter", title: "I'm renting", blurb: "Check a building, know your rights, get repairs done, find affordable options." },
  { id: "landlord", title: "I'm a landlord", blurb: "Stay compliant, watch your property, follow lawful processes." },
  { id: "homeowner", title: "I own a home", blurb: "Property tax exemptions, appeals, bills and water help." },
];

async function apiStatus(): Promise<"ok" | "unavailable"> {
  try {
    const res = await fetch(`${serverConfig().apiInternalUrl}/healthz`, { cache: "no-store" });
    return res.ok ? "ok" : "unavailable";
  } catch {
    return "unavailable";
  }
}

export default async function Home() {
  const status = await apiStatus();
  return (
    <main id="main" className="mx-auto max-w-4xl px-4 py-12">
      <h1 className="text-4xl font-semibold tracking-tight text-brick-dark">Stoop</h1>
      <p className="mt-2 text-lg text-stone-700">Your neighbor who knows how Chicago works.</p>

      <form className="mt-8 flex gap-2" role="search" aria-label="Ask about an address">
        <label htmlFor="address" className="sr-only">Address or question</label>
        <input
          id="address"
          name="q"
          placeholder="Tell me about 1234 W Belmont Ave…"
          className="flex-1 rounded-md border border-stone-300 bg-white px-4 py-3"
          disabled
        />
        <button type="submit" disabled className="rounded-md bg-brick px-5 py-3 text-white opacity-60">
          Ask
        </button>
      </form>
      <p className="mt-2 text-xs text-stone-500">Chat arrives in a later build slice.</p>

      <h2 className="mt-12 text-xl font-semibold">Housing</h2>
      <ul className="mt-4 grid gap-4 sm:grid-cols-2">
        {JOURNEYS.map((j) => (
          <li key={j.id} className="rounded-lg border border-stone-200 bg-white p-5">
            <h3 className="font-medium">{j.title}</h3>
            <p className="mt-1 text-sm text-stone-600">{j.blurb}</p>
          </li>
        ))}
      </ul>

      <p className="mt-10 text-xs text-stone-500" aria-live="polite">
        Service status: API {status}
      </p>
    </main>
  );
}
