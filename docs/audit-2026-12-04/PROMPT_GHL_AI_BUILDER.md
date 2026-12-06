# Prompt for the GHL AI Automation Builder (everything in ENGLISH)

Paste the whole block into the GHL builder (Medellín Social location). Do not delete anything that exists: only create or rename. All names, options, stages, emails, SMS/WhatsApp texts, task titles and notifications must be in English.

---

Work in this GHL location. Use the existing products ("Barrio Expert Agent" and "Comuna Expert Agent"); do not create new products. Do the following in order, using English for every name, option value, stage, message and task. When done, return a list of everything created with its IDs.

## 0. Clean up product prices
- "Barrio Expert Agent" has 10 duplicate prices of USD 375/month: keep one (USD 375, monthly recurring) and archive the rest.
- "Comuna Expert Agent" has 10 prices mixing USD 2,990 and USD 4,990/month: tell me which is which and do not archive any until I confirm the current one. Give each price a clear English label (e.g. "Comuna Expert – monthly").
- For each product create a monthly recurring Payment Link with hidden fields `zone_code` and `agent_email`. Return the URLs.

## 1. Contact custom fields (create only the missing ones; keep existing field keys unchanged)
`zona_nivel` → name "Zone Level" (key `zona_nivel`, options: barrio, comuna) · "Zone Code" (`zona_codigo`) · "Months" (`meses`, number) · "Payment Ref" (`pago_ref`) · "Slot Status" (`slot_estado`, options: active, expiring, expired) · "Slot End Date" (`slot_fecha_fin`, date) · "Agent Status" (`agent_status`, options: pending, active, rejected, suspended) · "Agent Status Reason" (`agent_status_reason`, long text) · "Profile Photo URL" (`profile_photo_url`) · "Ambassador Neighborhood" (`ambassador_barrio`) · "Ambassador Status" (`ambassador_status`, options: applied, interview, approved, active, rejected) · "Referral Code" (`referral_code`).
Keep the field keys exactly as written (the website writes to those keys); only the display names and option labels are English.
Certification test: the 13 question fields are in Spanish. Keep one field per question (questions 6, 10 and 13 are duplicated), and add an English translation of each question and its answer options in the field's description, because the realtor exam is bilingual.

## 2. Pipelines
Do NOT create a new pipeline: the website already writes to the 4 existing ones by ID ("Realtors", "Local Businesses", "Buyers and Visits", "Ambassadors and Affiliates"). Do not rename, delete or reorder any stage (the site stores their IDs). In "Realtors" the stage "Paid (Listing Member / Featured)" is where the site moves a realtor whose Preferred Realtor slot is active; use that stage in WF-1 and WF-2. Only add two stages at the end of "Realtors": "Slot expiring" and "Slot expired" (used by WF-2).

## 3. Calendars (visit booking)
- Round Robin calendar "Medellín Social Visits" (30 min, 15 min buffer, timezone America/Bogota, email + WhatsApp reminders 24 h and 2 h before, all text in English).
- One personal calendar per agent whose contact has the custom field `ghl_calendar_id`.
- When a visit is booked move the opportunity in "Buyers and Visits" to "Visit scheduled"; when completed, to "Visit completed".

