import type { Metadata } from "next";
import Link from "next/link";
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

export default function AboutPage() {
  return (
    <main id="main" className="mx-auto max-w-3xl px-5 py-12 leading-relaxed">
      <h1 className="disp text-[clamp(44px,6vw,76px)]">How Zeus works</h1>
      <p className="mt-4 text-lg">
        Zeus is a plain-English guide for Chicago renters and buyers: your rights, what to check, insurance costs and radon,
        neighborhood by neighborhood.
      </p>

      <h2 className="mt-8 text-xl font-semibold">How answers are made</h2>
      <ul className="mt-2 list-disc space-y-1 pl-6">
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

      <h2 className="mt-8 text-xl font-semibold">Limits</h2>
      <ul className="mt-2 list-disc space-y-1 pl-6">
        <li>
          <strong>General information, not legal, insurance or inspection advice.</strong> Zeus explains and compares; for your own situation,
          talk to a lawyer, legal aid group, housing counselor or licensed professional.
        </li>
        <li>
          <strong>Not for emergencies.</strong> If someone is in danger, or you smell gas or see fire, call{" "}
          <a href="tel:911" className="text-accent underline">911</a>.
        </li>
        <li>
          The &ldquo;taxpayer of record&rdquo; is who gets the property tax bill. It isn&apos;t necessarily the owner.
        </li>
        <li>
          Zeus never rates neighborhoods as &ldquo;safe&rdquo; or &ldquo;dangerous&rdquo;, never ranks areas, and doesn&apos;t use
          demographics. Crime figures appear only if you ask, with their limits explained.
        </li>
        <li>Zeus doesn&apos;t look up private individuals, tenants or applicants.</li>
        <li>Records can be late, incomplete or matched to the wrong building. Check the linked source.</li>
      </ul>

      <h2 className="mt-8 text-xl font-semibold">No paid placement</h2>
      <p className="mt-2">
        No one pays to appear in Zeus&apos;s answers. Referrals to offices and nonprofits are chosen because they handle
        the problem, not because of any business relationship.
      </p>

      <h2 className="mt-8 text-xl font-semibold">Data sources</h2>
      <p className="mt-2">
        Data: City of Chicago Data Portal, Cook County, EPA/Illinois sources, used under their terms of use. The data is
        provided by its publishers &ldquo;as is&rdquo;, without warranties. Live conditions (radon, air quality, weather, flooding)
        come from agency and web sources and always show when they were checked.
      </p>
      <ul className="mt-3 space-y-1">
        {SOURCES.map((s) => (
          <li key={s.key}>
            <a href={`https://${s.portal}/d/${s.id}`} className="text-accent underline" target="_blank" rel="noopener noreferrer">
              {DATASET_TITLES[s.key]}
              <span className="sr-only"> (opens in a new tab)</span>
            </a>{" "}
            <span className="text-sm text-soft">({s.portal})</span>
          </li>
        ))}
      </ul>

      <h2 className="mt-8 text-xl font-semibold">Found a mistake?</h2>
      <p className="mt-2">
        Use <strong>Report a wrong answer</strong> under any answer. A person reviews every report, and if an answer was
        wrong, we send a correction to everyone who received it.
      </p>

      <p className="mt-10">
        <Link href="/" className="text-accent underline">Back to home</Link>
      </p>
    </main>
  );
}
