# -*- coding: utf-8 -*-
"""couponbun.com daily price refresh - comparator (post-merge rebuild 2026-12-12).

Model:
- config pages = the 36 pages on the public sitemap (read-only context).
- config watch_sections = six compare targets, one per BRAND, each located at
  that brand's <h2> SECTION inside registrar-coupon-price-ledger.html. One brand
  = one row. Never "six brands collapsed into one page-level record".
- Official values come from the day's fetch.json (two independent passes).
- R13: geo-currency / security check / empty body / two-pass disagreement ->
  "取不到", never a number, and the page still lands a row.
- R19: the ledger body is a dated (2026-12-11) reading -> record only, never
  rewrite the source page from this comparator.
- GUARD-1: a single field that cannot be read writes "取不到" and continues;
  it never aborts the run and never borrows yesterday's value.
- GUARD-2: any uncaught exception is caught, a crash row is written to BOTH the
  report and the jsonl with the step and the verbatim error, and the process
  exits non-zero. Nothing exits silently.
"""
import argparse, io, json, os, re, sys, traceback

ROOT = 'C:/Users/Administrator/serverbudget-site'
SITE = ROOT + '/step9-site'
CFG = ROOT + '/reads/couponbun_refresh_config.json'
VB = ROOT + '/.verify/couponbun-daily-refresh'
LOG = ROOT + '/couponbun-daily-refresh-log.jsonl'
REPORT = ROOT + '/couponbun-daily-refresh-report.md'

HEADLINE_TLD = re.compile(r'\.(COM|NET|ORG)\s+from\s+\$(\d+\.\d+)', re.I)


def site_raw(fn):
    return io.open(os.path.join(SITE, fn), encoding='utf-8').read()


def blocked(txt, n):
    return (n < 200 or '₩' in txt or '원' in txt or '€' in txt or '£' in txt
            or '正在进行安全验证' in txt or '请稍候' in txt
            or 'hardcore hacker' in txt.lower())


def official_fields(url, rec):
    txt = rec.get('text', '') or ''
    f = {'no_code': None, 'plan': {}, 'host': {}, 'nc': {}, 'headline': {},
         'readable': True, 'why': None}
    if blocked(txt, rec.get('text_len', 0)):
        f['readable'] = False
        f['why'] = '地域货币/安全验证/正文过短（len=%d, final=%s）' % (
            rec.get('text_len', 0), rec.get('final_url', ''))
        return f
    prefilled = [x.get('value') for x in rec.get('codeInputs', []) if x.get('value')]
    mm = re.search(r'(?:coupon|promo)\s+code\s*[:#]\s*([A-Z0-9][A-Z0-9\-_]{3,})', txt, re.I)
    f['no_code'] = '官方页不公布码' if not prefilled and not mm else (prefilled[0] if prefilled else mm.group(1))
    if 'cloudways' in url:
        for c in rec.get('carousel', []):
            p = re.search(r'\b(Starter|Professional|Growth|Scale)\b', c)
            v = re.search(r'\$(\d+)\s*\$?\d*\s*/\s*Month', c)
            if p and v:
                f['plan'][p.group(1)] = '$' + v.group(1)
    if 'hostinger' in url:
        flat = re.sub(r'\s+', ' ', txt).replace('$ ', '$')
        cards = {'Premium': 'Premium Run websites smoothly',
                 'Unlimited': 'Unlimited Unlimited websites',
                 'Pro': 'Pro Dedicated power'}
        for p, anchor in cards.items():
            i = flat.find(anchor)
            if i < 0:
                continue
            seg = flat[i:i+500]
            m1 = re.search(r'\$([\d.]+)\s*/mo', seg)
            rr = re.search(r'Renews at \$([\d.]+)\s*/mo', seg)
            if m1:
                f['host'][p + ':first'] = '$' + m1.group(1)
            if rr:
                f['host'][p + ':renew'] = '$' + rr.group(1)
    if 'namecheap' in url:
        flat = re.sub(r'\s+', ' ', txt)
        for p in ('Stellar Business', 'Stellar Plus', 'Stellar'):
            m = re.search(r'\b' + re.escape(p) + r'\b Free trial \$0\.00 for 30 days Then \$([\d.]+)/mo', flat)
            if m:
                f['nc'][p] = '$' + m.group(1)
    head = txt[:900]
    for g in HEADLINE_TLD.finditer(head):
        f['headline']['.' + g.group(1).lower()] = '$' + g.group(2)
    return f


