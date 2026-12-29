from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(prefix='/legal', tags=['legal'])

PAGES = {
    'privacy-policy': ('Privacy policy', 'BMAP22 will document what personal data it collects, why it is used, retention periods, user choices and the contacts approved before production launch.'),
    'terms-and-conditions': ('Terms and conditions', 'These terms define acceptable marketplace conduct, account responsibilities, opportunity listings and the limits of services that are not yet connected.'),
    'community-guidelines': ('Community guidelines', 'BMAP22 is a professional community. Do not post scams, harassment, impersonation, abusive content or misleading opportunities.'),
    'safety-and-reporting': ('Safety and reporting', 'Never pay to obtain a job. Verify employers independently, protect personal information and report suspicious jobs, profiles, messages or posts.'),
    'payments-and-refunds': ('Payments and refunds', 'Payment processing is not configured in this backend foundation. No transaction, commission or refund should be represented as successful until an approved provider confirms it.'),
    'account-deletion': ('Account deletion', 'Users may request deletion through the configured account workflow. Retention and legal obligations must be confirmed before production launch.'),
}

@router.get('/{slug}', response_class=HTMLResponse)
def legal(slug: str):
    title, body = PAGES.get(slug, ('Legal information', 'This legal page is not available.'))
    links = ' '.join(f'<a href="/legal/{key}">{value[0]}</a>' for key, value in PAGES.items())
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{title} · BMAP22</title><style>body{{font-family:Arial,sans-serif;max-width:760px;margin:0 auto;padding:32px;color:#0b1433;line-height:1.6}}header{{background:#0057e7;color:white;padding:20px;border-radius:16px}}a{{color:#0057e7;margin-right:12px}}nav{{margin:24px 0;line-height:2}}</style></head><body><header><strong>BMAP22</strong><h1>{title}</h1><small>Document version: foundation-0.1 · Confirm before production launch</small></header><nav>{links}</nav><main><p>{body}</p><p>Some operational details remain subject to legal review and configuration for Zimbabwe and other launch markets.</p></main></body></html>'''
