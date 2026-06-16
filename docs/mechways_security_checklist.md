# Mechways ERP Security Checklist

- Set `DEBUG=False` in production.
- Store `SECRET_KEY` in environment variables only.
- Lock `ALLOWED_HOSTS` to `erp.mechways.com` and any approved domains.
- Set `CSRF_TRUSTED_ORIGINS=https://erp.mechways.com`.
- Enable HTTPS.
- Enable secure cookies:
  `SESSION_COOKIE_SECURE=True`
  `CSRF_COOKIE_SECURE=True`
- Enable HSTS after HTTPS is confirmed:
  `SECURE_HSTS_SECONDS=31536000`
- Use strong passwords for all staff.
- Disable inactive staff users promptly.
- Review staff roles regularly.
- Keep Django admin restricted to superusers and Mechways System Admin users.
- Keep daily staff in `/portal/`.
- Back up PostgreSQL and `MEDIA_ROOT` regularly.
- Test restore procedures.
- Keep `MECHWAYS_PAYMENT_WEBHOOK_TOKEN` private.
- Do not store bank passwords, API keys, Stripe/Square secrets, or email passwords in code.
- Update dependencies regularly and test before production rollout.
