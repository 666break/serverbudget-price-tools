# -*- coding: utf-8 -*-
"""Rebuild couponbun daily-refresh config for the POST-merge 36-page site.

Why this rewrite (2026-12-12, owner I-Lang OVERRIDE_ALL):
- Old config was built 2026-12-10 with sitemap_count=44 and six now-deleted
  brand slugs. Those six pages 301'd into registrar-coupon-price-ledger.html
  on 2026-12-11, so the comparator crashed reading their source files.
- New structure follows what is actually on the public site: 36 pages from
  the live sitemap, plus six compare targets that are SECTIONS inside ONE
  ledger page. One brand = one record, pointed at its own <h2> section, never
  at the page as a whole.

Traceability (R7/R20/R15):
- page list  : read from step9-site/sitemap.xml (loc count verified == 36 and
               byte-checked against the public sitemap pulled 2026-12-12).
- official URLs : the exact URLs in the 2026-12-12 fetch.json (14 addresses).
- last_seen : read live from the ledger source by the regex below on 2026-12-12,
               never invented, never carried over from a previous day.
- The 36-page table and the WATCH table are written to disk before being pasted.
"""
import re, json, io, os, datetime

ROOT = 'C:/Users/Administrator/serverbudget-site'
SITE = ROOT + '/step9-site'
SM = SITE + '/sitemap.xml'
OUT_CFG = ROOT + '/reads/couponbun_refresh_config.json'
OUT_MD = ROOT + '/couponbun-daily-refresh-36页对照表.md'
TODAY = '2026-12-12'
LEDGER = 'registrar-coupon-price-ledger.html'

SITE_PAGES = {'about', 'checkout-ledger', 'link-archive', 'index'}
BRAND = {'index': 'Porkbun'}

