# Prompt GHL (AI Builder) — pago de slot Preferred Realtor → activación

Pegar tal cual en el AI Builder de GoHighLevel. Todo en inglés. Lo implementado en el sitio:
`POST /api/v1/realtor-preferido/checkout` devuelve `GHL_SLOT_CHECKOUT_URL?email=&zona_nivel=&zona_codigo=&meses=`;
el webhook `POST /api/v1/webhooks/ghl` (header de secreto actual) activa el slot al recibir `object_type=realtor_slot`.

```
Build the following in this sub-account, all names/labels/emails in ENGLISH:

1. PAYMENT LINK / ORDER FORM "Preferred Realtor Slot"
   - Products: reuse "Barrio Expert Agent" (monthly) and "Comuna Expert Agent" (monthly). Remove the 10 duplicated
     price entries on Barrio Expert Agent, keep ONE recurring monthly price per product (price to be confirmed by the owner).
   - Collect and PRE-FILL from URL query params: email, zona_nivel (barrio|comuna), zona_codigo, meses.
     Store the last three as contact custom fields: zona_nivel, zona_codigo, meses (text/number).
   - Payment provider: Stripe. After success redirect to https://<site>/realtor/dashboard?pago=ok.

2. WORKFLOW "WF-PAY Slot paid"
   Trigger: Order Form Submission / Payment Received (Stripe) for the two products above.
   Actions:
   a) Add tag "preferred-slot-paid".
   b) Webhook (POST, JSON) to https://<site>/api/v1/webhooks/ghl with the custom header used by the existing
      GHL webhook (secret provided by the owner). Body:
      {"object_type":"realtor_slot","agent_email":"{{contact.email}}","zona_nivel":"{{contact.zona_nivel}}",
       "zona_codigo":"{{contact.zona_codigo}}","meses":"{{contact.meses}}","pago_ref":"{{order.id}}"}
      pago_ref MUST be the unique order/transaction id (idempotency key; never empty or constant).
   c) If the webhook returns non-2xx: create an internal task "Paid slot NOT activated - review in admin
      /realtor-preferido/admin/pagos-huerfanos" assigned to the owner and send an internal notification email.
   d) On 2xx: send the realtor an email "Your Preferred Realtor slot is active" (English).

3. Do not delete or rename any existing tag or workflow.
```

Verificación (Claude, solo lectura, cuando Israel confirme): link de pago existe, workflow publicado, header presente.
