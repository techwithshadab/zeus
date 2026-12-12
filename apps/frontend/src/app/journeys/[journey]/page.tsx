import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { JourneyWorkspace } from "@/components/chat/JourneyWorkspace";
import { isJourney } from "@/lib/api/types";
import { JOURNEY_META } from "@/lib/journeys";

export const dynamic = "force-dynamic";

type Params = Promise<{ journey: string }>;
type Search = Promise<Record<string, string | string[] | undefined>>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { journey } = await params;
  return { title: isJourney(journey) ? `${JOURNEY_META[journey].name} Journey · Zeus` : "Zeus" };
}

const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);

export default async function JourneyPage({ params, searchParams }: { params: Params; searchParams: Search }) {
  const { journey } = await params;
  if (!isJourney(journey)) notFound();
  const sp = await searchParams;
  const q = one(sp.q)?.slice(0, 4000);
  const addressId = one(sp.address_id);
  const addressLabel = one(sp.address);

  return (
    <JourneyWorkspace
      key={`${journey}:${addressId ?? ""}:${q ?? ""}`}
      journey={journey}
      initialQuestion={q}
      initialAddress={addressId ? { address_id: addressId, label: (addressLabel ?? addressId).slice(0, 200) } : null}
    />
  );
}
