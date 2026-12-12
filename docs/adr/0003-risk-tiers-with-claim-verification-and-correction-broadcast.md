# Risk Tiers with claim-level verification and correction broadcast

Wrong answers about life safety, rights or money can directly harm Residents. So every answer and Advisory gets a **Risk Tier**, and the controls get stricter with the tier.

- **T1 Life-safety:** pre-approved templates and fixed routes only; no free generation; two-person approval; 100% eval gate; kill switch per Playbook.
- **T2 Rights, money and eligibility:** claims must rest on official or vetted sources. Every claim is verified against the exact cited passage after generation. Unsupported claims are removed, or the answer abstains and escalates. Deadlines and amounts come only from structured data or quoted text.
- **T3 General information:** grounded with Citations and a post-generation check.

Every output records the model, prompt, skill or Playbook version, the sources and the data snapshot. If an answer or Advisory turns out to be wrong, a **Correction** is sent to every Resident who received the claim, and the case is logged as an incident and added as an eval regression item.

## Considered options

- **The same controls for every answer:** either too weak for life safety or too slow and expensive for general questions.
- **Human review of every T2 answer:** the safest, but it can't scale for a free public service. Sampled review plus automatic claim verification was chosen instead.

## Consequences

- T2 answers are slower (an extra verification pass) and sometimes abstain when a fully generated answer might have been right. We accept less coverage in exchange for correctness.
- Keeping recipient-level records of who was told what is required. It must stay within the privacy retention schedule, so correction is possible only within the retention window.
