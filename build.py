"""Build the Form D Daily static site (GitHub Pages, docs/ folder) from SEC EDGAR Form D filings.

Stdlib only. Data: SEC EDGAR daily form index + each filing's primary_doc.xml (US government public data).
Pages: docs/index.html, docs/days/<date>.html, docs/weekly/<year>-w<week>.html, docs/large-offerings.html, docs/states/<st>.html,
docs/industries/<slug>.html, docs/sample-data.html (with sample-filings.csv and .json), docs/summary.csv (totals per state and industry),
docs/feed.xml, docs/sitemap.xml, docs/robots.txt. Compact per-day data in data/<date>.json and per-week figures in data/weeks/ (no personal names).
Usage: SEC_USER_AGENT="Name contact@example.com" python build.py [--days 3] [--site-url URL]
"""
import argparse, collections, csv, datetime as dt, html, json, os, re, statistics, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import formd

HERE = os.path.dirname(os.path.abspath(__file__))
DATA, DOCS = os.path.join(HERE, 'data'), os.path.join(HERE, 'docs')
ACTOR = 'https://apify.com/predictable_foothold/sec-form-d-funding-feed?utm_source=form-d-daily&utm_medium=site'
COUNTER = 'https://hawxley.goatcounter.com/count'     # page views and clicks to the Actor: no cookies, no personal data
LARGE, LARGE_FUND = 50e6, 250e6                       # offering size from which an offering is on the large offerings page
SAMPLE = 100                                          # filings in the free sample files
PERSONAL = re.compile(r"\b(life estate|estate of|family trust|living trust|revocable trust|personal trust|(?:estate|trust) of [a-z]+ [a-z]+$)", re.I)
WINDOW = 30
MIN_ROWS = 5      # a state or industry page with fewer companies stays reachable but out of search engines and the sitemap
MIN_MEDIAN = 5    # no median is shown for fewer amounts than this
STATES = {'AL': 'Alabama', 'AK': 'Alaska', 'AZ': 'Arizona', 'AR': 'Arkansas', 'CA': 'California', 'CO': 'Colorado', 'CT': 'Connecticut',
          'DE': 'Delaware', 'DC': 'District of Columbia', 'FL': 'Florida', 'GA': 'Georgia', 'HI': 'Hawaii', 'ID': 'Idaho', 'IL': 'Illinois',
          'IN': 'Indiana', 'IA': 'Iowa', 'KS': 'Kansas', 'KY': 'Kentucky', 'LA': 'Louisiana', 'ME': 'Maine', 'MD': 'Maryland',
          'MA': 'Massachusetts', 'MI': 'Michigan', 'MN': 'Minnesota', 'MS': 'Mississippi', 'MO': 'Missouri', 'MT': 'Montana', 'NE': 'Nebraska',
          'NV': 'Nevada', 'NH': 'New Hampshire', 'NJ': 'New Jersey', 'NM': 'New Mexico', 'NY': 'New York', 'NC': 'North Carolina',
          'ND': 'North Dakota', 'OH': 'Ohio', 'OK': 'Oklahoma', 'OR': 'Oregon', 'PA': 'Pennsylvania', 'RI': 'Rhode Island',
          'SC': 'South Carolina', 'SD': 'South Dakota', 'TN': 'Tennessee', 'TX': 'Texas', 'UT': 'Utah', 'VT': 'Vermont', 'VA': 'Virginia',
          'WA': 'Washington', 'WV': 'West Virginia', 'WI': 'Wisconsin', 'WY': 'Wyoming', 'PR': 'Puerto Rico'}
KEEP = ('accessionNumber', 'issuerName', 'city', 'state', 'industryGroup', 'entityType', 'yearOfInc', 'isAmendment', 'dateOfFirstSale',
        'totalOfferingAmount', 'offeringIndefinite', 'totalAmountSold', 'investorCount', 'federalExemptions', 'filedDate', 'filingUrl')


def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', (s or 'other').lower()).strip('-') or 'other'


def money(v):
    if v is None: return '—'
    for d, u in ((1e9, 'B'), (1e6, 'M'), (1e3, 'K')):
        if v >= d: return f'${v / d:.1f}{u}'
    return f'${v:,.0f}'


def is_fund(r):
    return 'pooled' in (r.get('industryGroup') or '').lower()


def doubtful(r):
    """Filings left out of lists, totals and samples: money reported as sold but no investor, and trusts or estates of private persons."""
    return bool((r.get('totalAmountSold') or 0) > 0 and r.get('investorCount') == 0 or PERSONAL.search(r.get('issuerName') or ''))


def fetch(days):
    ua = os.environ.get('SEC_USER_AGENT')
    cl = formd.Client(ua)
    os.makedirs(DATA, exist_ok=True)
    today = dt.datetime.now(dt.timezone.utc).date()
    for i in range(1, days + 1):
        d = today - dt.timedelta(days=i)
        p = os.path.join(DATA, f'{d}.json')
        if d.weekday() >= 5 or os.path.exists(p): continue
        try:
            recs = [{k: r.get(k) for k in KEEP} for r in formd.run(cl, d, d, max_items=5000)]
        except Exception as e:
            print(f'{d}: {type(e).__name__}: {e}', file=sys.stderr); continue
        if recs:
            json.dump(recs, open(p, 'w'), separators=(',', ':'))
        print(f'{d}: {len(recs)} filings')


