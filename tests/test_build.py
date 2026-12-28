"""python -m unittest discover tests   (stdlib only, no network)"""
import csv, datetime as dt, json, os, re, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import build

SITE = 'https://example.test/site'


def filing(i, day, **k):
    return {'accessionNumber': f'{i:010d}-26-{int(day[-2:]):06d}', 'issuerName': f'Company {i} Inc.', 'city': 'AUSTIN', 'state': 'TX', 'industryGroup': 'Biotechnology', 'entityType': 'Corporation', 'yearOfInc': '2020', 'isAmendment': False,
            'dateOfFirstSale': day, 'totalOfferingAmount': 2e6, 'offeringIndefinite': False, 'totalAmountSold': 1e6, 'investorCount': 4.0, 'federalExemptions': ['06b'], 'filedDate': day, 'filingUrl': 'https://www.sec.gov/x/', **k}


class Site(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); build.DATA, build.DOCS = os.path.join(t.name, 'data'), os.path.join(t.name, 'docs'); os.makedirs(build.DATA); os.makedirs(build.DOCS)
        for d in ('2026-12-14', '2026-12-15', '2026-12-16', '2026-12-17', '2026-12-18'):
            rows = [filing(i, d) for i in range(8)]
            if d == '2026-12-15': rows += [filing(90, d, issuerName='john doe life estate & trust', totalAmountSold=4e8), filing(91, d, issuerName='Nobody LLC', totalAmountSold=9e8, investorCount=0.0), filing(92, d, issuerName='=HYPERLINK("x")'), filing(93, d, issuerName='Target Only Corp', totalOfferingAmount=9e7, totalAmountSold=0.0, investorCount=0.0),
                                           filing(94, d, issuerName='Big <b>Co', totalOfferingAmount=8e7, totalAmountSold=7e7)]
            json.dump(rows, open(os.path.join(build.DATA, d + '.json'), 'w'))
        build.render(SITE)

    def text(self, p): return open(os.path.join(build.DOCS, p), encoding='utf-8').read()

    def test_filings_that_contradict_themselves_or_name_a_private_trust_are_nowhere(self):
        for p, _, fs in os.walk(build.DOCS):
            for f in fs: t = open(os.path.join(p, f), encoding='utf-8').read(); self.assertNotIn('life estate', t, f); self.assertNotIn('Nobody LLC', t, f)
        self.assertIn('2 filings are left out', self.text('weekly/2026-w51.html'))

    def test_a_target_is_never_shown_as_a_raise(self):
        t = self.text('large-offerings.html'); a, b = t.split('No sale reported yet'); self.assertIn('Big &lt;b&gt;Co', a); self.assertNotIn('Target Only', a); self.assertIn('Target Only', b)
        self.assertNotIn('Target Only', self.text('weekly/2026-w51.html'))

    def test_every_page_with_amounts_says_how_to_read_them_and_counts_the_way_to_the_feed(self):
        for p, _, fs in os.walk(build.DOCS):
            for f in fs:
                if not f.endswith('.html'): continue
                t = open(os.path.join(p, f), encoding='utf-8').read(); names = re.findall('data-goatcounter-click="open-formd/([^"]+)"', t); self.assertTrue(names, f); self.assertEqual(len(set(names)), len(names), f)
                if 'Reported sold</th>' in t: self.assertIn('An offering size is not money raised', t, f)

    def test_all_inner_links_and_sitemap_entries_exist(self):
        for p, _, fs in os.walk(build.DOCS):
            for f in fs:
                if not f.endswith('.html'): continue
                for h in re.findall(r'href="([^"#]+)"', open(os.path.join(p, f), encoding='utf-8').read()):
                    if h.startswith('http'): continue
                    q = os.path.normpath(os.path.join(p, h)); self.assertTrue(os.path.exists(os.path.join(q, 'index.html') if h.endswith('/') else q), f'{f}: {h}')
        for u in re.findall(r'<loc>([^<]+)</loc>', self.text('sitemap.xml')): x = u[len(SITE) + 1:]; self.assertTrue(os.path.exists(os.path.join(build.DOCS, x, 'index.html') if x.endswith('/') or not x else os.path.join(build.DOCS, x)), u)
        self.assertIn('weekly/2026-w51.html', self.text('sitemap.xml'))

    def test_the_sample_is_safe_in_a_spreadsheet_and_names_no_person(self):
        rows = list(csv.DictReader(open(os.path.join(build.DOCS, 'sample-filings.csv'), encoding='utf-8'))); self.assertTrue(rows); self.assertFalse(any(r['issuerName'].startswith('=') for r in rows))
        self.assertFalse({'relatedPersons', 'phone'} & set(rows[0]))

    def test_an_unfinished_week_gets_no_report(self):
        days = build.load(); os.remove(os.path.join(build.DATA, 'weeks', '2026-w51.json')); self.assertEqual(build.weeks(days, {d: 0 for d in days}, dt.date(2026, 12, 18)), []); self.assertEqual(len(build.weeks(days, {d: 0 for d in days}, dt.date(2026, 12, 19))), 1)

    def test_a_report_outlives_its_daily_data(self):
        p = os.path.join(build.DATA, 'weeks', '2026-w51.json'); old = open(p).read(); os.remove(os.path.join(build.DATA, '2026-12-14.json')); build.render(SITE); self.assertEqual(open(p).read(), old)


if __name__ == '__main__': unittest.main()
