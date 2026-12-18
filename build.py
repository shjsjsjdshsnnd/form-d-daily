"""Build the Form D Daily static site (GitHub Pages, docs/ folder) from SEC EDGAR Form D filings.

Stdlib only. Data: SEC EDGAR daily form index + each filing's primary_doc.xml (US government public data).
Pages: docs/index.html, docs/days/<date>.html, docs/states/<st>.html, docs/industries/<slug>.html,
docs/sitemap.xml, docs/robots.txt. Compact per-day data in data/<date>.json (no personal names).
Usage: SEC_USER_AGENT="Name contact@example.com" python build.py [--days 3] [--site-url URL]
"""
import argparse, collections, datetime as dt, html, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import formd

HERE = os.path.dirname(os.path.abspath(__file__))
DATA, DOCS = os.path.join(HERE, 'data'), os.path.join(HERE, 'docs')
ACTOR = 'https://apify.com/predictable_foothold/sec-form-d-funding-feed?utm_source=form-d-daily&utm_medium=site'
WINDOW = 30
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
       'nav a{margin-right:.8rem}.muted{color:#666;font-size:13px}')


def page(path, title, desc, body, site, canon):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    depth = os.path.relpath(DOCS, os.path.dirname(path)).replace(os.sep, '/')
    pre = '' if depth == '.' else depth + '/'
    nav = f'<nav><a href="{pre}index.html">Latest</a><a href="{pre}states/index.html">By state</a><a href="{pre}industries/index.html">By industry</a><a href="{pre}about.html">About the data</a></nav>'
    cta = (f'<div class="cta"><b>Want this as data?</b> The <a href="{ACTOR}">SEC Form D Funding Feed</a> returns every new Form D filing as JSON/CSV '
           'with offering size, amount sold, investors, exemptions, executives and directors, filtered by state, industry and size. '
           'Pay per filing ($2 per 1,000), schedule it daily, or connect it to Zapier, Make or n8n.</div>')
    open(path, 'w').write(f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                          f'<title>{html.escape(title)}</title><meta name="description" content="{html.escape(desc)}">'
                          f'<link rel="canonical" href="{site}/{canon}"><style>{CSS}</style></head><body>{nav}<h1>{html.escape(title)}</h1>{body}{cta}'
                          '<p class="muted">Source: SEC EDGAR Form D filings (public data). Not investment advice. Amounts are as reported by issuers; '
                          'a Form D is a notice of an exempt offering, not a registration or endorsement.</p></body></html>')


def table(rows, show_date=False):
    h = '<table><tr>' + ('<th>Filed</th>' if show_date else '') + '<th>Company</th><th>Location</th><th>Industry</th><th class="n">Sold</th><th class="n">Offering</th><th class="n">Investors</th></tr>'
    for r in rows:
        off = 'Indefinite' if r.get('offeringIndefinite') else money(r.get('totalOfferingAmount'))
        loc = ', '.join(x for x in ((r.get('city') or '').title(), (r.get('state') or '').upper()) if x)
        h += ('<tr>' + (f'<td>{r.get("filedDate")}</td>' if show_date else '') +
              f'<td><a href="{html.escape(r.get("filingUrl") or "")}">{html.escape(r.get("issuerName") or "")}</a>{" (amendment)" if r.get("isAmendment") else ""}</td>'
              f'<td>{html.escape(loc)}</td><td>{html.escape(r.get("industryGroup") or "")}</td>'
              f'<td class="n">{money(r.get("totalAmountSold"))}</td><td class="n">{off}</td><td class="n">{"" if r.get("investorCount") is None else int(r["investorCount"])}</td></tr>')
    return h + '</table>'


def top(rows, n=50):
    ops = [r for r in rows if not is_fund(r) and not r.get('isAmendment') and (r.get('investorCount') or 0) >= 1]
    return sorted(ops, key=lambda r: -(r.get('totalAmountSold') or 0))[:n]


