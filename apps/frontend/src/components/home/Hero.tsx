import Link from "next/link";

function Skyline() {
  return (
    <svg className="absolute inset-0 h-full w-full" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMax slice" aria-hidden="true">
      <defs>
        <linearGradient id="hFar" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#A9C1DA" /><stop offset="1" stopColor="#C9D8E6" /></linearGradient>
        <linearGradient id="hMid" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#7F9AB8" /><stop offset="1" stopColor="#9DB2C8" /></linearGradient>
        <linearGradient id="hNear" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#4F6782" /><stop offset="1" stopColor="#5E7590" /></linearGradient>
      </defs>
      <g fill="#fff" opacity=".9"><ellipse cx="300" cy="150" rx="150" ry="26" /><ellipse cx="1120" cy="110" rx="170" ry="26" /></g>
      <g fill="url(#hFar)"><rect x="0" y="520" width="90" height="380" /><rect x="95" y="470" width="60" height="430" /><rect x="560" y="430" width="70" height="470" /><rect x="1180" y="460" width="70" height="440" /><rect x="1355" y="480" width="85" height="420" /></g>
      <g fill="url(#hMid)"><rect x="250" y="300" width="46" height="600" /><rect x="296" y="230" width="46" height="670" /><rect x="342" y="330" width="40" height="570" /><path d="M940 900 L962 260 L1048 260 L1070 900 Z" /><rect x="800" y="420" width="70" height="480" /><rect x="1090" y="380" width="70" height="520" /></g>
      <g fill="url(#hNear)"><path d="M612 900 V560 q0 -24 28 -24 q28 0 28 24 V900Z" /><path d="M676 900 V575 q0 -24 28 -24 q28 0 28 24 V900Z" /><rect x="0" y="640" width="120" height="260" /><rect x="1300" y="610" width="140" height="290" /><rect x="760" y="610" width="120" height="290" /></g>
      <rect x="0" y="800" width="1440" height="100" fill="#6F92B3" />
      <g fill="#fff"><ellipse cx="796" cy="128" rx="74" ry="24" /><ellipse cx="754" cy="116" rx="40" ry="24" /><ellipse cx="832" cy="106" rx="42" ry="26" /></g>
      <path d="M800 148 L768 220 H792 L776 304 L828 202 H800 L818 148 Z" fill="#E3B341" stroke="#B98A1C" strokeWidth="2" strokeLinejoin="round" />
    </svg>
  );
}

export function Hero() {
  return (
    <section className="relative overflow-hidden bg-[linear-gradient(180deg,#BFD8F0_0%,#DCEAF7_42%,#EEF3F6_70%,#F3EEE5_100%)]">
      <Skyline />
      <div className="absolute inset-0 bg-[linear-gradient(180deg,rgba(243,238,229,.88)_0%,rgba(243,238,229,.55)_60%,rgba(243,238,229,.2)_100%)] lg:bg-[linear-gradient(90deg,rgba(243,238,229,.94)_0%,rgba(243,238,229,.65)_40%,rgba(243,238,229,0)_65%)]" aria-hidden="true" />
      <div className="relative mx-auto max-w-[1320px] px-5 pt-16 pb-24 sm:pt-28 sm:pb-40">
        <div className="max-w-[46rem]">
          <h1 className="disp text-[clamp(46px,6.3vw,100px)] [font-stretch:72%]">
            Your first Chicago home,
            <br />
            <span className="hl">a bolt of clarity.</span>
          </h1>
          <p className="mt-6 mb-7 max-w-[31em] text-[clamp(18px,1.6vw,21px)] text-[#2A3441]">
            Renting a two-flat in Logan Square? Buying a bungalow in Portage Park? Zeus is a plain-English guide to your rights, what to
            check, what insurance runs and radon, neighborhood by neighborhood.
          </p>
          <div className="flex flex-wrap gap-3.5">
            <Link className="pill pill-dark" href="#hoods">
              Explore neighborhoods
            </Link>
            <Link className="pill bg-paper/70" href="#ask">
              Ask Zeus
            </Link>
          </div>
        </div>
        <p className="mt-14 flex max-w-[360px] items-center gap-5 rounded-[28px] bg-night/80 px-6 py-5 text-white backdrop-blur">
          <span className="disp text-6xl leading-none">77</span>
          <span className="text-[14.5px] leading-snug">Chicago community areas, each with its own rents, risks and rules. Zeus makes yours clear.</span>
        </p>
      </div>
    </section>
  );
}
