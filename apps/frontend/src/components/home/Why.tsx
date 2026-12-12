const CARDS = [
  { h: "Plain English", p: "Leases, inspection reports and insurance forms, translated. No jargon, no fear." },
  { h: "Chicago data, cited", p: "Built on the City of Chicago Data Portal, Cook County, EPA and Illinois sources. Every number says where it came from." },
  { h: "One bolt of clarity", p: "Every report starts with the single most important thing to do. If you only do one thing, do that." },
];

export function Why() {
  return (
    <section aria-labelledby="why-heading" className="py-12 sm:py-20">
      <div className="mx-auto max-w-[1320px] px-5">
        <div className="overflow-hidden rounded-[34px] bg-[linear-gradient(180deg,#9FC2E6,#DCEAF7_60%,#EEF3F6)] p-4 sm:p-8">
          <div className="grid items-center gap-6 rounded-[26px] bg-night/80 p-6 text-white backdrop-blur sm:p-10 lg:grid-cols-2">
            <h2 id="why-heading" className="disp text-[clamp(44px,5.4vw,80px)] text-white">
              Why Zeus
            </h2>
            <p className="m-0 text-[clamp(18px,1.6vw,22px)] leading-normal">
              First-timers don&apos;t know what they don&apos;t know. Zeus puts the things that most often surprise Chicago renters and buyers in
              one place, for their own neighborhood, and always starts with one clear next step.
            </p>
          </div>
          <ul className="mt-16 grid gap-5 sm:mt-28 md:grid-cols-3">
            {CARDS.map((c, i) => (
              <li key={c.h} className="rounded-[24px] bg-paper/95 p-6">
                <span className="text-sm font-semibold text-ok">{String(i + 1).padStart(2, "0")}</span>
                <h3 className="disp mt-2.5 mb-2.5 text-[28px]">{c.h}</h3>
                <p className="m-0 text-base text-soft">{c.p}</p>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  );
}
