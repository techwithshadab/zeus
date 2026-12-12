import type { Metadata } from "next";
import { DeleteMyData } from "@/components/DeleteMyData";
import { DATASET_TITLES } from "@/lib/format";

// Dynamic so the layout reads runtime config (e.g. the demo-mode notice) per request.
export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "How Zeus works · data sources and limits",
  description: "Where Zeus's data comes from, how answers are made, and what Zeus can't do.",
};

const SOURCES: { key: string; portal: string; id: string }[] = [
  { key: "chi_building_violations", portal: "data.cityofchicago.org", id: "22u3-xenr" },
  { key: "chi_building_permits", portal: "data.cityofchicago.org", id: "ydr8-5enu" },
  { key: "chi_311", portal: "data.cityofchicago.org", id: "v6vf-nfxy" },
  { key: "chi_crimes", portal: "data.cityofchicago.org", id: "ijzp-q8t2" },
  { key: "chi_scofflaw", portal: "data.cityofchicago.org", id: "crg5-4zyp" },
  { key: "chi_vacant_violations", portal: "data.cityofchicago.org", id: "kc9i-wq85" },
  { key: "chi_house_share_prohibited", portal: "data.cityofchicago.org", id: "7bzs-jsyj" },
  { key: "chi_affordable_rental", portal: "data.cityofchicago.org", id: "s6ha-ppgi" },
  { key: "chi_wards_2023", portal: "data.cityofchicago.org", id: "p293-wvbd" },
  { key: "chi_community_areas", portal: "data.cityofchicago.org", id: "igwz-8jzy" },
  { key: "cc_parcel_universe", portal: "datacatalog.cookcountyil.gov", id: "nj4t-kc8j" },
  { key: "cc_parcel_addresses", portal: "datacatalog.cookcountyil.gov", id: "3723-97qp" },
  { key: "cc_address_points", portal: "datacatalog.cookcountyil.gov", id: "78yw-iddh" },
  { key: "cc_res_characteristics", portal: "datacatalog.cookcountyil.gov", id: "x54s-btds" },
];

const FAQ = [
  { q: "What's the “bolt of clarity”?", a: "The first thing every neighborhood report and answer tells you: the one action that matters most. If you only do one thing, do that." },
  { q: "Is the insurance number a quote?", a: "No. It's an official statewide average. Use it to know what's normal, then get real quotes." },
  { q: "What is radon, and should I worry?", a: "A gas from the soil that you can't see or smell. It's common in Illinois and easy to test for. A high area doesn't mean your home is high; a test tells you, and fixing a high result is routine." },
  { q: "Does Zeus replace an inspector or a lawyer?", a: "No. Zeus helps you know what to ask and what to look at. For a purchase, hire a licensed inspector; for a legal problem, talk to a lawyer or a tenant rights group." },
];

function Section({ id, title, children }: { id: string; title: string; children: React.ReactNode }) {
  return (
    <section aria-labelledby={id} className="border-t border-hair pt-8">
      <h2 id={id} className="h2">
        {title}
      </h2>
      <div className="mt-4">{children}</div>
    </section>
  );
}

export default function AboutPage() {
  return (
    <main id="main" className="mx-auto max-w-[760px] px-4 pt-10 sm:px-6 sm:pt-16">
      <h1 className="h1">How Zeus works</h1>
      <p className="lede mt-3">
        Zeus is a plain-English guide for Chicago renters, buyers, owners and landlords: your rights, what to check, insurance costs
        and radon, neighborhood by neighborhood.
      </p>

      <div className="mt-10 space-y-10">
        <Section id="answers-heading" title="How answers are made">
          <ul className="list-disc space-y-2 pl-5 marker:text-soft">
            <li>Answers are <strong>AI-generated</strong>. Each one is labelled that way.</li>
            <li>
              Facts come from public records and official or vetted sources. Every source is linked, with a trust label
              (official, vetted nonprofit, news or web) and the date its data was last updated.
            </li>
            <li>When Zeus can&apos;t verify something, it says so instead of guessing, and points you to someone who can help.</li>
            <li>
              When City data is out of date, you&apos;ll see a notice like &ldquo;City data on Building Violations last updated 9 days
              ago&rdquo;.
            </li>
          </ul>
        </Section>

        <Section id="limits-heading" title="Limits">
          <ul className="list-disc space-y-2 pl-5 marker:text-soft">
            <li>
              <strong>General information, not legal, insurance or inspection advice.</strong> Zeus explains and compares; for your own
              situation, talk to a lawyer, legal aid group, housing counselor or licensed professional.
            </li>
            <li>
              <strong>Not for emergencies.</strong> If someone is in danger, or you smell gas or see fire, call{" "}
              <a href="tel:911" className="text-accent underline">911</a>.
            </li>
            <li>The &ldquo;taxpayer of record&rdquo; is who gets the property tax bill. It isn&apos;t necessarily the owner.</li>
            <li>
              Zeus never rates neighborhoods as &ldquo;safe&rdquo; or &ldquo;dangerous&rdquo;, never ranks areas, and doesn&apos;t use
              demographics. Crime figures appear only if you ask, with their limits explained.
            </li>
            <li>Zeus doesn&apos;t look up private individuals, tenants or applicants.</li>
            <li>Records can be late, incomplete or matched to the wrong building. Check the linked source.</li>
          </ul>
        </Section>

        <Section id="placement-heading" title="No paid placement">
          <p>
            No one pays to appear in Zeus&apos;s answers. Referrals to offices and nonprofits are chosen because they handle the problem,
            not because of any business relationship.
          </p>
        </Section>

        <Section id="sources-heading" title="Data sources">
          <p>
            Data: City of Chicago Data Portal, Cook County, EPA/Illinois sources, used under their terms of use. The data is provided by
            its publishers &ldquo;as is&rdquo;, without warranties. Live conditions (radon, air quality, weather, flooding) come from
            agency and web sources and always show when they were checked.
          </p>
          <ul className="mt-4 grid gap-x-6 gap-y-2 text-[15.5px] sm:grid-cols-2">
            {SOURCES.map((s) => (
              <li key={s.key}>
                <a href={`https://${s.portal}/d/${s.id}`} className="text-accent underline" target="_blank" rel="noopener noreferrer">
                  {DATASET_TITLES[s.key]}
                  <span className="sr-only"> (opens in a new tab, {s.portal})</span>
                </a>
              </li>
            ))}
          </ul>
        </Section>

        <Section id="faq-heading" title="Common questions">
          <div className="divide-y divide-hair">
            {FAQ.map((f) => (
              <details key={f.q} className="group py-3">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-4 rounded-lg py-1 font-semibold [&::-webkit-details-marker]:hidden">
                  {f.q}
                  <span aria-hidden="true" className="text-xl leading-none text-soft transition-transform group-open:rotate-45">
                    +
                  </span>
                </summary>
                <p className="mt-2 text-soft">{f.a}</p>
              </details>
            ))}
          </div>
        </Section>

        <Section id="mistake-heading" title="Found a mistake?">
          <p>
            Use <strong>Report a wrong answer</strong> under any answer. A person reviews every report, and if an answer was wrong, we
            send a correction to everyone who received it.
          </p>
        </Section>

        <Section id="data-heading" title="Your data">
          <p>
            Zeus links your conversations, feedback and reports to an anonymous cookie in this browser, not to your name. You can
            delete all of it at any time.
          </p>
          <div className="mt-4">
            <DeleteMyData />
          </div>
        </Section>
      </div>
    </main>
  );
}
