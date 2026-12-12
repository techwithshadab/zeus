import { HomeForm } from "../HomeForm";

/** A quiet Chicago skyline along the bottom of the hero, with the one gold bolt. */
function Skyline() {
  return (
    <svg
      className="pointer-events-none absolute inset-x-0 bottom-0 h-[min(11.8vw,170px)] min-h-[72px] w-full opacity-80"
      viewBox="0 50 1440 170"
      preserveAspectRatio="xMidYMax slice"
      aria-hidden="true"
    >
      <g fill="#C9D9EA">
        <rect x="0" y="120" width="90" height="100" /><rect x="96" y="96" width="60" height="124" /><rect x="520" y="90" width="70" height="130" />
        <rect x="1180" y="104" width="70" height="116" /><rect x="1350" y="116" width="90" height="104" /><rect x="880" y="110" width="80" height="110" />
      </g>
      <g fill="#A9C1DA">
        <rect x="250" y="48" width="44" height="172" /><rect x="296" y="20" width="44" height="200" /><rect x="342" y="62" width="38" height="158" />
        <path d="M1000 220 L1018 30 L1086 30 L1104 220 Z" /><rect x="760" y="92" width="64" height="128" /><rect x="1120" y="76" width="56" height="144" />
      </g>
      <g fill="#8CA8C6">
        <path d="M600 220 V140 q0 -18 24 -18 q24 0 24 18 V220Z" /><path d="M656 220 V150 q0 -18 24 -18 q24 0 24 18 V220Z" />
        <rect x="0" y="168" width="140" height="52" /><rect x="1290" y="160" width="150" height="60" /><rect x="420" y="150" width="110" height="70" />
      </g>
      <path d="M924 54 L912 82 H922 L915 106 L936 74 H926 L934 54 Z" fill="#E3B341" stroke="#B98A1C" strokeWidth="1.2" strokeLinejoin="round" />
    </svg>
  );
}

export function Hero() {
  return (
    <section aria-labelledby="hero-heading" className="relative bg-[linear-gradient(180deg,#DCEAF7_0%,#EAF1F7_45%,#F3EEE5_100%)]">
      <Skyline />
      <div className="relative mx-auto max-w-[1200px] px-4 pt-12 pb-[104px] sm:px-6 sm:pt-20 sm:pb-[min(15vw,200px)]">
        <div className="max-w-[720px]">
          <h1 id="hero-heading" className="h1">
            Home stuff, made clear.
          </h1>
          <p className="lede mt-4">
            Renting, buying, owning or managing a home in Chicago? Ask in plain English. Zeus checks City records, cites every
            source and starts with the one thing to do next.
          </p>
          <div className="mt-8">
            <HomeForm />
          </div>
        </div>
      </div>
    </section>
  );
}
