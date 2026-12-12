# Use Case Catalog — Stoop (unofficial Chicago resident assistant)

> **Status:** Housing has been reviewed (city operations, business/technology and policy expert reviews on 2026-12-12; see [`review-2026-12-12.md`](./review-2026-12-12.md)). Items marked **⚑** wait on a pending decision.
> Rollout order: **Housing first, in depth.** Other Modules are onboarded one at a time, each in depth.
> Facts about laws, programs and datasets must be verified when building (cited Tavily Research, live Data Portal). This catalog says *what we intend to cover*, not verified legal facts.
> **Legal-information boundary:** we explain what a source says and route to people who can advise. We do not apply law to a Resident's facts (see ADR-0004).

Legend:
- **CDP** = Chicago Data Portal (`data.cityofchicago.org`)
- **CCDP** = Cook County Data Portal (`datacatalog.cookcountyil.gov`)
- **T-Search / T-Monitor / T-Entity / T-List / T-Research** = Tavily skills (Monitor, Entity and List still need confirming; the fallbacks are listed in architecture §15)
- **LLM** = Claude reasoning and synthesis over tool output

## Who owns what (Escalation targets depend on this)

| Matter | Owner |
|---|---|
| Building code violations, inspections, permits | City: Dept. of Buildings (DOB) via 311 |
| Code-violation hearings | City: Dept. of Administrative Hearings, or Cook County Circuit Court (Housing Court) |
| Tenant–landlord disputes under the RLTO | **No enforcing agency.** It is a private right of action, so the routes are legal aid and tenant organizations |
| Housing discrimination (incl. source of income) | City: Commission on Human Relations (CCHR); State: IL Dept. of Human Rights |
| Evictions | Cook County Circuit Court; enforced by the Cook County Sheriff; Early Resolution Program |
| Illegal lockout | Chicago Police (CPD) |
| Owner of record and deeds | Cook County Clerk, Recordings division |
| Assessed value, exemptions, appeals | Cook County Assessor, then the Board of Review |
| Tax bills and delinquency | Cook County Treasurer; tax sale via the County Clerk |
| Water bills, lead service lines | City: Dept. of Water Management / Dept. of Finance |
| Vouchers, public housing | Chicago Housing Authority (CHA) |
| Business entity formation, sales tax | State: IL Secretary of State, IL Dept. of Revenue |
| Business licenses | City: BACP |

---

## Module 1 — Housing (BUILD FIRST)

Shared foundation: **Address → Location (Ward from the 2023 boundaries, by spatial join, Community Area, tract) → Building → Parcel**, plus an **Area Profile**.

### 1A. First-Time Home Buyer

| # | Problem | Feature | Solution |
|---|---|---|---|
| H-B1 | "What is this neighborhood like?" | **Area Profile**: the same fields in the same format for every Community Area. Transit, parks, CPS attendance-boundary schools plus CIDT data (SQRP ratings no longer exist), development activity, flooding/sewer-backup reports. **Crime only when asked** (D3): per-capita by category, a 5-year trend for that area, identical format for every area, a reporting-bias caveat, a CPD data link; never compared, ranked or labelled. **No rankings, no "safe/dangerous", no demographics.** Citywide comparisons come from citywide summaries | CDP: CTA stations, Parks, CPS boundaries, Building Permits, 311 (normalized and caveated: 311 volume reflects reporting habits) · LLM writes neutral prose |
| H-B2 | "Is this house a lemon?" | **Property Dossier**: violations (open/closed, plus follow-on hearings), permit history, vacant building status, scofflaw and problem-landlord flags, owner of record vs taxpayer of record | CDP: Building Violations, Building Permits, Vacant Buildings, Building Code Scofflaw List · CCDP: Assessor parcels · Clerk Recordings · DOAH hearings (dataset to be verified) |
| H-B3 | "What should my inspector check?" | **Inspection Prep**: a checklist based on building age and type plus violation history (pre-1978 lead paint, **lead service line lookup**, porches, sewer backup, knob-and-tube) | Dossier + DWM lead service line inventory + T-Research · licensed inspectors via T-List (neutral order, no paid placement) |
| H-B4 | "What paperwork, and when?" | **Document Checklist & Timeline**: pre-approval → offer → attorney review → inspection → appraisal → **water Full Payment Certificate (needed for city transfer stamps)** → closing | Curated knowledge base + LLM · Journey Run tracking |
| H-B5 | "What are the legal steps?" | **Legal Explainer** (information only): attorney-review period, disclosures, transfer taxes, title, condo documents | T-Research with citations · knowledge base · ends with a referral to an attorney or legal aid |
| H-B6 | "Which insurance?" | **Insurance Explainer & Comparator**: HO-3 vs HO-6, **sewer-backup rider** (Chicago basement flooding is mostly sewer backup, not FEMA flood zones), flood, gaps; compares quotes the Resident uploads. No recommendations, no links to buy, no compensation from carriers (ADR-0005) | T-List/T-Entity (carrier facts, complaint ratios) · T-Research · Document intake |
| H-B7 | "Is there money to help me buy?" | **Assistance Finder**: City, County and IHDA programs; "may qualify" pre-screen, anonymous by default | T-Research + Web Watch |
| H-B8 | "What will it really cost per month?" | **True Cost Estimator**: mortgage, tax **without the seller's exemptions and allowing for reassessment**, insurance, HOA, utilities | CCDP Assessor/Treasurer · deterministic calculator |
| H-B9 | "Tell me if something changes." | **Watch** on Building/Parcel | Data Watch over snapshots (no tenant-identifying 311) |

