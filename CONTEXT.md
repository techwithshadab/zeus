# Stoop — Domain Glossary

**Stoop** is an unofficial, independent and free AI assistant that helps Chicago residents get through city life: housing, City Hall, small business, and emergencies. It is not affiliated with the City of Chicago.

## Language

### Structure of the product

**Module**:
A self-contained domain area that is onboarded as one unit, bringing its own Journeys, knowledge, evals and entry point.
_Examples_: Housing, City Hall Decoded, Main Street, Ready for Anything.
_Avoid_: Track (that's the hackathon's word), vertical, use-case category.

**Journey**:
One persona's guided path towards a goal inside a Module. This is the word residents see.
_Examples_: First-Time Buyer, Renter, Landlord (all in Housing).
_Avoid_: Flow, workflow, use case.

**Capability**:
One discrete thing the assistant can do for a resident, owned by a Module or by Core.
_Examples_: Area Profile, Property Dossier, Insurance Comparator.
_Avoid_: Feature (fine in product talk, but not in the model), skill, tool.

**Core**:
The shared layer of Capabilities that belong to no single Module. A Capability used by more than one Module must live in Core.
_Examples_: Location Resolution, Citations, Watches, Document Intake.

**Handoff**:
Moving a resident's request from one Module to another through the router. Modules never call each other directly.

### People and what we keep about them

**Resident**:
Anyone using the assistant, whether or not they have signed in. Residents start anonymous.
_Avoid_: User (too generic), citizen (not everyone is one), customer.

**Account**:
An optional sign-in a Resident creates when they want something kept. Their anonymous session merges into it.

**Profile**:
The saved situation of a Resident with an Account: persona(s), household, budget, addresses of interest. Journeys read it so they don't ask the same questions twice.

**Document**:
A file a Resident uploads (lease, insurance quote, disclosure). For anonymous Residents it exists only for the session. On an Account it is kept encrypted, the Resident can delete it, and it expires after a retention period.

**Conversation**:
A thread of messages between a Resident and the assistant. It belongs to the Resident, not to a Journey. One Conversation can move through several Journeys and Modules through Handoffs.

**Journey Run**:
One Resident's progress through one Journey (which steps are done or pending). It lasts across many Conversations.
_Avoid_: Session (that means a browser session), case.

### Resolving or escalating

**Outcome**:
How a Resident's request ends: **Resolved** (the assistant fully answered or completed it), **Escalated** (a human or organization has to act) or **Emergency** (sent to a fixed emergency route such as 911, 988, a gas or DV hotline). 311 is never an Emergency route. Every request ends with exactly one Outcome.

**Escalation Registry**:
The curated list of who owns which kind of problem (City department, Cook County office, State agency, court or nonprofit), how to reach them, and what typically happens next.

**Jurisdiction**:
Which level of government owns a matter: City of Chicago, Cook County, State of Illinois or federal. Residents rarely know this, so the assistant must. For example, property tax belongs to the County, and RLTO disputes have no enforcing agency.

**Escalation**:
Passing a Resident's need to a named human party (a city department or 311 request type, an alderperson's office, legal aid, a tenant organization), with a Handoff Packet ready and an honest expectation of what happens next.
_Avoid_: Handoff (that means moving between Modules inside the assistant).

**Handoff Packet**:
Everything the receiving party needs, gathered for the Resident: the right department or request type, the Location, a description, photos or Documents, and what has already been tried.

**Resolvability**:
How much of a kind of request an agent can resolve without a human. Each 311 request type is classed as *informational*, *needs field work* or *needs a decision*.

### Data

**Source Record**:
One row from an official source (a Chicago Data Portal dataset, the Cook County Assessor) or one fetched web page. Every fact we show a Resident traces back to one.

**Citation**:
The link shown to a Resident from a claim in an answer to the Source Record(s) that support it.

**AI-Ready Dataset**:
A dataset that agents are allowed to use. To qualify, its rows are resolved to canonical entities, every field has a documented meaning, it passes quality and freshness checks, every row carries its provenance, personal data is masked, and it is offered in summarized form. A dataset that fails these checks is **Degraded**, and agents must say so whenever they use it.

### Places

**Property**:
The word Residents use for "the place I'm asking about". It is **not** a modeled entity. Internally it resolves to an Address, a Building and, when known, a Parcel.