def load():
    out = {}
    for f in sorted(os.listdir(DATA)) if os.path.isdir(DATA) else []:
        if f.endswith('.json'): out[f[:-5]] = json.load(open(os.path.join(DATA, f)))
    return out


CSS = ('body{font:16px/1.5 system-ui,sans-serif;max-width:960px;margin:0 auto;padding:1rem;color:#1b1b1b}'
       'table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;padding:4px 6px;border-bottom:1px solid #ddd}'
       'td.n,th.n{text-align:right}a{color:#0b5cad}.cta{background:#f3f7fc;border:1px solid #cfe0f3;padding:.8rem 1rem;margin:1.2rem 0}'
       'nav a{margin-right:.8rem;white-space:nowrap;display:inline-block}.d{white-space:nowrap}.muted{color:#666;font-size:13px}.note{font-size:14px;background:#fff8e6;border:1px solid #f0dfae;padding:.6rem .9rem}.wide{overflow-x:auto}')

NOTE = ('<p class="note"><b>How to read the amounts.</b> The <b>offering size</b> is the most an issuer says it may raise. <b>Reported sold</b> is what the issuer says it has sold so far. '
        'Both are the issuer\'s own statements to the SEC. An offering size is not money raised, and we have not confirmed either figure. Totals of the amount sold can be higher than totals of the size, because some issuers name no size.</p>')



def structured(site, canon, title, desc, last, extra=None):
    """schema.org description of the page: what it is, where it sits in the site and how fresh its data is."""
    parts = [p for p in canon.split('/') if p]; crumbs = [('Recently funded companies', '')]
    if len(parts) > 1 and parts[0] in ('states', 'industries'): crumbs.append(('By state' if parts[0] == 'states' else 'By industry', parts[0] + '/'))
    if canon: crumbs.append((title, canon))
    out = [{'@type': 'WebPage', '@id': f'{site}/{canon}', 'url': f'{site}/{canon}', 'name': title, 'description': desc, 'inLanguage': 'en', 'dateModified': last}]
    if len(crumbs) > 1:
        out.append({'@type': 'BreadcrumbList', 'itemListElement': [{'@type': 'ListItem', 'position': i, 'name': n, 'item': f'{site}/{u}'} for i, (n, u) in enumerate(crumbs, 1)]})
    return {'@context': 'https://schema.org', '@graph': out + (extra or [])}


def place(canon): name = canon.removesuffix('.html').strip('/') or 'home'; return name if '/' not in name else name.split('/')[0] + '-page'


def cta(canon, what=None):
    """The way to the paid feed. The click is counted under the name of the page it came from."""
    name = place(canon)
    return (f'<div class="cta"><b>{html.escape(what or "Need every filing, not only the largest?")}</b> The <a href="{ACTOR}&amp;utm_content={name}" data-goatcounter-click="open-formd/{name}">SEC Form D Funding Feed</a> on Apify returns '
            'each new Form D filing as JSON, CSV or Excel, with offering size, amount reported sold, investors, exemptions, executives and directors. Filter by state, industry and size, and schedule it daily. '
            'It costs $2 per 1,000 filings, so a first test with 10 filings is about $0.02. There is no subscription.</div>')


def quick(canon):
    """The same way in one line above the tables; counted apart, so that the two can be compared."""
    name = place(canon) + '-top'
    return f'<p>Need every filing as CSV, Excel or JSON? <a href="{ACTOR}&amp;utm_content={name}" data-goatcounter-click="open-formd/{name}">Get the full data feed</a> for $2 per 1,000 filings' + ('.</p>' if name == 'sample-data-top' else ', or try the <a href="{pre}sample-data.html">free sample</a>.</p>')