def off_value(f, key):
    if key is None:
        return None
    if key == 'no_code':
        return f['no_code']
    if key.startswith('plan:'):
        return f['plan'].get(key.split(':', 1)[1])
    if key.startswith('host:'):
        return f['host'].get(key.split(':', 1)[1])
    if key.startswith('nc:'):
        return f['nc'].get(key.split(':', 1)[1])
    return None


def split_sections(html):
    return [(m.start(), m.group(1)) for m in re.finditer(r'<h2>(.*?)</h2>', html, re.S)]


def section_html(html, heads, anchor):
    i = next((i for i, (p, t) in enumerate(heads) if t.startswith(anchor)), None)
    if i is None:
        return None
    s = heads[i][0]
    e = heads[i+1][0] if i+1 < len(heads) else len(html)
    return html[s:e]


def field_site_value(field, html, heads):
    """GUARD-1: never raises. Returns (value_or_None, reason_or_None)."""
    sec = section_html(html, heads, field.get('_anchor', '')) if field.get('site_scope') == 'section' else html
    if sec is None:
        return None, '小节未取到（anchor 不在页内）'
    try:
        m = re.search(field['site_regex'], sec, re.S)
    except Exception as e:
        return None, 'site 正则失败：%s' % e
    if not m or not m.lastindex:
        return None, '站上该字段未取到'
    v = m.group(1)
    return (v if field.get('official_key') == 'no_code' else '$' + v), None


def append_log(obj):
    with io.open(LOG, 'a', encoding='utf-8') as f:
        f.write(json.dumps(obj, ensure_ascii=False) + '\n')


def write_crash_row(date, step, error, root_cause, fetched_at=None):
    """GUARD-2: crash must land in BOTH report and jsonl. Never silent."""
    note = ['', '## 崩溃行（RUN CRASHED）', '',
            '- 日期：%s' % date, '- 状态：**崩溃**', '- 崩在哪一步：%s' % step,
            '- 原话：%s' % error, '- 根因：%s' % root_cause, '']
    with io.open(REPORT, 'a', encoding='utf-8') as f:
        f.write('\n'.join(note))
    append_log({'date': date, 'status': '崩溃', 'step': step, 'error': error,
                'root_cause': root_cause, 'changed_count': None, 'deploy_id': None,
                'fetched_at': fetched_at})


