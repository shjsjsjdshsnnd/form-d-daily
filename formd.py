"""SEC Form D feed core. Stdlib only so APEX can run it without the Apify SDK.

Source: SEC EDGAR daily form index + each filing's primary_doc.xml (public data).
SEC fair-access rules: declare a User-Agent with contact details, stay under 10 requests/s.
"""
import re, time, datetime, urllib.error, urllib.request, xml.etree.ElementTree as ET

ARCHIVES = "https://www.sec.gov/Archives/edgar"
FORMS = {"D", "D/A"}

class Client:
    def __init__(self, user_agent, min_interval=0.2, opener=None):
        if not user_agent or "@" not in user_agent:
            raise ValueError("SEC requires a User-Agent with a contact email (set SEC_USER_AGENT)")
        self.ua, self.min_interval, self._last = user_agent, min_interval, 0.0
        self.opener = opener  # tests inject a function url -> text

    def get(self, url):
        if self.opener:
            return self.opener(url)
        wait = self.min_interval - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        req = urllib.request.Request(url, headers={"User-Agent": self.ua, "Accept-Encoding": "identity"})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    self._last = time.time()
                    return r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None
                if e.code in (403, 429, 500, 502, 503, 504) and attempt < 3:
                    time.sleep(2 ** attempt * 2)
                    continue
                if e.code >= 500:
                    return None  # skip this file after retries rather than kill the run
                raise
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
                if attempt < 3:
                    time.sleep(2 ** attempt * 2)
                    continue
                return None
        return None

def index_url(day):
    q = (day.month - 1) // 3 + 1
    return f"{ARCHIVES}/daily-index/{day.year}/QTR{q}/form.{day:%Y%m%d}.idx"

def parse_index(text):
    """Yield (form, company, cik, date, path) for Form D rows of a daily form.idx."""
    for line in (text or "").splitlines():
        m = re.match(r"^(D/A|D)\s{2,}(.+?)\s{2,}(\d+)\s+(\d{8}|\d{4}-\d{2}-\d{2})\s+(edgar/\S+)\s*$", line)
        if m and m.group(1) in FORMS:
            yield m.groups()

def doc_url(cik, path):
    """Return (primary_doc.xml URL, accession) or (None, None) if the index path has no accession."""
    m = re.search(r"(\d{10}-\d{2}-\d{6})", path or "")
    if not m or not str(cik).isdigit():
        return None, None
    acc = m.group(1)
    return f"{ARCHIVES}/data/{int(cik)}/{acc.replace('-', '')}/primary_doc.xml", acc

def _strip_ns(root):
    for el in root.iter():
        if isinstance(el.tag, str) and "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    return root

def _t(node, path):
    el = node.find(path) if node is not None else None
    return el.text.strip() if el is not None and el.text and el.text.strip() else None

def _children(node, path):
    """Child elements of node/path; [] when node or the element is missing (never None)."""
    el = node.find(path) if node is not None else None
    return list(el) if el is not None else []

def _texts(root, path):
    return [e.text.strip() for e in root.findall(path) if e.text and e.text.strip()]

def _num(v):
    if v is None:
        return None
    try:
        return float(v)
    except ValueError:
        return None  # e.g. "Indefinite"

def parse_doc(xml_text):
    """Parse a Form D primary_doc.xml. Every element is optional: missing ones give None / [] / False."""
    root = _strip_ns(ET.fromstring(xml_text))
    iss, off = root.find(".//primaryIssuer"), root.find(".//offeringData")
    amounts = off.find("offeringSalesAmounts") if off is not None else None
    people = []
    for p in root.findall(".//relatedPersonsList/relatedPersonInfo"):
        name = " ".join(x for x in (_t(p, "relatedPersonName/firstName"), _t(p, "relatedPersonName/lastName")) if x)
        rels = _texts(p, ".//relatedPersonRelationshipList/relationship")
        people.append({"name": name, "relationships": rels})
    exemptions = _texts(root, ".//federalExemptionsExclusions/item")
    # SEC's Form D XML names this element typesOfSecuritiesOffered; accept the singular spelling too.
    sec_el = "typesOfSecuritiesOffered" if off is not None and off.find("typesOfSecuritiesOffered") is not None else "typeOfSecuritiesOffered"
    sec_types = [el.tag for el in _children(off, sec_el) if isinstance(el.tag, str) and (el.text or "").strip().lower() == "true"]
    total = _t(amounts, "totalOfferingAmount")
    return {
        "issuerName": _t(iss, "entityName"),
        "cik": _t(iss, "cik"),
        "entityType": _t(iss, "entityType"),
        "jurisdictionOfInc": _t(iss, "jurisdictionOfInc"),
        "yearOfInc": _t(iss, "yearOfInc/value"),
        "city": _t(iss, "issuerAddress/city"),
        "state": _t(iss, "issuerAddress/stateOrCountry"),
        "phone": _t(iss, "issuerPhoneNumber"),
        "industryGroup": _t(off, "industryGroup/industryGroupType"),
        "revenueRange": _t(off, "issuerSize/revenueRange"),
        "isAmendment": (_t(off, "typeOfFiling/newOrAmendment/isAmendment") or "").lower() == "true",
        "dateOfFirstSale": _t(off, "typeOfFiling/dateOfFirstSale/value"),
        "federalExemptions": exemptions,
        "securitiesOffered": sec_types,
        "minimumInvestment": _num(_t(off, "minimumInvestmentAccepted")),
        "totalOfferingAmount": _num(total),
        "offeringIndefinite": total is not None and _num(total) is None,
        "totalAmountSold": _num(_t(amounts, "totalAmountSold")),
        "totalRemaining": _num(_t(amounts, "totalRemaining")),
        "investorCount": _num(_t(off, "investors/totalNumberAlreadyInvested")),
        "hasNonAccreditedInvestors": (_t(off, "investors/hasNonAccreditedInvestors") or "").lower() == "true",
        "relatedPersons": people,
    }