def page(path, title, desc, body, site, canon, last=None, extra=None, index=True, what=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    depth = os.path.relpath(DOCS, os.path.dirname(path)).replace(os.sep, '/')
    pre = '' if depth == '.' else depth + '/'
    body = body.replace(NOTE, NOTE + quick(canon).replace('{pre}', pre), 1)
    nav = (f'<nav><a href="{pre or './'}">Latest</a><a href="{pre}weekly/">Weekly reports</a><a href="{pre}large-offerings.html">Large offerings</a><a href="{pre}states/">By state</a>'
           f'<a href="{pre}industries/">By industry</a><a href="{pre}sample-data.html">Sample data</a><a href="{pre}about.html">About the data</a></nav>')
    open(path, 'w').write(f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                          f'<title>{html.escape(title)}</title><meta name="description" content="{html.escape(desc)}">'
                          f'<link rel="canonical" href="{site}/{canon}">' + ('' if index else '<meta name="robots" content="noindex,follow">')
                          + '<script type="application/ld+json">' + json.dumps(structured(site, canon, title, desc, last, extra), ensure_ascii=False).replace('</', '<\\/') + '</script>'
                          f'<link rel="alternate" type="application/atom+xml" title="Weekly Form D reports" href="{site}/feed.xml">'
                          f'<style>{CSS}</style></head><body>{nav}<h1>{html.escape(title)}</h1>{body}{cta(canon, what)}'
                          '<p class="muted">Source: SEC EDGAR Form D filings (public data). Not investment advice. Amounts are as reported by issuers; '
                          'a Form D is a notice of an exempt offering, not a registration or endorsement. We count page views and clicks to the feed without cookies or personal data.</p>'
                          f'<script data-goatcounter="{COUNTER}" async src="https://gc.zgo.at/count.js"></script></body></html>')


def table(rows, show_date=False):
    h = '<div class="wide"><table><tr>' + ('<th>Filed</th>' if show_date else '') + '<th>Company</th><th>Location</th><th>Industry</th><th class="n">Reported sold</th><th class="n">Offering size</th><th class="n">Investors</th></tr>'
    for r in rows:
        off = 'Indefinite' if r.get('offeringIndefinite') else money(r.get('totalOfferingAmount'))
        st = (r.get('state') or '').upper(); loc = ', '.join(x for x in ((r.get('city') or '').title(), st if st in STATES or not st else 'outside the US') if x)
        h += ('<tr>' + (f'<td class="d">{r.get("filedDate")}</td>' if show_date else '') +
              f'<td><a href="{html.escape(r.get("filingUrl") or "")}">{html.escape(r.get("issuerName") or "")}</a>{" (amendment)" if r.get("isAmendment") else ""}</td>'
              f'<td>{html.escape(loc)}</td><td>{html.escape(r.get("industryGroup") or "")}</td>'
              f'<td class="n">{money(r.get("totalAmountSold"))}</td><td class="n">{off}</td><td class="n">{"" if r.get("investorCount") is None else int(r["investorCount"])}</td></tr>')
    return h + '</table></div>'


def grid(head, rows):
    """A plain table; the first column is text, the others are numbers."""
    c = lambda i: '' if i == 0 else ' class="n"'
    return '<div class="wide"><table><tr>' + ''.join(f'<th{c(i)}>{h}</th>' for i, h in enumerate(head)) + '</tr>' + ''.join('<tr>' + ''.join(f'<td{c(i)}>{x}</td>' for i, x in enumerate(r)) + '</tr>' for r in rows) + '</table></div>'


def top(rows, n=50):
    ops = [r for r in rows if not is_fund(r) and not r.get('isAmendment') and (r.get('investorCount') or 0) >= 1]
    return sorted(ops, key=lambda r: -(r.get('totalAmountSold') or 0))[:n]


def new_ops(rows):
    return [r for r in rows if not is_fund(r) and not r.get('isAmendment')]


def median_sold(rows):
    v = [r['totalAmountSold'] for r in rows if (r.get('totalAmountSold') or 0) > 0]
    return statistics.median(v) if len(v) >= MIN_MEDIAN else None


def facts(rows, every, by, label):
    """What this group's filings show, next to all filings in the same period. Computed from every filing, not from the table."""
    mine, base = new_ops(rows), new_ops(every); m, b = median_sold(mine), median_sold(base); L = []
    sold = [r for r in mine if (r.get('totalAmountSold') or 0) > 0]
    share = '' if rows is every else f', {len(mine) / max(1, len(base)):.1%} of all in the period'
    L.append(f'{len(mine)} new offerings by operating companies{share}; {len(sold)} report sales so far, {money(sum(r["totalAmountSold"] for r in sold))} in total.')
    if m is not None and b is not None: L.append(f'Median amount reported sold so far: {money(m)}' + ('.' if rows is every else f', against {money(b)} for all companies.'))
    first = [r for r in mine if r.get('dateOfFirstSale') and r.get('filedDate')]
    lag = [(dt.date.fromisoformat(r['filedDate'][:10]) - dt.date.fromisoformat(r['dateOfFirstSale'][:10])).days for r in first]
    lag = [x for x in lag if 0 <= x <= 3650]
    if len(lag) >= MIN_MEDIAN: L.append(f'Median time from first sale to filing: {statistics.median(lag):.0f} days.')
    n = collections.Counter(by(r) for r in mine if by(r)).most_common(5)
    if n: L.append(f'Most common {label}: ' + ', '.join(f'{html.escape(k)} ({v})' for k, v in n) + '.')
    return '<h2>In numbers</h2><ul>' + ''.join(f'<li>{x}</li>' for x in L) + '</ul>'


def total_sold(rows): return sum(r.get('totalAmountSold') or 0 for r in rows)
def total_size(rows): return sum(r.get('totalOfferingAmount') or 0 for r in rows)
def by_size(rows, n): return sorted([r for r in rows if r.get('totalOfferingAmount')], key=lambda r: -r['totalOfferingAmount'])[:n]
def span(a, b): a, b = dt.date.fromisoformat(a), dt.date.fromisoformat(b); return f"{a.day}{'' if a.month == b.month else f' {a:%B}'}{'' if a.year == b.year else f' {a.year}'} to {b.day} {b:%B} {b.year}"


# ------------------------------------------------------------------ weekly reports
def week_figures(rows, monday, dates, out):
    """Everything the report of one week shows. It is kept in data/weeks/, so the report survives when the daily data is dropped."""
    new = new_ops(rows); funds = [r for r in rows if is_fund(r) and not r.get('isAmendment')]
    def groups(by):
        g = collections.defaultdict(list)
        for r in new:
            if by(r): g[by(r)].append(r)
        return [[k, len(v), total_size(v), total_sold(v), median_sold(v)] for k, v in sorted(g.items(), key=lambda x: (-len(x[1]), x[0]))[:12]]
    return {'monday': monday.isoformat(), 'days': dates, 'filings': len(rows), 'amendments': sum(bool(r.get('isAmendment')) for r in rows), 'offerings': len(new), 'funds': len(funds),
            'no_sale_yet': sum(not r.get('totalAmountSold') for r in new), 'indefinite': sum(bool(r.get('offeringIndefinite')) for r in new), 'size': total_size(new), 'sold': total_sold(new), 'median_sold': median_sold(new),
            'fund_size': total_size(funds), 'fund_sold': total_sold(funds), 'general_solicitation': sum('06c' in (r.get('federalExemptions') or []) for r in new), 'set_aside': out,
            'industries': groups(lambda r: r.get('industryGroup') or 'Other'), 'states': groups(lambda r: STATES.get(r.get('state') or '')),
            'largest_sold': top(new, 15), 'largest_size': by_size([r for r in new if r.get('totalAmountSold')], 15), 'largest_funds': by_size(funds, 10)}


def weeks(days, aside, today):
    """Figures of every finished week, newest first. A week is only counted again while all its days are still in the daily data."""
    d = os.path.join(DATA, 'weeks'); os.makedirs(d, exist_ok=True); by = collections.defaultdict(list)
    for x in sorted(days): t = dt.date.fromisoformat(x); by[t - dt.timedelta(days=t.weekday())].append(x)
    for mon, dates in by.items():
        y, w, _ = mon.isocalendar(); p = os.path.join(d, f'{y}-w{w:02d}.json')
        if today <= mon + dt.timedelta(days=4) or os.path.exists(p) and dt.date.fromisoformat(min(days)) > mon: continue
        f = week_figures([r for x in dates for r in days[x]], mon, dates, sum(aside[x] for x in dates))
        if f['offerings'] >= 30: json.dump(f, open(p, 'w'), separators=(',', ':'))
    return [(f[:-5], json.load(open(os.path.join(d, f)))) for f in sorted(os.listdir(d), reverse=True) if f.endswith('.json')]


def change(new, old): return '' if not old else f' ({(new - old) / old:+.0%} on the week before)'


def week_page(site, name, f, before, days):
    end = (dt.date.fromisoformat(f['monday']) + dt.timedelta(days=4)).isoformat(); when = span(f['monday'], end); n = f['offerings']; full = len(f['days']) == 5
    prev = before if before and full and len(before['days']) == 5 else None      # a week with a holiday is not compared
    L = [f'{f["filings"]:,} Form D filings: {n} new offerings by operating companies{change(n, prev and prev["offerings"])}, {f["funds"]} new offerings by pooled investment funds and {f["amendments"]} amendments.',
         f'Operating companies say they may raise up to {money(f["size"])} in the offerings that name a size. {f["indefinite"]} name none.',
         f'They report {money(f["sold"])} as sold so far{change(f["sold"], prev and prev["sold"])}. {f["no_sale_yet"]} of the {n} offerings ({f["no_sale_yet"] / n:.0%}) report no sale yet.']
    if f['median_sold']: L.append(f'The median offering with sales reports {money(f["median_sold"])} sold. A few very large filings make up most of the total, so the median says more about a typical raise.')
    L.append(f'{f["general_solicitation"]} offerings ({f["general_solicitation"] / n:.0%}) use Rule 506(c), which allows public advertising to accredited investors.')
    L.append(f'New funds name {money(f["fund_size"])} as their target and report {money(f["fund_sold"])} sold.')
    note = '' if full else f'<p>{len(f["days"])} filing days this week: the SEC published no index on the others (a holiday or closure), so the week is not compared with others.</p>'
    if f['set_aside']: note += f'<p class="muted">{f["set_aside"]} filings are left out of all figures: they report money sold but no investor, or are trusts or estates of private persons.</p>'
    g = lambda rows: grid(['', 'New offerings', 'Offering size', 'Reported sold', 'Median sold'], [[html.escape(k), c, money(a), money(b), money(m)] for k, c, a, b, m in rows])
    body = (NOTE + '<h2>The week in numbers</h2><ul>' + ''.join(f'<li>{x}</li>' for x in L) + '</ul>' + note + f'<h2>By industry</h2>{g(f["industries"])}<h2>By state</h2>{g(f["states"])}'
            f'<h2>Most reported as sold</h2>{table(f["largest_sold"], True)}<h2>Largest offering sizes</h2><p>Only offerings with a reported sale. The size is a target, not money raised.</p>{table(f["largest_size"], True)}<h2>Largest new funds by target</h2>{table(f["largest_funds"], True)}'
            '<h2>Daily lists</h2><p>' + ', '.join(f'<a href="../days/{x}.html">{x}</a>' for x in f['days']) + '</p>')
    page(os.path.join(DOCS, 'weekly', f'{name}.html'), f'US private fundraising report, {when} (SEC Form D)', f'{n} new private offerings by US operating companies in one week: sizes, amounts reported sold, industries, states and the largest filings.',
         body, site, f'weekly/{name}.html', f['days'][-1], what='Want next week\'s filings as they come in?')
    return when, L


def weekly(site, days, aside, today):
    W = weeks(days, aside, today); keep = []
    for i, (name, f) in enumerate(W): keep.append((name, f, *week_page(site, name, f, W[i + 1][1] if i + 1 < len(W) else None, days)))
    if not keep: return []
    rows = [[f'<a href="{n}.html">{when}</a>', len(f['days']), f['offerings'], money(f['size']), money(f['sold']), money(f['median_sold'])] for n, f, when, _ in keep]
    page(os.path.join(DOCS, 'weekly', 'index.html'), 'Weekly reports on US private fundraising (SEC Form D)', 'One report a week on new US private offerings: how many, how large, how much is reported sold, and in which industries and states.',
         f'{NOTE}<p>New offerings by operating companies, without pooled investment funds. A new report appears after each week ends. <a href="../feed.xml">Feed for RSS readers</a>.</p>' + grid(['Week', 'Filing days', 'New offerings', 'Offering size', 'Reported sold', 'Median sold'], rows), site, 'weekly/', keep[0][1]['days'][-1])
    e = ''.join(f'<entry><title>US private fundraising report, {when}</title><link href="{site}/weekly/{n}.html"/><id>{site}/weekly/{n}.html</id><updated>{f["days"][-1]}T23:00:00Z</updated><summary>{html.escape(" ".join(L))}</summary></entry>' for n, f, when, L in keep[:20])
    open(os.path.join(DOCS, 'feed.xml'), 'w', encoding='utf-8').write(f'<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Weekly reports on US private fundraising</title><link href="{site}/weekly/"/><link rel="self" href="{site}/feed.xml"/><id>{site}/weekly/</id><updated>{keep[0][1]["days"][-1]}T23:00:00Z</updated><author><name>Form D Daily</name></author>{e}</feed>')
    return ['weekly/'] + [f'weekly/{n}.html' for n, *_ in keep]


# ------------------------------------------------------------------ large offerings, places, sample data
def large(site, rows, dates):
    new = [r for r in rows if not r.get('isAmendment')]; ops = [r for r in by_size(new, 9999) if not is_fund(r) and r['totalOfferingAmount'] >= LARGE]; funds = [r for r in by_size(new, 9999) if is_fund(r) and r['totalOfferingAmount'] >= LARGE_FUND]
    limit, fund_limit = (money(x).replace('.0', '') for x in (LARGE, LARGE_FUND)); none = [r for r in ops if not r.get('totalAmountSold')]; done = sum((r.get('totalAmountSold') or 0) >= .99 * r['totalOfferingAmount'] for r in ops)
    body = (f'{NOTE}<p>{len(ops)} operating companies filed a new offering of {limit} or more between {dates[0]} and {dates[-1]}, {money(total_size(ops))} in total. They report {money(total_sold(ops))} sold. '
            f'{done} report the whole offering as sold and {len(none)} report no sale yet. Another {len(funds)} pooled investment funds filed with a target of {fund_limit} or more.</p>'
            f'<h2>Operating companies with reported sales, {limit} and more</h2>{table([r for r in ops if r.get("totalAmountSold")], True)}<h2>No sale reported yet</h2><p>These filings only state a target. Anyone can file a Form D with a large number in it.</p>{table(none, True)}<h2>Investment funds, {fund_limit} and more</h2><p>A fund\'s offering size is its fundraising target. Funds with parallel vehicles often file the same target several times, so these rows must not be added up.</p>{table(funds[:50], True)}')
    page(os.path.join(DOCS, 'large-offerings.html'), f'Large private offerings of {limit} and more (SEC Form D)', f'New US private offerings of {limit} or more filed with the SEC in the last {len(dates)} filing days: offering size next to the amount reported sold.', body, site, 'large-offerings.html', dates[-1], what='Want only large offerings, every day?')


def places(by_st, allr, have):
    """Table of states and of cities, for the page By state."""
    rows = []; cities = collections.defaultdict(list); names = {}
    for st, rs in by_st.items():
        o = new_ops(rs)
        if not o: continue
        top_i = collections.Counter(r.get('industryGroup') or 'Other' for r in o).most_common(1)[0][0]; n = STATES[st]
        rows.append([f'<a href="{slug(n)}.html">{n}</a>' if st in have else n, len(o), money(total_size(o)), money(total_sold(o)), money(median_sold(o)), html.escape(top_i)])
        for r in o:
            if r.get('city'): cities[(r['city'].strip().title(), st)].append(r)
    rows.sort(key=lambda r: (-r[1], r[0])); big = sorted(((k, v) for k, v in cities.items() if len(v) >= 5), key=lambda x: (-len(x[1]), x[0]))[:25]
    abroad = sum((r.get('state') or '') not in STATES for r in new_ops(allr))
    return (f'<h2>States</h2>{grid(["State", "New offerings", "Offering size", "Reported sold", "Median sold", "Most common industry"], rows)}<p class="muted">The state is the issuer\'s own address, not where the money comes from or is spent. A dash means too few amounts for a median. {abroad} new offerings came from issuers outside the US.</p>'
            f'<h2>Cities with the most new offerings</h2>{grid(["City", "New offerings", "Offering size", "Reported sold"], [[html.escape(f"{c}, {st}"), len(v), money(total_size(v)), money(total_sold(v))] for (c, st), v in big])}')


FIELDS = {'accessionNumber': 'SEC number of the filing, unique', 'filedDate': 'Day of filing', 'issuerName': 'Company as named in the filing', 'city': 'City of the issuer', 'state': 'State of the issuer (two letters, or an SEC country code)',
          'industryGroup': 'Industry the issuer chose from the SEC\'s list', 'entityType': 'Legal form', 'yearOfInc': 'Year of incorporation, if given', 'dateOfFirstSale': 'First sale; empty if none yet', 'totalOfferingAmount': 'Offering size in US dollars: the most the issuer may raise. Empty if indefinite',
          'offeringIndefinite': 'True if the issuer names no size', 'totalAmountSold': 'Amount the issuer reports as sold so far, US dollars', 'investorCount': 'Investors so far', 'federalExemptions': 'Exemptions claimed, for example 06b for Rule 506(b)', 'filingUrl': 'The filing on sec.gov'}


def sample(site, days, dates):
    """The newest filings by operating companies, as free files with the feed's own field names."""
    rows = []
    for d in reversed(dates): rows += sorted(new_ops(days[d]), key=lambda r: r['issuerName'] or '')[:SAMPLE - len(rows)]
    rows = [{k: r.get(k) for k in FIELDS} for r in rows]; first, last = min(r['filedDate'] for r in rows), max(r['filedDate'] for r in rows)
    json.dump(rows, open(os.path.join(DOCS, 'sample-filings.json'), 'w'), indent=1)
    safe = lambda v: "'" + v if isinstance(v, str) and v[:1] in ('=', '+', '-', '@') else v     # a spreadsheet must not run a company name as a formula
    with open(os.path.join(DOCS, 'sample-filings.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f, lineterminator='\n'); w.writerow(FIELDS)
        for r in rows: w.writerow([' '.join(v) if isinstance(v, list) else '' if v is None else int(v) if isinstance(v, float) else safe(v) for v in r.values()])
    desc = f'{len(rows)} recent SEC Form D filings by US operating companies as CSV and JSON: issuer, place, industry, offering size, amount reported sold, investors and exemptions.'
    data = [{'@type': 'Dataset', 'name': 'Sample of SEC Form D filings', 'description': desc, 'url': f'{site}/sample-data.html', 'isAccessibleForFree': True, 'temporalCoverage': f'{first}/{last}', 'dateModified': last, 'creator': {'@type': 'Organization', 'name': 'Form D Daily', 'url': f'{site}/'}, 'isBasedOn': 'https://www.sec.gov/search-filings',
             'variableMeasured': list(FIELDS), 'distribution': [{'@type': 'DataDownload', 'encodingFormat': t, 'contentUrl': f'{site}/sample-filings.{e}'} for t, e in (('text/csv', 'csv'), ('application/json', 'json'))]}]
    page(os.path.join(DOCS, 'sample-data.html'), 'Free sample data: SEC Form D filings as CSV and JSON', desc,
         f'{NOTE}<p>Download <a href="sample-filings.csv">sample-filings.csv</a> or <a href="sample-filings.json">sample-filings.json</a>: the {len(rows)} newest offerings by operating companies, filed {first} to {last}. The files are replaced each business day. '
         'For totals per state and industry there is <a href="summary.csv">summary.csv</a>. The data comes from public SEC filings; use it freely, no sign-up needed.</p>'
         '<h2>Fields</h2><div class="wide"><table><tr><th>Field</th><th>Meaning</th></tr>' + ''.join(f'<tr><td>{k}</td><td>{html.escape(v)}</td></tr>' for k, v in FIELDS.items()) + '</table></div>'
         '<h2>What the sample leaves out</h2><p>Investment funds, amendments, older filings, minimum investment, revenue range, phone number and the executives and directors named in each filing.</p><h2>First rows</h2>' + table(rows[:10], True), site, 'sample-data.html', last, data, what='Need all filings, with every field?')


def write_summary(groups, first, last):
    """Totals per state and industry. Single filings are not in this file."""
    with open(os.path.join(DOCS, 'summary.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f, lineterminator='\n'); w.writerow(['group', 'name', 'period_start', 'period_end', 'new_offerings', 'reporting_amount_sold', 'total_sold_usd', 'median_sold_usd'])
        for g, name, rows in groups:
            ops = new_ops(rows); sold = [r['totalAmountSold'] for r in ops if (r.get('totalAmountSold') or 0) > 0]; m = median_sold(ops)
            w.writerow([g, name, first, last, len(ops), len(sold), round(sum(sold)), '' if m is None else round(m)])


def sitemap(site, urls, before):
    """A page's date only moves when its content does; the page's own 'dateModified' alone does not count."""
    p = os.path.join(DOCS, 'sitemap.xml'); old = dict(re.findall(r'<loc>([^<]+)</loc><lastmod>([^<]+)</lastmod>', open(p).read())) if os.path.exists(p) else {}
    today = dt.datetime.now(dt.timezone.utc).date().isoformat(); out = ''
    for u in urls:
        f = os.path.join(DOCS, u + ('index.html' if u == '' or u.endswith('/') else '')); loc = f'{site}/{u}'
        out += f'<url><loc>{loc}</loc><lastmod>{old[loc] if loc in old and before.get(f) == content(f) else today}</lastmod></url>'
    open(p, 'w').write('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + out + '</urlset>')


def content(f):
    return re.sub(r'"dateModified": "[^"]*"', '', open(f).read())


def render(site):
    raw = load()
    if not raw: sys.exit('no data')
    aside = {d: sum(map(doubtful, v)) for d, v in raw.items()}; days = {d: [r for r in v if not doubtful(r)] for d, v in raw.items()}
    dates = sorted(days)[-WINDOW:]
    before = {os.path.join(p, f): content(os.path.join(p, f)) for p, _, fs in os.walk(DOCS) for f in fs if f.endswith('.html')}
    urls = []; last = dates[-1]
    for d in dates:
        rows = days[d]; ops = [r for r in rows if not is_fund(r)]
        new = [r for r in rows if not r.get('isAmendment')]
        sold = sum(r.get('totalAmountSold') or 0 for r in ops if not r.get('isAmendment'))
        ind = collections.Counter(r.get('industryGroup') or 'Other' for r in new if not is_fund(r)).most_common(8)
        body = (f'<p>{len(rows)} Form D filings on {d}: {len(new)} new offerings and {len(rows) - len(new)} amendments. '
                f'{len(ops)} came from operating companies (not pooled investment funds), reporting {money(sold)} sold in new offerings.</p>{NOTE}'
                '<p>Top industries: ' + ', '.join(f'{html.escape(k)} ({v})' for k, v in ind) + '</p>'
                f'<h2>New offerings by operating companies, most reported sold first</h2>{table(top(rows))}')
        page(os.path.join(DOCS, 'days', f'{d}.html'), f'Companies reporting private raises on {d} (SEC Form D)',
             f'{len(new)} new private offerings filed with the SEC on {d}: who filed, how much is offered and reported sold, where and in which industry.', body, site, f'days/{d}.html', d)
        urls.append(f'days/{d}.html')
    allr = [r for d in dates for r in days[d]]
    lst = ''.join(f'<li><a href="days/{d}.html">{d}</a> ({len(days[d])} filings)</li>' for d in reversed(dates))
    summary = 'Totals per US state and per industry of new private offerings reported to the SEC on Form D: number of offerings, total and median amount sold. Rebuilt every business day.'
    data = [{'@type': 'Dataset', 'name': 'US private offerings by state and industry (SEC Form D)', 'description': summary, 'url': f'{site}/', 'isAccessibleForFree': True, 'temporalCoverage': f'{dates[0]}/{last}', 'dateModified': last,
             'creator': {'@type': 'Organization', 'name': 'Form D Daily', 'url': f'{site}/'}, 'isBasedOn': 'https://www.sec.gov/search-filings', 'spatialCoverage': 'United States', 'variableMeasured': ['new offerings', 'total amount sold (USD)', 'median amount sold (USD)'],
             'distribution': [{'@type': 'DataDownload', 'encodingFormat': 'text/csv', 'contentUrl': f'{site}/summary.csv'}]}]
    page(os.path.join(DOCS, 'index.html'), 'Recently funded companies: daily SEC Form D filings',
         'Daily list of US companies that report raising private capital, from SEC Form D filings: amount reported sold, offering size, industry and location.',
         f'<p>Updated every business day from SEC EDGAR. Latest: <a href="days/{last}.html">{last}</a>. See also the <a href="weekly/">weekly report</a>, <a href="large-offerings.html">large offerings</a>, <a href="states/">states and cities</a> and <a href="sample-data.html">free sample data</a>.</p>{NOTE}'
         + facts(allr, allr, lambda r: r.get('industryGroup'), 'industries') + '<p>Totals per state and industry: <a href="summary.csv">summary.csv</a>.</p>'
         f'<h2>Most reported sold in the last {len(dates)} filing days</h2>{table(top(allr, 25), True)}<h2>Daily lists</h2><ul>{lst}</ul>', site, '', last, data)
    urls.append('')
    large(site, allr, dates); sample(site, days, dates); urls += ['large-offerings.html', 'sample-data.html'] + weekly(site, days, aside, dt.datetime.now(dt.timezone.utc).date())
    by_st = collections.defaultdict(list)
    for r in allr:
        if (r.get('state') or '') in STATES: by_st[r['state']].append(r)
    have = set()
    for st, rows in sorted(by_st.items()):
        name = STATES[st]; t = top(rows)
        if not t: continue
        page(os.path.join(DOCS, 'states', f'{slug(name)}.html'), f'Recently funded companies in {name} (SEC Form D)',
             f'Companies in {name} that filed a Form D in the last {len(dates)} filing days, by amount reported sold.',
             f'{NOTE}<p>{len(rows)} Form D filings from issuers in {name} between {dates[0]} and {last}. Operating companies only, newest offerings, largest first.</p>{facts(rows, allr, lambda r: r.get("industryGroup"), "industries")}<h2>Companies</h2>{table(t, True)}',
             site, f'states/{slug(name)}.html', last, index=len(t) >= MIN_ROWS)
        if len(t) >= MIN_ROWS: urls.append(f'states/{slug(name)}.html')
        have.add(st)
    page(os.path.join(DOCS, 'states', 'index.html'), 'Private fundraising by US state and city (SEC Form D)', 'New private offerings in each US state and in the busiest cities: number, offering size, amount reported sold and median, from SEC Form D filings.',
         f'{NOTE}<p>New offerings by operating companies filed between {dates[0]} and {last}. Open a state for its companies.</p>{places(by_st, allr, have)}', site, 'states/', last)
    by_in = collections.defaultdict(list)
    for r in allr:
        if not is_fund(r): by_in[r.get('industryGroup') or 'Other'].append(r)
    in_links = ''
    for ind, rows in sorted(by_in.items()):
        t = top(rows)
        if len(t) < 3: continue
        page(os.path.join(DOCS, 'industries', f'{slug(ind)}.html'), f'Recently funded {ind} companies (SEC Form D)',
             f'{ind} companies that filed a Form D in the last {len(dates)} filing days, by amount reported sold.',
             f'{NOTE}<p>{len(rows)} Form D filings in {html.escape(ind)} between {dates[0]} and {last}. Largest first.</p>{facts(rows, allr, lambda r: STATES.get(r.get("state") or ""), "states")}<h2>Companies</h2>{table(t, True)}', site, f'industries/{slug(ind)}.html', last, index=len(t) >= MIN_ROWS)
        if len(t) >= MIN_ROWS: urls.append(f'industries/{slug(ind)}.html')
        in_links += f'<li><a href="{slug(ind)}.html">{html.escape(ind)}</a> ({len(rows)})</li>'
    page(os.path.join(DOCS, 'industries', 'index.html'), 'Recently funded companies by industry', 'Companies in each industry that report raising private money, from SEC Form D filings, with totals and medians.', f'<ul>{in_links}</ul>', site, 'industries/', last)
    page(os.path.join(DOCS, 'about.html'), 'About this data: SEC Form D', 'What a Form D filing is and how to read these lists.',
         '<p>Companies and funds that sell securities under Regulation D exemptions must file a Form D with the SEC, generally within 15 days of the first sale. '
         'The filing reports the issuer, its industry and location, the offering size, the amount sold so far, the number of investors and the exemptions claimed.</p>'
         '<p>These pages are generated automatically each business day from the SEC EDGAR daily index. The lists of companies exclude pooled investment funds and amendments. '
         'Each company links to its original SEC filing.</p>'
         f'{NOTE}<h2>What is left out</h2><p>Filings that report money sold but no investor are left out of lists and totals, because the two figures do not fit together. So are trusts and estates of private persons. We publish no names of executives, directors or investors.</p>'
         '<p><p>Code and examples: see the repository README.</p>', site, 'about.html', last)
    urls += ['states/', 'industries/', 'about.html']
    write_summary([('all', 'United States', allr)] + [('state', STATES[k], v) for k, v in sorted(by_st.items())] + [('industry', k, v) for k, v in sorted(by_in.items())], dates[0], last)
    sitemap(site, urls, before)
    open(os.path.join(DOCS, 'robots.txt'), 'w').write(f'User-agent: *\nAllow: /\nSitemap: {site}/sitemap.xml\n')
    open(os.path.join(DOCS, '.nojekyll'), 'w').write('')
    for f in os.listdir(DATA):  # keep the repo small: drop data older than the window
        if f.endswith('.json') and f[:-5] < dates[0]: os.remove(os.path.join(DATA, f))
    print(f'{len(urls)} pages')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--days', type=int, default=4)
    ap.add_argument('--site-url', default=os.environ.get('SITE_URL', 'https://shjsjsjdshsnnd.github.io/form-d-daily'))
    ap.add_argument('--no-fetch', action='store_true')
    x = ap.parse_args()
    if not x.no_fetch: fetch(x.days)
    render(x.site_url.rstrip('/'))
