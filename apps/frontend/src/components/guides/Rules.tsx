export const RULES = [
  { h: "Most rentals follow the RLTO", p: "Chicago's Residential Landlord and Tenant Ordinance covers most apartments. It sets rules for deposits, repairs and notices. Owner-occupied buildings with six units or fewer are the main exception.", s: "Chicago Residential Landlord and Tenant Ordinance (RLTO)" },
  { h: "Get a deposit receipt", p: "Under the RLTO a landlord must give you a receipt for your security deposit. Keep it with your lease and your move-in photos.", s: "Chicago Residential Landlord and Tenant Ordinance (RLTO)" },
  { h: "Heat is required", p: "From September 15 to June 1, Chicago requires heat of at least 68°F from 8:30 a.m. to 10:30 p.m. and 66°F overnight. No heat? Tell the landlord in writing, then call 311.", s: "Chicago heat ordinance" },
  { h: "Radon must be disclosed", p: "Illinois sellers must disclose known radon test results and give buyers the state's radon pamphlet before the sale.", s: "Illinois Radon Awareness Act" },
  { h: "Lead service lines", p: "Many older Chicago homes get water through a lead service line. The City offers free lead-in-water test kits: request one through 311.", s: "City of Chicago Department of Water Management" },
  { h: "Sewer backup isn't automatic", p: "Most home and renters policies exclude water that backs up from the sewer unless you add a rider. In Chicago basements, ask for it.", s: "Standard HO-3 / HO-4 policy terms" },
  { h: "Wire fraud at closing", p: "Scammers send fake closing instructions by email. Before you wire, call your lawyer or title company at a number you already know.", s: "General consumer guidance" },
];

/** "Chicago rules worth knowing": a calm list of cards, each naming its rule. */
export function Rules() {
  return (
    <section aria-labelledby="rules-heading" className="mx-auto max-w-[1200px] px-4 pt-10 sm:px-6 sm:pt-16">
      <h1 id="rules-heading" className="h1">
        Chicago rules worth knowing
      </h1>
      <p className="lede mt-3">
        The rules that most often surprise first-time renters and buyers. Each card names its rule so you can look it up.
      </p>
      <ul aria-label="Chicago rules" className="mt-8 grid gap-4 md:grid-cols-2">
        {RULES.map((r) => (
          <li key={r.h} className="card flex flex-col p-5 sm:p-6">
            <h2 className="h3">{r.h}</h2>
            <p className="mt-2 text-[15.5px] text-ink/85">{r.p}</p>
            <p className="mt-4 text-sm text-soft">
              <span className="font-semibold">Rule:</span> {r.s}
            </p>
          </li>
        ))}
      </ul>
      <p className="mt-6 text-sm text-soft">General information, not legal advice.</p>
    </section>
  );
}