def keep(rec, f):
    if f.get("excludeAmendments") and rec.get("isAmendment"):
        return False
    if f.get("states") and (rec.get("state") or "").upper() not in {s.upper() for s in f["states"]}:
        return False
    if f.get("industries") and not any(i.lower() in (rec.get("industryGroup") or "").lower() for i in f["industries"]):
        return False
    lo = f.get("minOfferingAmount")
    if lo and not ((rec.get("totalOfferingAmount") or 0) >= lo or rec.get("offeringIndefinite")):
        return False
    if f.get("excludePooledFunds") and "pooled" in (rec.get("industryGroup") or "").lower():
        return False
    return True

LIMIT_KEYS = ("maxItems", "maxResults", "limit", "maxRecords")

def resolve_limit(inp, env=None, already_pushed=0, default=100):
    """Number of filings this run may still push.

    Takes the smallest of: the input limit (maxItems, or a common alias such as maxResults/limit),
    the platform's ACTOR_MAX_PAID_DATASET_ITEMS cap when set, minus items already in the dataset
    (a migrated or resurrected run must not exceed the limit on restart).
    """
    env = env if env is not None else {}
    caps = []
    for k in LIMIT_KEYS:
        v = (inp or {}).get(k)
        if v not in (None, ""):
            caps.append(int(v))
            break
    else:
        caps.append(default)
    plat = env.get("ACTOR_MAX_PAID_DATASET_ITEMS")
    if plat not in (None, ""):
        caps.append(int(plat))
    return max(0, min(caps) - int(already_pushed or 0))

FILTER_KEYS = ("states", "industries", "minOfferingAmount", "excludeAmendments", "excludePooledFunds")

def seen_key(filters, task_id=None, feed_id=None):
    """Key-value record name for 'onlyNew' tracking.

    Named storages live in the account of the user who runs the Actor, so customers never share
    state. Within one account, each saved task and each distinct filter set gets its own record,
    so one feed can't hide filings from another. feedId lets a user split identical feeds.
    """
    import hashlib, json
    norm = {}
    for k in FILTER_KEYS:
        v = (filters or {}).get(k)
        if isinstance(v, list):
            v = sorted(str(x).strip().lower() for x in v if str(x).strip()) or None
        if v not in (None, False, 0, ""):
            norm[k] = v
    h = hashlib.sha1(json.dumps(norm, sort_keys=True).encode()).hexdigest()[:16]
    scope = re.sub(r"[^A-Za-z0-9_-]", "", str(feed_id or task_id or "default"))[:60] or "default"
    return f"seen-{scope}-{h}"

def run(client, start, end, filters=None, max_items=100, seen=None, stats=None, log=None):
    """Yield enriched records for Form D filings filed between start and end (dates, inclusive).

    Accessions in `seen` are skipped. `seen` is NOT modified here: the caller marks a filing as
    seen only after it was actually delivered, so filtered-out or unpushed filings stay available.
    """
    filters, seen, n = filters or {}, seen if seen is not None else set(), 0
    emitted = set()
    skipped = stats if stats is not None else {}
    if max_items <= 0:
        return
    day = start
    while day <= end and n < max_items:
        if day.weekday() < 5:
            for form, company, cik, filed, path in parse_index(client.get(index_url(day))):
                url, acc = doc_url(cik, path)
                if not acc or acc in seen or acc in emitted:
                    continue
                xml = client.get(url)
                if not xml:
                    continue
                try:
                    rec = parse_doc(xml)
                except Exception as e:  # one malformed filing must never kill the run
                    skipped["parseErrors"] = skipped.get("parseErrors", 0) + 1
                    if log:
                        log(f"Skipping {acc}: {type(e).__name__}: {e}")
                    continue
                rec.update({"accessionNumber": acc, "formType": form, "filedDate": filed if "-" in filed else f"{filed[:4]}-{filed[4:6]}-{filed[6:]}",
                            "filingUrl": url.replace("primary_doc.xml", ""), "companyIndexName": company})
                if keep(rec, filters):
                    emitted.add(acc)
                    yield rec
                    n += 1
                    if n >= max_items:
                        return
        day += datetime.timedelta(days=1)