### 1B. Renter

| # | Problem | Feature | Solution |
|---|---|---|---|
| H-R1 | "Is this building trustworthy?" | **Building Check**: violation history, aggregated and delayed 311 counts (small buildings suppressed), scofflaw/problem-landlord, owner of record (can show "held in a land trust / LLC, owner not identifiable") | CDP · Clerk Recordings · T-Entity on **management companies and LLCs only** |
| H-R2 | "Is this listing a scam?" | **Listing Sanity Check**: the address exists, the listed contact vs **Assessor taxpayer of record**, price vs area, red flags. A land-trust result is **not** treated as a red flag | CCDP · T-Search · LLM heuristics |
| H-R3 | "What are my rights?" | **Tenant Rights Explainer**: RLTO, heat ordinance, Fair Notice, source of income, Just Housing, **IL Immigrant Tenant Protection Act** | Knowledge base + T-Research, cited |
| H-R4 | "Landlord won't fix X." | **Issue Resolution Guide**: document it → 311 for code issues (DOB) → legal aid or tenant organization for RLTO issues → CPD for lockouts. Letter = factual blanks filled on a vetted legal-aid/tenant-organization template (ADR-0004) | Escalation Registry · Handoff Packet |
| H-R5 | "Is this lease clause OK?" | **Lease Clause Explainer** (ADR-0004): "this clause *may conflict with* RLTO §X; confirm with legal aid". Never "this is legal" | Document intake + knowledge base · referral |
| H-R6 | "Help me find affordable housing." | **Affordable Housing Finder**: CHA public housing and waitlists, Housing Choice Voucher rights, ILHousingSearch.org, ARO units, Affordable Rental Housing Developments (no live vacancies) | CDP + T-List |
| H-R7 | "Eviction / rent help" | **Eviction & Rental Assistance Guide**: always routed to the Early Resolution Program and legal aid; no deadline advice for the Resident's own case | T-Research + Web Watch · Escalation |

### 1C. Landlord

| # | Problem | Feature | Solution |
|---|---|---|---|
| H-L1 | "What must I do?" | **Compliance Checklist**: RLTO summary, deposits and interest, smoke/CO detectors, lead, heat, bed bugs, voucher acceptance (source of income) | Knowledge base + T-Research |
| H-L2 | "Open issues on my property?" | **Property Compliance Monitor**: violations, permits, hearings. **Never alerts on individual 311 requests filed by tenants** (protects against retaliation) | CDP + snapshots |
| H-L3 | "Can I short-term rent it?" | **House Share Eligibility**: House Share Prohibited Buildings List, Restricted Residential Zones, registration | CDP (BACP list, zoning) · T-Research |
| H-L4 | "How do I screen or evict lawfully?" | **Lawful Process Explainer**: Just Housing, source of income, notice types (information only). **No lookups of tenants or applicants** | Knowledge base · referral |
| H-L5 | "Draft my notices." | **Official Forms Guide** (drafter cut, ADR-0004): links official Cook County/IL court forms and explains each | Knowledge base · referral |
| H-L6 | "What's fair rent here?" | **Market Rent Context** | T-Search/T-Research |

### 1D. Homeowner (property tax), added after review