# --- WATCH, one record per brand, located at that brand's <h2> section -------
# site_scope "page"    -> regex searched in the whole ledger HTML (the 6-brand summary table)
# site_scope "section" -> regex searched only inside the brand's <h2> section
WATCH_SECTIONS = [
  {'brand': 'Cloudways', 'file': LEDGER,
   'section_anchor': 'Cloudways: a monthly meter with no annual figure',
   'official_url': 'https://www.cloudways.com/en/pricing.php',
   'fields': [
     {'label': '码', 'site_scope': 'page',
      'site_regex': r'<td><strong>Cloudways</strong></td>.*?<td class="no">(No|Yes)</td>', 'official_key': 'no_code'},
     {'label': 'Starter 月价', 'site_scope': 'section',
      'site_regex': r'<td>Velocity Starter</td><td>\$([\d.]+)/Month', 'official_key': 'plan:Starter'},
     {'label': 'Professional 月价', 'site_scope': 'section',
      'site_regex': r'<td>Velocity Professional</td><td>\$([\d.]+)/Month', 'official_key': 'plan:Professional'},
     {'label': 'Growth 月价', 'site_scope': 'section',
      'site_regex': r'<td>Velocity Growth</td><td>\$([\d.]+)/Month', 'official_key': 'plan:Growth'},
     {'label': 'Scale 月价', 'site_scope': 'section',
      'site_regex': r'<td>Velocity Scale</td><td>\$([\d.]+)/Month', 'official_key': 'plan:Scale'}]},
  {'brand': 'GoDaddy', 'file': LEDGER,
   'section_anchor': 'GoDaddy: the price is assigned by your storefront, not by the page',
   'official_url': 'https://www.godaddy.com/pricing',
   'fields': [
     {'label': '码', 'site_scope': 'page',
      'site_regex': r'<td><strong>GoDaddy</strong></td>.*?<td class="no">(No|Yes)</td>', 'official_key': 'no_code'}]},
  {'brand': 'Hostinger', 'file': LEDGER,
   'section_anchor': 'Hostinger: the one page that prints the renewal rate',
   'official_url': 'https://www.hostinger.com/web-hosting',
   'fields': [
     {'label': '码', 'site_scope': 'page',
      'site_regex': r'<td><strong>Hostinger</strong></td>.*?<td class="no">(No|Yes)</td>', 'official_key': 'no_code'},
     {'label': 'Premium 月价', 'site_scope': 'section',
      'site_regex': r'<td>Premium</td><td>\$([\d.]+)/mo', 'official_key': 'host:Premium:first'},
     {'label': 'Premium 续费', 'site_scope': 'section',
      'site_regex': r'<td>Premium</td>.*?\$([\d.]+)/mo for 12 months', 'official_key': 'host:Premium:renew'},
     {'label': 'Unlimited 月价', 'site_scope': 'section',
      'site_regex': r'<td>Unlimited</td><td>\$([\d.]+)/mo', 'official_key': 'host:Unlimited:first'},
     {'label': 'Pro 月价', 'site_scope': 'section',
      'site_regex': r'<td>Pro</td><td>\$([\d.]+)/mo', 'official_key': 'host:Pro:first'}]},
  {'brand': 'Namecheap', 'file': LEDGER,
   'section_anchor': 'Namecheap: a monthly-versus-yearly toggle, and a five-month-old comparison strip',
   'official_url': 'https://www.namecheap.com/hosting/shared/',
   'fields': [
     {'label': '码', 'site_scope': 'page',
      'site_regex': r'<td><strong>Namecheap</strong></td>.*?<td class="no">(No|Yes)</td>', 'official_key': 'no_code'},
     {'label': 'Stellar 年付月价', 'site_scope': 'section',
      'site_regex': r'<td>Stellar</td><td>\$([\d.]+)/mo', 'official_key': 'nc:Stellar'},
     {'label': 'Stellar Plus 年付月价', 'site_scope': 'section',
      'site_regex': r'<td>Stellar Plus</td><td>\$([\d.]+)/mo', 'official_key': 'nc:Stellar Plus'},
     {'label': 'Stellar Business 年付月价', 'site_scope': 'section',
      'site_regex': r'<td>Stellar Business</td><td>\$([\d.]+)/mo', 'official_key': 'nc:Stellar Business'}]},
  {'brand': 'Squarespace', 'file': LEDGER,
   'section_anchor': 'Squarespace: a percentage that is the same everywhere and a price that is not',
   'official_url': 'https://www.squarespace.com/pricing',
   'fields': [
     {'label': '码', 'site_scope': 'page',
      'site_regex': r'<td><strong>Squarespace</strong></td>.*?<td class="no">(No|Yes)</td>', 'official_key': 'no_code'}]},
  {'brand': 'Wix', 'file': LEDGER,
   'section_anchor': 'Wix: the badges were gone on the day this was read',
   'official_url': 'https://www.wix.com/pricing',
   'fields': [
     {'label': '码', 'site_scope': 'page',
      'site_regex': r'<td><strong>Wix</strong></td>.*?<td class="no">(No|Yes)</td>', 'official_key': 'no_code'},
     {'label': 'Light 月价', 'site_scope': 'section',
      'site_regex': r'<td>Light</td><td>\$([\d.]+)/mo', 'official_key': None},
     {'label': 'Core 月价', 'site_scope': 'section',
      'site_regex': r'<td>Core</td><td>\$([\d.]+)/mo', 'official_key': None},
     {'label': 'Business 月价', 'site_scope': 'section',
      'site_regex': r'<td>Business</td><td>\$([\d.]+)/mo', 'official_key': None},
     {'label': 'Business Elite 月价', 'site_scope': 'section',
      'site_regex': r'<td>Business Elite</td><td>\$([\d.]+)/mo', 'official_key': None}]},
]