def compare_brand(ws, fetch, html, heads):
    """One brand = one row. Every field lands, even when it is 取不到."""
    brand = ws['brand']
    row = {'brand': brand, 'path': '/registrar-coupon-price-ledger',
           'section_anchor': ws['section_anchor'], 'official_url': ws['official_url'],
           'state': '没变', 'detail': '', 'fields': []}
    recs = [r for r in fetch['pages'].get(ws['official_url'], []) if r.get('ok')]
    fs = [official_fields(ws['official_url'], r) for r in recs]
    rd = [x for x in fs if x['readable']]
    if not rd:
        why = fs[0]['why'] if fs else '两遍均未取到'
        row.update(state='取不到', detail=why)
        for fdef in ws['fields']:
            sv, sreason = field_site_value(fdef, html, heads)
            row['fields'].append({'field': fdef['label'], 'site': sv, 'official': None,
                                  'verdict': '取不到', 'reason': why})
        return row
    sig = lambda x: json.dumps([x['no_code'], x['plan'], x['host'], x['nc'], x['headline']],
                               sort_keys=True, ensure_ascii=False)
    # R13: "two reads agree before it is a number". If only ONE of the two
    # passes was readable (the other hit geo/security/empty), that is not a
    # reproducible reading -> 取不到, never use the single pass as a number.
    if len(rd) < 2:
        bad = [x['why'] for x in fs if not x['readable']]
        why = ('两遍抓取中仅 %d/%d 遍可读，另一遍：%s（R13，不当数字写入）'
               % (len(rd), len(fs), '；'.join(bad) if bad else '未取到'))
        row.update(state='取不到', detail=why)
        for fdef in ws['fields']:
            sv, sreason = field_site_value(fdef, html, heads)
            row['fields'].append({'field': fdef['label'], 'site': sv, 'official': None,
                                  'verdict': '取不到', 'reason': why})
        return row
    if len(set(map(sig, rd))) > 1:
        why = '两遍抓取字段不一致（R13，不当数字写入）'
        row.update(state='取不到', detail=why)
        for fdef in ws['fields']:
            sv, sreason = field_site_value(fdef, html, heads)
            row['fields'].append({'field': fdef['label'], 'site': sv, 'official': None,
                                  'verdict': '取不到', 'reason': why})
        return row
    obs = rd[0]
    note = []
    for fdef in ws['fields']:
        f = dict(fdef)
        f['_anchor'] = ws['section_anchor']
        sv, sreason = field_site_value(f, html, heads)
        ov = off_value(obs, f.get('official_key'))
        if sv is None:
            verdict, reason = '取不到', sreason
        elif ov is None:
            if f.get('official_key') is None:
                reason = '官方页未提取该字段（WATCH official_key 为空，非数字，R13）'
            else:
                reason = '官方该字段未取到（两遍可读但字段为空）'
            verdict = '取不到'
        else:
            reason = ''
            key = f.get('official_key')
            if key == 'no_code':
                if ov == '官方页不公布码' and sv in ('No', 'No public code'):
                    verdict = '没变'
                elif str(sv) == str(ov):
                    verdict = '没变'
                else:
                    verdict = '有变'
            else:
                verdict = '没变' if str(sv).replace('$', '') == str(ov).replace('$', '') else '有变'
        row['fields'].append({'field': f['label'], 'site': sv, 'official': ov,
                              'verdict': verdict, 'reason': reason})
        if verdict == '有变':
            note.append('%s：站上=%s 官方=%s' % (f['label'], sv, ov))
        elif verdict == '取不到':
            note.append('%s：取不到（%s）' % (f['label'], reason))
    if any(x['verdict'] == '有变' for x in row['fields']):
        row['state'] = '有变（带日期历史读数，仅记录不改写，R19）'
    elif all(x['verdict'] == '取不到' for x in row['fields']):
        row['state'] = '取不到'
    elif any(x['verdict'] == '取不到' for x in row['fields']):
        row['state'] = '部分取不到'
    row['detail'] = '；'.join(note) if note else '两遍一致，与站上当前小节逐字段相同'
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--date', required=True)
    ap.add_argument('--dry-run', action='store_true', help='只跑比对不写正式日志行')
    a = ap.parse_args()
    date = a.date
    d = date.replace('-', '')
    fpath = os.path.join(VB, d, 'fetch.json')
    step = '初始化'
    fetched_at = None
    try:
        step = '读 config/fetch'
        if not os.path.exists(fpath):
            raise IOError('NO FETCH DATA ' + fpath)
        fetch = json.load(io.open(fpath, encoding='utf-8'))
        fetched_at = fetch.get('fetched_at')
        cfg = json.load(io.open(CFG, encoding='utf-8'))
        step = '读 ledger 源文件'
        html = site_raw('registrar-coupon-price-ledger.html')
        heads = split_sections(html)

        step = '逐品牌小节比对'
        brand_rows = [compare_brand(ws, fetch, html, heads) for ws in cfg['watch_sections']]

        step = '生成报告'
        changed = [r for r in brand_rows if r['state'].startswith('有变')]
        L = ['# couponbun 每日码价刷新报告 · %s%s' % (date, '（DRY RUN，只跑不部署）' if a.dry_run else ''), '',
             '有变页数：**%d**；sitemap 页数：%d；抓取官方地址数：%d；比对对象：%d 个品牌小节。'
             % (len(changed), cfg['sitemap_count'], len(fetch['pages']), len(brand_rows)), '',
             '判据：一品牌一条定位到 ledger 页内 <h2> 小节；官方页两遍一致才可比；'
             '地域货币/安全验证/两遍不一致/字段为空按 R13 写取不到仍落行；'
             '带日期历史读数按 R19 只记录不改写；崩了也落崩溃行（GUARD-2）。', '',
             '## 六品牌小节逐字段对照', '']
        for r in brand_rows:
            L.append('**%s** — 小节定位：`%s` — 状态：%s' % (r['brand'], r['section_anchor'], r['state']))
            L.append('- 官方页：%s' % r['official_url'])
            for f in r['fields']:
                extra = '（%s）' % f['reason'] if f['reason'] else ''
                L.append('- %s：站上=%s；官方=%s；%s%s' % (
                    f['field'], f['site'] if f['site'] is not None else '取不到',
                    f['official'] if f['official'] is not None else '取不到', f['verdict'], extra))
            L.append('')
        L += ['## 有变明细', '']
        if changed:
            for r in changed:
                L.append('- %s：%s' % (r['brand'], r['detail']))
        else:
            L.append('- 今天没有可复现的真变，未改任何页面，未部署。')
        L += ['', '## 读不到/不可复现', '']
        for r in brand_rows:
            if '取不到' in r['state']:
                L.append('- %s：%s' % (r['brand'], r['detail']))
        report_txt = '\n'.join(L) + '\n'

        step = '落报告与日志行'
        dry_report = os.path.join(VB, d, 'dryrun-report.md')
        io.open(dry_report, 'w', encoding='utf-8').write(report_txt)
        # Keep any backfilled crash section already in the report: a dry run
        # must never erase the crash row that GUARD-2 / BACKFILL wrote.
        crash_tail = ''
        if os.path.exists(REPORT):
            old = io.open(REPORT, encoding='utf-8').read()
            idx = old.find('## 崩溃行（RUN CRASHED）')
            if idx >= 0:
                crash_tail = '\n' + old[idx:].rstrip() + '\n'
        io.open(REPORT, 'w', encoding='utf-8').write(report_txt + crash_tail)
        logline = {'date': date, 'status': 'OK', 'mode': 'dryrun' if a.dry_run else 'live',
                   'changed_count': len(changed),
                   'changed_pages': [r['brand'] for r in changed],
                   'detail': [{'brand': r['brand'], 'state': r['state'], 'detail': r['detail']}
                              for r in brand_rows],
                   'deploy_id': None, 'fetched_at': fetched_at}
        if not a.dry_run:
            append_log(logline)

        print(report_txt)
        print('date=%s changed=%d sitemap=%d urls=%d brands=%d dryrun=%s'
              % (date, len(changed), cfg['sitemap_count'], len(fetch['pages']),
                 len(brand_rows), a.dry_run))
        return 0
    except SystemExit:
        raise
    except Exception as e:
        err = '%s: %s' % (type(e).__name__, e)
        tb = traceback.format_exc().strip().splitlines()
        where = tb[-3] if len(tb) >= 3 else err
        write_crash_row(date, step + ' / ' + where.strip(), err,
                        '比对链路异常，GUARD-2 捕获后落行；未改源页、未部署', fetched_at)
        sys.stderr.write('RUN_CRASHED step=%s error=%s\n' % (step, err))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
