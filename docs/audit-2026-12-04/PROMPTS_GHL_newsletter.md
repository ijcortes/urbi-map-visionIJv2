# GHL prompt — Newsletter (paste into the AI Builder)

Context: the website now does double opt-in. A subscriber is only `newsletter_activo` after clicking the confirmation link the site emails; GHL must NEVER email someone who has not confirmed.

1. Create a workflow "WF-NEWS Newsletter send" that sends the newsletter ONLY to contacts tagged `newsletter-confirmed` (create the tag; NOTE: the site code does NOT push this tag yet — a follow-up must call GHL from `/usuario/newsletter/confirmar`; until then the owner must treat the site DB `usuarios.newsletter_activo` as the source of truth).
2. Every newsletter email must include an unsubscribe link. Use the per-contact URL stored in the custom field `newsletter_unsubscribe_url` (text, create it). The site can generate it with `newsletter_baja_url(email)` (HMAC-signed, GET /api/v1/usuario/newsletter/baja?e=...&t=...); pushing it to the GHL contact is NOT implemented yet.
3. Add the footer: company legal name, address and the unsubscribe link (legal data pending from the owner; leave placeholders `{{legal_name}}`, `{{legal_address}}`).
4. Everything in English: workflow names, tags, field labels.
