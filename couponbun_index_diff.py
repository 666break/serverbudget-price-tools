# -*- coding: utf-8 -*-
"""couponbun.com 收录差异诊断 2026-12-11（只读站点源文件，不改任何页）。

出处纪律（R8）：
- 索引状态：不在此脚本里判，直接读 gsc-couponbun-index-20261211.json（当天 GSC DOM 实读落盘）。
- 六项特征：全部从 step9-site 源 HTML 实测，口径写在下方函数注释，可复现。
- 正文字数：剥掉 script/style/nav/footer/head 后，body 可见文本按空白分词数。
- 商家名出现次数：正文里预设品牌词表各词出现次数合计（大小写不敏感）。
- 与其它页重复的段落占比：<p>/<li> 段落 normalize 后，在别的页也出现的段落数 / 本站参与段落数；段落长度>=25 字符才计入。
- 内链进站数：全站 44 页所有 <a href>，归一化到目标 slug，指向本页的条数（去掉自链）。
- title 长度：<title> 去首尾空白后的字符数。
- 是否含年份日期：正文出现 20\\d{2} 或 YYYY-MM-DD 记 1，否则 0。
"""
import io, os, re, json, csv, collections

ROOT = 'C:/Users/Administrator/serverbudget-site'
SITE = ROOT + '/step9-site'
CFG = ROOT + '/reads/couponbun_refresh_config.json'
GSC = ROOT + '/reads/gsc-couponbun-index-20261211.json'
OUT = ROOT + '/couponbun-index-diff-20261211.csv'
DATE = '2026-12-11'

BRANDS = ['Porkbun', 'Cloudways', 'GoDaddy', 'Hostinger', 'Namecheap', 'Squarespace', 'Wix']

def strip_blocks(html):
    x = re.sub(r'(?is)<(script|style|head|noscript)\b[^>]*>.*?</\1>', ' ', html)
    x = re.sub(r'(?is)<(nav|footer)\b[^>]*>.*?</\1>', ' ', x)
    return x

def visible_text(html):
    x = strip_blocks(html)
    x = re.sub(r'(?s)<[^>]+>', ' ', x)
    import html as H
    x = H.unescape(x)
    return re.sub(r'\s+', ' ', x).strip()

def body_words(html):
    return len(visible_text(html).split())

def brand_count(html):
    t = visible_text(html).lower()
    return sum(len(re.findall(r'(?<![a-z])' + b.lower() + r'(?![a-z])', t)) for b in BRANDS)

def norm_slug(href):
    h = href.split('#')[0].split('?')[0].strip()
    if re.match(r'(?i)^(https?:|//|javascript:|mailto:|tel:)', h):
        return None
    h = re.sub(r'(?i)\.html$', '', h)
    h = h.strip('/')
    return h if h else 'index'

def title_len(html):
    m = re.search(r'(?is)<title[^>]*>(.*?)</title>', html)
    return len(m.group(1).strip()) if m else 0

def has_date(text):
    return 1 if re.search(r'(20\d{2})|(\d{4}-\d{2}-\d{2})', text) else 0

def paragraphs(html):
    x = strip_blocks(html)
    out = []
    for m in re.finditer(r'(?is)<(p|li|h1|h2|h3|td)\b[^>]*>(.*?)</\1>', x):
        import html as H
        s = re.sub(r'(?s)<[^>]+>', ' ', m.group(2))
        s = re.sub(r'\s+', ' ', H.unescape(s)).strip().lower()
        if len(s) >= 25:
            out.append(s)
    return out

def main():
    cfg = json.load(io.open(CFG, encoding='utf-8'))
    gsc = json.load(io.open(GSC, encoding='utf-8'))
    pages = cfg['pages']
    slug_of = {p['slug'] for p in pages}

    # GSC status map — GSC 列表存的是 path（带前导斜杠），按 path 匹配
    def st(path):
        if path in gsc['indexed']: return '已编入索引'
        if path in gsc['crawled_not_indexed']: return '已抓取-尚未编入索引'
        if path in gsc['discovered_not_indexed']: return '已发现-尚未编入索引'
        return '读不到（GSC 未逐条列出）'
    def grp(path):
        return '已编入' if path in gsc['indexed'] else '未编入'

    htmls = {}
    texts = {}
    for p in pages:
        fp = os.path.join(SITE, p['file'])
        if not os.path.exists(fp):
            raise SystemExit('MISSING ' + fp)
        h = io.open(fp, encoding='utf-8').read()
        htmls[p['slug']] = h
        texts[p['slug']] = visible_text(h)

    # inbound link counts
    inbound = collections.Counter()
    for slug, h in htmls.items():
        for m in re.finditer(r'''(?is)<a\b[^>]*href\s*=\s*["']([^"']+)["']''', h):
            tgt = norm_slug(m.group(1))
            if tgt and tgt in slug_of and tgt != slug:
                inbound[tgt] += 1

    # paragraph duplication across pages
    para_owner = collections.defaultdict(set)
    para_of = {}
    for slug, h in htmls.items():
        ps = paragraphs(h)
        para_of[slug] = ps
        for s in set(ps):
            para_owner[s].add(slug)

    rows = []
    for p in pages:
        slug = p['slug']
        ps = para_of[slug]
        dup = sum(1 for s in ps if len(para_owner[s]) > 1) if ps else 0
        dup_ratio = round(dup / len(ps), 4) if ps else 0.0
        rows.append({
            'path': p['path'], 'slug': slug, 'brand': p['brand'],
            'status': st(p['path']), 'group': grp(p['path']),
            'words': body_words(htmls[slug]),
            'brand_n': brand_count(htmls[slug]),
            'dup_ratio': dup_ratio,
            'inbound': inbound[slug],
            'title_len': title_len(htmls[slug]),
            'has_date': has_date(texts[slug]),
        })

    # write CSV (R15: table to disk first)
    cols = ['path', 'status', '正文字数', '商家名出现次数', '与其它页重复段落占比', '内链进站数', 'title长度', '是否含年份日期']
    with io.open(OUT, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            w.writerow([r['path'], r['status'], r['words'], r['brand_n'],
                        '%.2f%%' % (r['dup_ratio'] * 100), r['inbound'], r['title_len'], r['has_date']])

    # group means
    def avg(key, rows_):
        return round(sum(float(r[key]) for r in rows_) / len(rows_), 3) if rows_ else 0
    gi = [r for r in rows if r['group'] == '已编入']
    gn = [r for r in rows if r['group'] == '未编入']
    means = {}
    for key in ['words', 'brand_n', 'dup_ratio', 'inbound', 'title_len', 'has_date']:
        means[key] = {'已编入': avg(key, gi), '未编入': avg(key, gn)}
    summary = {'date': DATE, 'total': len(rows), 'indexed': len(gi), 'not_indexed': len(gn),
               'means': means, 'rows': rows}
    sfp = ROOT + '/reads/couponbun-index-diff-20261211.json'
    json.dump(summary, io.open(sfp, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

    print('rows=%d indexed=%d not_indexed=%d' % (len(rows), len(gi), len(gn)))
    for key in ['words', 'brand_n', 'dup_ratio', 'inbound', 'title_len', 'has_date']:
        print('%-10s 已编入=%s 未编入=%s' % (key, means[key]['已编入'], means[key]['未编入']))
    print('CSV ->', OUT)

if __name__ == '__main__':
    main()