**Address**:
A normalized street address. Several Addresses can belong to one Building (corner lots, address ranges).
_Avoid_: Location (that's the resolved coordinates and areas, see below).

**Building**:
A physical structure. Building violations, building permits, 311 requests and vacancy records attach to it.

**Parcel**:
A Cook County tax parcel, identified by its 14-digit PIN. Taxes, ownership and assessed value attach to it. A condo Building has one Parcel per unit.
_Avoid_: Lot, unit (a unit is a Parcel only when it has its own PIN).

**Owner of Record** / **Taxpayer of Record**:
The deeded owner (Cook County Clerk, Recordings) versus the person or company that receives the Parcel's tax bill (Assessor). They often differ, and land trusts and LLCs can hide the owner.
_Avoid_: "Owner" on its own when the source is the Assessor.

**Location**:
What an Address resolves to: coordinates plus the Ward, Community Area and census tract that contain them.

**Ward** / **Community Area**:
Chicago's 50 political districts (each with an alderperson) and its 77 stable neighborhoods used for statistics. An Area Profile is built per Community Area.

### Staying informed

**Watch**:
A Resident's standing request (it needs an Account) to be told when something about a subject changes. The subject can be a Building, a Parcel, a Ward, a Community Area or a topic. A Watch lasts until the Resident removes it, or 12 months unless renewed.
_Avoid_: Subscription, follow.

**Data Watch** / **Web Watch**:
A Watch whose changes are detected in our ingested datasets, or a Watch on web pages tracked through Tavily Monitor.

**Substantive Change**:
A change that is worth telling a Resident about: a new record or a change of status (e.g. a violation opened, closed or reopened). Corrections to metadata are not substantive. Each subject type defines its own rules.

**Alert**:
The notice created for a Watch when a Substantive Change happens. It explains in plain language what changed and why it matters to this Resident. It is delivered to the in-app inbox and by email (instantly or as a digest).
_Avoid_: Notification (that's how an Alert is delivered, not the Alert itself).

### Safety and accountability

**Risk Tier**:
How much harm a wrong output could do, which decides the controls applied: **T1 Life-safety**, **T2 Rights, money and eligibility**, **T3 General information**.

**Abstention**:
When the assistant deliberately does not answer because it can't verify the claim, and offers an Escalation instead. An Abstention is a correct outcome, not a failure.

**Correction**:
A message sent to every Resident who received a claim later found to be wrong, through the channel where they first got it.

**Source Trust Level**:
How much a source can be relied on: official government > vetted nonprofit > reputable news > other web. T2 claims need official or vetted sources.

### Reaching Residents

**Channel**:
How a Resident reaches the assistant or receives Alerts and Advisories: web (installable phone app), SMS, and later voice. SMS handles Advisories, Alerts, T3 questions and Handoff Packets only.

**Navigator**:
A trusted helper at a partner organization (library, community organization, tenant union, alderperson's office) who uses the assistant on behalf of a Resident who is present and consents. A Navigator keeps no case data. Each session is separate and ends with nothing retained on the Navigator's side.
_Avoid_: Agent (that means an AI agent), caseworker (implies a case file).

**Partner Organization**:
An organization whose staff are approved as Navigators.

### Insight for government

**Civic Pulse**:
Aggregated, anonymised insight into what Residents need: demand by topic, area and week; Escalations by department; Information Gaps; Playbook reach; an equity view. It is published openly, at most weekly. Any cell with fewer than about 20 Residents is suppressed, and no unsuppressed view exists without a formal agreement.

**Information Gap**:
A question the assistant abstained on because no official source answers it clearly, or because official sources contradict each other. Reported to the City so the source can be fixed.

### Acting before Residents ask

**Signal**:
Something that has happened or is forecast in the city and may affect Residents: a weather alert, an air quality reading, a large event permit, road closures, an ordinance passing, a deadline window opening, a trend in city data.
_Avoid_: Event (too vague), trigger (that's the mechanism, not the thing).

**Playbook**:
A versioned, human-reviewed plan for responding to one kind of Signal. It is split into **Before / During / After** phases, and each step has targeting rules, actions and an Impact Level. The assistant can personalise wording inside a Playbook but cannot add instructions to it.

**Impact Level**:
What a Playbook step does for a Resident: **Descriptive** (what is happening), **Informative** (what it means), **Preventive** (what to do before), **Prescriptive** (what to do now) or **Action-oriented** (do it now: a Handoff Packet, a registration, a report).

**Advisory**:
A message the system starts from a Signal through a Playbook, sent to Residents who opted in and match its targeting. For life-safety Signals, an Advisory relays and links the official alert and never replaces it.
_Avoid_: Alert (an Alert comes from a Resident's own Watch).

**Segment**:
A group of Residents targeted by one Advisory variant (Community Area or Ward × persona × language). Advisories are written per Segment, not per person.

## Relationships

- A **Signal** activates zero or more **Playbooks**. A **Playbook** phase produces **Advisories** for matching **Segments** of opted-in **Residents**.

- A **Watch** produces zero or more **Alerts**. Each **Alert** comes from one **Substantive Change**.

- An **Address** belongs to one **Building**. A **Building** has one or more **Addresses** and one or more **Parcels**.
- A Property Dossier covers one **Building** plus the selected **Parcel**, if there is one.

- A **Resident** has zero or one **Account**. An **Account** has one **Profile**.
- **Documents** belong to a session, or to an **Account** if the Resident has one.

- A **Module** contains one or more **Journeys**.
- A **Journey** uses **Capabilities** from its own **Module** and from **Core**, never from another Module.
- A request that belongs to another **Module** goes through a **Handoff**.

## Example dialogue

> **Dev:** "The Landlord asks whether a back porch needs a permit. Do we call the City Hall Permit Navigator from inside Housing?"
> **Domain expert:** "No. Housing does a **Handoff** to the City Hall **Module** through the router. If Housing keeps needing it, that **Capability** gets promoted to **Core**."

## Flagged ambiguities

- "Use case" was used for Module, Journey and Capability at different times. Resolved: use one of those three terms instead.
- "Skill" means a Tavily skill (Search, Monitor, Entity, List, Research) or a Claude Agent Skill. It is never a domain term for a Capability.