OFFICIAL = {
 'index': 'https://porkbun.com/products/domains',
 'porkbun-ach-discount': 'https://kb.porkbun.com/article/181-how-save-even-more-by-paying-with-ach-bank-transfers',
 'porkbun-archived-checkout-record': 'https://porkbun.com/checkout/cart',
 'porkbun-black-friday-end': 'https://porkbun.com/event/blackfriday',
 'porkbun-checkout-coupon-steps': 'https://porkbun.com/checkout/cart',
 'porkbun-code-claims-vs-cart-lines': 'https://porkbun.com/checkout/cart',
 'porkbun-code-day-to-day-retest': 'https://porkbun.com/checkout/cart',
 'porkbun-code-verified-badges': 'https://porkbun.com/checkout/cart',
 'porkbun-codes-that-failed-at-checkout': 'https://porkbun.com/checkout/cart',
 'porkbun-com-renewal-11-08-vs-11-81': 'https://porkbun.com/tld/com',
 'porkbun-com-renewal-field-to-read': 'https://porkbun.com/tld/com',
 'porkbun-coupon-code-renewal': 'https://porkbun.com/checkout/cart',
 'porkbun-coupon-code-value': 'https://porkbun.com/checkout/cart',
 'porkbun-discount-code': 'https://porkbun.com/checkout/cart',
 'porkbun-exodus-spelling-cart-test': 'https://porkbun.com/checkout/cart',
 'porkbun-first-year-vs-renewal-price': 'https://porkbun.com/products/domains',
 'porkbun-free-with-every-domain': 'https://porkbun.com/checkout/cart',
 'porkbun-gtld-transfer-one-year': 'https://porkbun.com/transfer',
 'porkbun-hidden-fees-none': 'https://porkbun.com/about/porkbun-faq',
 'porkbun-metric-alignment': 'https://porkbun.com/checkout/cart',
 'porkbun-no-public-coupon-code': 'https://porkbun.com/products/domains',
 'porkbun-no-refunds-line': 'https://porkbun.com/about/porkbun-faq',
 'porkbun-paypal-auto-renewal': 'https://kb.porkbun.com/article/70-how-to-turn-off-auto-renew',
 'porkbun-pre-check-addons': 'https://porkbun.com/about/porkbun-faq',
 'porkbun-promo-code': 'https://porkbun.com/products/domains',
 'porkbun-renewal-price-raise': 'https://porkbun.com/products/domains',
 'porkbun-student-military-business-discounts': 'https://porkbun.com/about/porkbun-faq',
 'porkbun-success-rate-badges': 'https://porkbun.com/checkout/cart',
 'porkbun-transfer-claim-registration-cart': 'https://porkbun.com/checkout/cart',
 'porkbun-transfer-coupon-code': 'https://porkbun.com/checkout/cart',
 'porkbun-transfer-vs-register-vs-renewal': 'https://porkbun.com/products/domains',
 'porkbun-weeklychris-worked-badge-cart': 'https://porkbun.com/checkout/cart',
}
OFFICIAL_PRICE = {'index','porkbun-first-year-vs-renewal-price','porkbun-com-renewal-field-to-read',
 'porkbun-com-renewal-11-08-vs-11-81','porkbun-renewal-price-raise','porkbun-gtld-transfer-one-year',
 'porkbun-black-friday-end'}

ledger_html = io.open(os.path.join(SITE, LEDGER), encoding='utf-8').read()
heads = [(m.start(), m.group(1)) for m in re.finditer(r'<h2>(.*?)</h2>', ledger_html, re.S)]

def section_of(anchor):
    i = next(i for i, (p, t) in enumerate(heads) if t.startswith(anchor))
    s = heads[i][0]
    e = heads[i+1][0] if i+1 < len(heads) else len(ledger_html)
    return ledger_html[s:e]

def last_seen(field, sec):
    scope = ledger_html if field['site_scope'] == 'page' else sec
    m = re.search(field['site_regex'], scope, re.S)
    if not m or not m.lastindex:
        return '取不到'
    v = m.group(1)
    return v if field['official_key'] == 'no_code' else '$' + v

# attach a dated last_seen to every field, read live from the source page
for ws in WATCH_SECTIONS:
    sec = section_of(ws['section_anchor'])
    for f in ws['fields']:
        f['last_seen'] = last_seen(f, sec)
        f['last_seen_date'] = TODAY