| # | Problem | Feature | Solution |
|---|---|---|---|
| H-H1 | "Am I getting every exemption?" | **Exemption Checker**: homeowner, senior, Senior Freeze, disabled, veterans | CCDP Assessor · T-Research |
| H-H2 | "Can I appeal my assessment?" | **Appeal Calendar** by township (Assessor → Board of Review) | T-Monitor/Web Watch on the Assessor and BOR calendars |
| H-H3 | "I'm behind on taxes." | **Tax Bill & Delinquency Guide**: Treasurer, tax sale risk, help resources | Treasurer · Escalation |
| H-H4 | "Water bill / Utility Billing Relief" | **Water & Utility Help** | DWM/Finance · T-Research |

---

## Module 2 — City Hall Decoded

**⚑ Order within the Module to be set by real 311 volume** (Streets & San, CDOT, Water and Finance dominate).

| # | Problem | Feature | Solution |
|---|---|---|---|
| C-1 | "Which permit do I need?" | **Permit Navigator** (incl. note that zoning changes depend on the alderperson) | Knowledge base + T-Research · CDP permits nearby |
| C-2 | "What's on the council agenda?" | **Meeting Digest** | **Clerk's eLMS API** (not page scraping) · LLM summary |
| C-3 | "Who's my alderperson / who do I call?" | **Who-To-Call** | CDP Wards (2023–) via spatial join · Escalation Registry |
| C-4 | "What's the rule for X?" | **Local Rules Explainer** | T-Research (cites code sections) |
| C-5 | "Alert me when policy hits my ward." | **Policy Watch** | eLMS + Web Watch |
| C-6 | "File a 311 request properly." | **311 Assistant**: builds a Handoff Packet (whether the Open311 API still works after the CHI311 migration needs verifying) | CDP 311 (post-Dec-2018 dataset) |
| C-7 | "Tickets, fees and bills" ⚑ | Parking tickets, boots and tows, city sticker, residential parking zones, CityKey | CDP Towed Vehicles · Finance/Clerk · T-Research |
| C-8 | "Everyday city services" ⚑ | Carts, bulk pickup, rodents, graffiti, potholes, lights | 311 Handoff Packets |

## Module 3 — Main Street

| # | Problem | Feature | Solution |
|---|---|---|---|
| M-1 | "How do I open a business?" | **Business Launch Wizard**: **State steps first (IL SOS entity formation, IDOR sales tax)** → BACP license → zoning (Zoning Districts) → permits → health inspection | CDP Business Licenses, Zoning · T-Research |
| M-2 | "Good location?" | **Market Snapshot**: competitors and license density. Uses no neighborhood demographics for steering | CDP · T-List |
| M-3 | "How do I find customers?" | **Customer Discovery**: events, chambers, neighborhood groups | T-List + T-Search |
| M-4 | "Funding?" | **Funding Finder**: SBIF (a DPD TIF grant), other grants and loans | T-Research + Web Watch |
| M-5 | "Stay compliant" | **Compliance Calendar** | CDP Food Inspections, Licenses · Web Watch |
| M-6 | "Who are my competitors?" | **Competitor Profiles** (businesses only) | T-Entity |

## Module 4 — Ready for Anything

| # | Problem | Feature | Solution |
|---|---|---|---|
| R-1 | "Storm or heat coming?" | **Hazard Briefing** | NWS alerts API · T-Search |
| R-2 | "Warming or cooling center near me?" | **Help Near Me** | DFSS/OEMC pages via T-Extract (no verified live CDP dataset) |
| R-3 | "Is the air safe?" | **Air Quality Advisor** | AirNow API |
| R-4 | "Power or gas out? Shutoff?" | **Outage & Shutoff Help**: ComEd/Peoples Gas, ICC winter moratorium, LIHEAP via CEDA | T-Search/Web Watch |
| R-5 | "Is my route closed?" | **Road Closures** | CDP CDOT permits · T-Search |
| R-6 | "Where can I get help?" | **Resource Finder**: DFSS centers, food, shelter, Red Cross for fire displacement | T-List + CDP |
| R-7 | "Make a plan." | **Preparedness Plan** | LLM + Profile |

---

## Cross-cutting (Core)

Location Resolution · Citations · Watches · Document intake · **Resolve-or-Escalate with the Escalation Registry** · **Emergency taxonomy with fixed routes** · Guardrails · Languages · Accessibility (WCAG 2.1 AA).
