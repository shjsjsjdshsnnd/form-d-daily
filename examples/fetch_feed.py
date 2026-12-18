"""Pull new SEC Form D filings from the SEC Form D Funding Feed Actor on Apify (stdlib only).

Set APIFY_TOKEN (your own Apify API token). Costs $0.002 per filing returned, billed by Apify.
"""
import json, os, urllib.request

ACTOR = "predictable_foothold~sec-form-d-funding-feed"
run_input = {
    "states": ["CA", "NY", "TX"],          # issuer state, optional
    "industries": ["Technology"],          # substring of the SEC industry group, optional
    "minOfferingAmount": 1_000_000,
    "excludePooledFunds": True,
    "excludeAmendments": True,
    "onlyNew": True,                       # only filings you have not received before
    "maxItems": 200,
}
url = f"https://api.apify.com/v2/acts/{ACTOR}/run-sync-get-dataset-items?format=json"
req = urllib.request.Request(url, data=json.dumps(run_input).encode(), method="POST",
                             headers={"Content-Type": "application/json", "Authorization": "Bearer " + os.environ["APIFY_TOKEN"]})
with urllib.request.urlopen(req, timeout=300) as r:
    for f in json.load(r):
        print(f["filedDate"], f["issuerName"], f.get("state"), f.get("industryGroup"), f.get("totalAmountSold"))