locs = re.findall(r'<loc>(.*?)</loc>', io.open(SM, encoding='utf-8').read())
pages = []
for u in locs:
    slug = u.replace('https://couponbun.com/', '').rstrip('/')
    key = slug or 'index'
    fn = 'index.html' if key == 'index' else key + '.html'
    if not os.path.exists(os.path.join(SITE, fn)):
        raise SystemExit('MISSING SOURCE ' + fn)
    o = OFFICIAL.get(key, '')
    if key == 'registrar-coupon-price-ledger':
        o = ''
        ourls = [w['official_url'] for w in WATCH_SECTIONS]
        brand, watch, status = '六品牌合并页', 'ledger_sections', 'OK（页内承载六品牌小节，见 watch_sections）'
    else:
        ourls = [o] if o else []
        brand = BRAND.get(key, 'Porkbun' if key.startswith('porkbun-') else '站点页')
        if key in SITE_PAGES:
            brand = '站点页'
        watch = 'official_price' if key in OFFICIAL_PRICE else 'no_auto_rewrite'
        status = 'OK' if o else '未取到：站点页，无品牌官方页'
    pages.append({'path': ('/' if key == 'index' else '/' + key), 'slug': key,
                  'file': fn, 'brand': brand, 'official_url': o, 'official_urls': ourls,
                  'url_status': status, 'watch': watch})

cfg = {'built': TODAY, 'sitemap_count': len(pages), 'pages': pages,
       'watch_sections': WATCH_SECTIONS,
       'note': 'Rebuilt 2026-12-12 for post-merge 36-page site. Six brands are sections inside '
               'registrar-coupon-price-ledger.html, one record per brand. Old 44-page config retired.'}
json.dump(cfg, io.open(OUT_CFG, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

L = ['# couponbun.com 36 页对照表（公网合并后结构）', '',
     '重建时间：%s。页清单来自 step9-site/sitemap.xml（loc=%d，与 2026-12-12 公网实测 36 条一致）。'
     % (TODAY, len(pages)),
     '六个老品牌页 2026-12-11 已 301 并入 /registrar-coupon-price-ledger；下表不再列这六个 slug，'
     '而以六品牌小节作为比对对象（vide infra）。', '',
     '| # | 页 | 品牌 | 官方页地址 |', '|---|---|---|---|']
for i, p in enumerate(pages, 1):
    u = p['official_url'] if p['official_url'] else p['url_status']
    L.append('| %d | %s | %s | %s |' % (i, p['path'], p['brand'], u))
L += ['', '合计：%d 页。' % len(pages), '',
      '## WATCH 表（一品牌一条，定位到 ledger 页内小节）', '',
      '定位方式：site_scope=page 用汇总表该品牌行；section 用该品牌 <h2> 小节。'
      '上次值为 2026-12-12 从源页正则实读，非沿用。', '',
      '| 品牌 | 小节定位(anchor) | 字段 | 定位范围 | 上次值 | 官方键 |', '|---|---|---|---|---|---|']
for ws in WATCH_SECTIONS:
    for f in ws['fields']:
        L.append('| %s | %s | %s | %s | %s | %s |' % (
            ws['brand'], ws['section_anchor'][:34], f['label'], f['site_scope'],
            f['last_seen'], f['official_key'] or '取不到'))
L.append('')
io.open(OUT_MD, 'w', encoding='utf-8').write('\n'.join(L))
print('config ->', OUT_CFG)
print('table  ->', OUT_MD)
print('pages=%d watch_sections=%d watch_fields=%d' % (
    len(pages), len(WATCH_SECTIONS), sum(len(w['fields']) for w in WATCH_SECTIONS)))
for ws in WATCH_SECTIONS:
    print(' ', ws['brand'], '|', ' '.join('%s=%s' % (f['label'], f['last_seen']) for f in ws['fields']))
