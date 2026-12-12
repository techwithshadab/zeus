# Context Map

| Context | Glossary | Status |
|---|---|---|
| **Resident Assistant (Stoop)**: helps Chicago Residents resolve needs or escalate them properly | [`CONTEXT.md`](./CONTEXT.md) | Building now |
| **City Operations** (staff console): City Staff triage incoming Tickets and emails, with agents classifying, routing and drafting replies, and a human approving | _not yet written_ | Designed later; needs a City partnership and access to its systems |

## Relationships

- **Resident Assistant → City Operations:** an Escalation produces a Handoff Packet. Today the Resident submits it themselves (311, email, phone). Once City Operations exists, a Handoff Packet becomes an incoming Ticket there. The packet format is the contract between the two contexts.
- Neither context reads the other's data store.
- Once a Handoff Packet reaches the City it may become a **public record** (Illinois FOIA, Local Records Act). Packets carry only the fields needed, need an explicit consent step from the Resident, and come with a FOIA notice.
