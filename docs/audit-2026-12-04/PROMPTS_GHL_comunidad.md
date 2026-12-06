# GHL prompt — Ambassadors, affiliates, interns (paste into the GHL AI Builder, in English)

Context: the site now reviews applications itself (admin approves/rejects; the applicant gets an email with the result and, for ambassadors/affiliates, a referral code). GHL only needs to mirror the contact. Do NOT create payment or commission automations (commission scheme is still undecided).

1. Custom fields (Contact): `referral_code` (text), `referral_program` (dropdown: ambassador, affiliate, intern), `application_status` (dropdown: new, approved, rejected).
2. Tags to use (English only): `ambassador`, `affiliate`, `intern`, `application-approved`, `application-rejected`.
3. Pipeline "Community Programs" with stages: New application → Approved → Rejected. Create one opportunity per applicant when the tag `ambassador`, `affiliate` or `intern` is added.
4. Workflow "Application received": trigger = tag added (`ambassador`/`affiliate`/`intern`); action = internal notification to the team with the applicant name and program. Do not send a second email to the applicant (the site already sends it).
5. Do not send any message that mentions commission amounts or percentages.