def render(site):
    days = load()
    if not days: sys.exit('no data')
    dates = sorted(days)[-WINDOW:]
    urls = []
    for d in dates:
        rows = days[d]; ops = [r for r in rows if not is_fund(r)]
        new = [r for r in rows if not r.get('isAmendment')]
        sold = sum(r.get('totalAmountSold') or 0 for r in ops if not r.get('isAmendment'))
        ind = collections.Counter(r.get('industryGroup') or 'Other' for r in new if not is_fund(r)).most_common(8)
        body = (f'<p>{len(rows)} Form D filings on {d}: {len(new)} new offerings and {len(rows) - len(new)} amendments. '
                f'{len(ops)} came from operating companies (not pooled investment funds), reporting {money(sold)} sold in new offerings.</p>'
                '<p>Top industries: ' + ', '.join(f'{html.escape(k)} ({v})' for k, v in ind) + '</p>'
                f'<h2>Largest new raises by operating companies</h2>{table(top(rows))}')
        page(os.path.join(DOCS, 'days', f'{d}.html'), f'Companies that raised money on {d} (SEC Form D)',
             f'{len(new)} new private offerings filed with the SEC on {d}: who raised, how much, where and in which industry.', body, site, f'days/{d}.html')
        urls.append(f'days/{d}.html')
    last = dates[-1]; allr = [r for d in dates for r in days[d]]
    lst = ''.join(f'<li><a href="days/{d}.html">{d}</a> ({len(days[d])} filings)</li>' for d in reversed(dates))
    page(os.path.join(DOCS, 'index.html'), 'Recently funded companies: daily SEC Form D filings',
         'Daily list of US companies that just raised private capital, from SEC Form D filings: amount sold, offering size, industry and location.',
         f'<p>Updated every business day from SEC EDGAR. Latest: <a href="days/{last}.html">{last}</a>.</p>'
         f'<h2>Largest raises in the last {len(dates)} filing days</h2>{table(top(allr, 25), True)}<h2>Daily lists</h2><ul>{lst}</ul>', site, 'index.html')
    urls.append('index.html')
    by_st = collections.defaultdict(list)
    for r in allr:
        if (r.get('state') or '') in STATES: by_st[r['state']].append(r)
    st_links = ''
    for st, rows in sorted(by_st.items()):
        name = STATES[st]; t = top(rows)
        if not t: continue
        page(os.path.join(DOCS, 'states', f'{slug(name)}.html'), f'Recently funded companies in {name} (SEC Form D)',
             f'Companies in {name} that filed a Form D in the last {len(dates)} filing days, by amount raised.',
             f'<p>{len(rows)} Form D filings from issuers in {name} between {dates[0]} and {last}. Operating companies only, newest offerings, largest first.</p>{table(t, True)}',
             site, f'states/{slug(name)}.html')
        urls.append(f'states/{slug(name)}.html'); st_links += f'<li><a href="{slug(name)}.html">{name}</a> ({len(rows)})</li>'
    page(os.path.join(DOCS, 'states', 'index.html'), 'Recently funded companies by state', 'Form D filings by US state.', f'<ul>{st_links}</ul>', site, 'states/index.html')
    by_in = collections.defaultdict(list)
    for r in allr:
        if not is_fund(r): by_in[r.get('industryGroup') or 'Other'].append(r)
    in_links = ''
    for ind, rows in sorted(by_in.items()):
        t = top(rows)
        if len(t) < 3: continue
        page(os.path.join(DOCS, 'industries', f'{slug(ind)}.html'), f'Recently funded {ind} companies (SEC Form D)',
             f'{ind} companies that filed a Form D in the last {len(dates)} filing days, by amount raised.',
             f'<p>{len(rows)} Form D filings in {html.escape(ind)} between {dates[0]} and {last}. Largest first.</p>{table(t, True)}', site, f'industries/{slug(ind)}.html')
        urls.append(f'industries/{slug(ind)}.html'); in_links += f'<li><a href="{slug(ind)}.html">{html.escape(ind)}</a> ({len(rows)})</li>'
    page(os.path.join(DOCS, 'industries', 'index.html'), 'Recently funded companies by industry', 'Form D filings by industry.', f'<ul>{in_links}</ul>', site, 'industries/index.html')
    page(os.path.join(DOCS, 'about.html'), 'About this data: SEC Form D', 'What a Form D filing is and how to read these lists.',
         '<p>Companies and funds that sell securities under Regulation D exemptions must file a Form D with the SEC, generally within 15 days of the first sale. '
         'The filing reports the issuer, its industry and location, the offering size, the amount sold so far, the number of investors and the exemptions claimed.</p>'
         '<p>These pages are generated automatically each business day from the SEC EDGAR daily index. Lists of largest raises exclude pooled investment funds and amendments. '
         'Each company links to its original SEC filing.</p><p>Code and examples: see the repository README.</p>', site, 'about.html')
    urls += ['states/index.html', 'industries/index.html', 'about.html']
    open(os.path.join(DOCS, 'sitemap.xml'), 'w').write('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' +
        ''.join(f'<url><loc>{site}/{u}</loc></url>' for u in urls) + '</urlset>')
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
