# GHL prompt (paste into the AI Builder) — Local Business: payment → Featured / Hotspot

> Status: NOT applied. Pricing and the payment model are not decided (owner: Israel). The site publishes
> USD 29 (Hotspot) and USD 99 (Featured) per month in `planes_negocio`; confirm before creating products.
> Everything below must be in English (names, tags, emails, workflow titles).

## Goal
When a local business pays for a plan, the business must become Featured/Hotspot on the site and the admin must be notified.
The site does NOT yet receive a GHL→site webhook for this, so until it exists the workflow ends with an admin task.

## 1. Products & Payment Links
Create two recurring products (monthly) with one Payment Link each. Do not duplicate prices (the Realtor products already have 10 duplicated prices; do not repeat that):
- "Local Business – Hotspot" — USD 29 / month
- "Local Business – Featured" — USD 99 / month
Each Payment Link must collect: business name, email, phone, and the neighborhood. Success URL: `https://medellin.social/negocios/unirse?pago=ok`.

## 2. Pipeline "Local Businesses" (already exists) — make sure these stages exist, in English
New Lead → Contacted → Converted (listed, free) → Paid – Hotspot → Paid – Featured → Churned.

## 3. Workflow "WF-LB-1 Local Business Paid"
Trigger: Order Submitted / Payment Received where product is one of the two above.
Actions, in order:
1. Add tag `local-business-paid-hotspot` or `local-business-paid-featured` (by product).
2. Move the opportunity to "Paid – Hotspot" / "Paid – Featured".
3. Set custom field `business_plan` (dropdown: free, hotspot, featured) and `plan_paid_until` (date = today + 30 days).
4. Create a task for the admin: "Activate <plan> for <business name> in /admin → tiendas (destacado)". Send an internal email to the admin with the same text.
5. Send the customer an email: "We received your payment. Your business will be highlighted within 24 hours."

## 4. Workflow "WF-LB-2 Plan Expiring"
Trigger: custom field `plan_paid_until` is 5 days away. Email the customer a renewal reminder with the Payment Link; if the subscription fails, tag `local-business-payment-failed` and notify the admin.

## 5. Out of scope (do not build)
No coupons, no annual plans, no refund automation until Israel defines the refund policy.