## 4. Workflows (names and every message in English)
**WF-1 "Payment approved → activate slot"** (the critical one)
- Trigger: *Payment received* for "Barrio Expert Agent" or "Comuna Expert Agent".
- Actions: 1) *Custom Webhook* POST `https://<API_PROD>/api/v1/webhook/ghl` with header `X-Webhook-Secret: <GHL_WEBHOOK_SECRET>` and body `{"object_type":"realtor_slot","agent_email":"{{contact.email}}","zona_nivel":"{{contact.zona_nivel}}","zona_codigo":"{{contact.zona_codigo}}","meses":"{{contact.meses}}","pago_ref":"{{order.id}}"}` (Content-Type application/json; `pago_ref` MUST be the unique order/transaction id, never empty or constant: the site refuses the call with 400 otherwise, and uses it as the idempotency key so GHL retries are safe). The webhook answers 200 on success or duplicate, 401 bad secret, 404 agent not found/not active, 409 zone unavailable, 400 bad payload. 2) Add tag `realtor-preferido`. 3) Move the opportunity to the "Realtors" stage "Paid (Listing Member / Featured)". 4) Send a welcome email to the agent. 5) If the webhook returns 409 or 404: create a task for a human with the contact and zone, and email the admin.
**WF-2 "Slot expiring"**: 7 days before Slot End Date move to the "Realtors" stage "Slot expiring" and send a reminder; at expiry move to "Slot expired" and remove tag `realtor-preferido`.
**WF-3 "Agent applied"**: when tag `agent-pending` is added, create an opportunity in "Realtors" stage "New (applied)" and notify the admin.
**WF-4 "Visit requested"**: when tag `visit-requested` is added, notify the assigned agent and send the buyer the "Medellín Social Visits" calendar link.
**WF-5 "Ambassador / affiliate applied"**: with tag `referrer-ambassador` or `referrer-affiliate`, create an opportunity in "Ambassadors and Affiliates" stage "Applied" and send a confirmation.
**WF-6 "New local business"**: with tag `local-business`, create an opportunity in "Local Businesses" stage "New (applied)".
Add an anti-duplicate condition to all (skip if the contact is already in that stage).

## 5. Tags (two phases)
The website code ALREADY emits English tags (deployed with this branch): `agent`, `agent-active|pending|rejected|inactive`, `preferred-realtor`, `zone-barrio-N` / `zone-comuna-N`, `house-realtor`, `visit-requested`, `local-business`, `referrer`, `referrer-ambassador|affiliate`, `owner`, `owner-intake-<new|in-pool|assigned|in-verification|accepted|discarded>`, `buyer`, `intern`, `user`. Workflows above trigger on these English tags.
- Phase A (now): only CREATE the English tags that are missing. Do not rename or delete anything yet. Put test tags under the prefix `test-` (`medellin-social-test`, `test-integracion`, `medellin-social-api-test`).
- Phase B (ONLY when the owner writes "code deployed, rename tags"): rename in place (keeps the contacts): `agent-activo`→`agent-active`, `agent-pendiente`→(merge into existing `agent-pending`), `agent-rechazado`→`agent-rejected`, `visita-solicitada`→`visit-requested`, `negocio-local`→`local-business`, `referidor`→`referrer`, `referidor-embajador`→`referrer-ambassador`, `referidor-afiliado`→`referrer-affiliate`, `realtor-preferido`→`preferred-realtor`, `realtor-casa`→`house-realtor`, `zona-barrio-N`→`zone-barrio-N`, `owner-intake-pendiente`→`owner-intake-new`. Re-point any workflow trigger that used the old names.

## 6. When done
Return: pipeline and stage IDs, calendar IDs, workflow IDs, Payment Link URLs and the `fieldKey` of every custom field created.

---

## Note for the site (not for the builder)
- The English tag code is already in this branch (see `test_tags_emitted_in_english`); Phase B must wait until it is deployed to production, otherwise the sync re-creates the Spanish tags.
- Webhook route is `POST /api/v1/webhook/ghl` (singular `webhook`). Auth today: shared secret in header `X-Webhook-Secret` (or `Authorization: Bearer`); fails closed with 503 if `GHL_WEBHOOK_SECRET` is not set in the API environment. Tested end to end: `api/tests/test_g6_webhook_slot.py`.
- The site does not write the custom fields `zona_nivel`/`zona_codigo`/`meses`; they must come from the Payment Link query params (`GHL_SLOT_CHECKOUT_URL?email=&zona_nivel=&zona_codigo=&meses=`), so the order form must map those params to the contact fields.
