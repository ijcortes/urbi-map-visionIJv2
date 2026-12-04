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

## 2. Pipeline "Preferred Realtor"
Stages in order: Interested → Checkout sent → Paid / Active → Expiring → Expired.
Rename the existing stage labels to be consistent in English (they already are in the other 4 pipelines; do not change those).

## 3. Calendars (visit booking)
- Round Robin calendar "Medellín Social Visits" (30 min, 15 min buffer, timezone America/Bogota, email + WhatsApp reminders 24 h and 2 h before, all text in English).
- One personal calendar per agent whose contact has the custom field `ghl_calendar_id`.
- When a visit is booked move the opportunity in "Buyers and Visits" to "Visit scheduled"; when completed, to "Visit completed".

## 4. Workflows (names and every message in English)
**WF-1 "Payment approved → activate slot"** (the critical one)
- Trigger: *Payment received* for "Barrio Expert Agent" or "Comuna Expert Agent".
- Actions: 1) *Custom Webhook* POST `https://<API_PROD>/api/v1/webhook/ghl` with header `X-Webhook-Secret: <GHL_WEBHOOK_SECRET>` and body `{"object_type":"realtor_slot","agent_email":"{{contact.email}}","zona_nivel":"{{contact.zona_nivel}}","zona_codigo":"{{contact.zona_codigo}}","meses":1,"pago_ref":"{{order.id}}"}`. 2) Add tag `realtor-preferido`. 3) Move the opportunity to "Paid / Active". 4) Send a welcome email to the agent. 5) If the webhook returns 409 or 404: create a task for a human with the contact and zone, and email the admin.
**WF-2 "Slot expiring"**: 7 days before Slot End Date move to "Expiring" and send a reminder; at expiry move to "Expired" and remove tag `realtor-preferido`.
**WF-3 "Agent applied"**: when tag `agent-pendiente` is added, create an opportunity in "Realtors" stage "New (applied)" and notify the admin.
**WF-4 "Visit requested"**: when tag `visita-solicitada` is added, notify the assigned agent and send the buyer the "Medellín Social Visits" calendar link.
**WF-5 "Ambassador / affiliate applied"**: with tag `referidor-embajador` or `referidor-afiliado`, create an opportunity in "Ambassadors and Affiliates" stage "Applied" and send a confirmation.
**WF-6 "New local business"**: with tag `negocio-local`, create an opportunity in "Local Businesses" stage "New (applied)".
Add an anti-duplicate condition to all (skip if the contact is already in that stage).

## 5. Tags
Do NOT rename or delete the existing tags: the website still emits the Spanish ones (`agent-activo`, `agent-pendiente`, `agent-rechazado`, `visita-solicitada`, `negocio-local`, `referidor-*`, `zona-barrio-N`) and renaming them would break the sync. Only create English tags that are missing: `slot-expiring`, `slot-expired`, `zone-comuna-N`. Put all test tags under the prefix `test-` (`medellin-social-test`, `test-integracion`, `medellin-social-api-test`).

## 6. When done
Return: pipeline and stage IDs, calendar IDs, workflow IDs, Payment Link URLs and the `fieldKey` of every custom field created.

---

## Note for the site (not for the builder)
Tag names and option values the code emits are still Spanish (`agent-activo`, `visita-solicitada`, …). Making those English means changing `api/utils/ghl_client.py`, deploying, and only then renaming them in GHL (otherwise the sync breaks). That is a separate task.
