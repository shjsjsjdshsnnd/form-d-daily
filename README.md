# Form D Daily: recently funded companies from SEC filings

Every business day this repository lists the US companies that just filed a **SEC Form D**, the notice issuers file after selling securities in a private offering under Regulation D. Each list shows the company, its location and industry, the amount reported sold, the offering size and the number of investors, and links to the original SEC filing.

**Site:** https://shjsjsjdshsnnd.github.io/form-d-daily/ (daily lists, [weekly reports](https://shjsjsjdshsnnd.github.io/form-d-daily/weekly/), [large offerings](https://shjsjsjdshsnnd.github.io/form-d-daily/large-offerings.html), pages by state, city and industry, and [free sample data](https://shjsjsjdshsnnd.github.io/form-d-daily/sample-data.html))

**Totals per state and industry:** [summary.csv](https://shjsjsjdshsnnd.github.io/form-d-daily/summary.csv), rebuilt each business day.

## Get the filings as data

The pages show the largest raises. To get every filing as JSON or CSV, use the [SEC Form D Funding Feed](https://apify.com/predictable_foothold/sec-form-d-funding-feed?utm_source=github&utm_medium=readme) on Apify. It adds executives and directors, exemptions, minimum investment and revenue range, and you can:

- filter by state, industry, minimum offering size, amendments and pooled funds
- return only filings you haven't received yet (`onlyNew`), so a daily schedule acts as a feed
- connect it to Zapier, Make, n8n, Google Sheets or webhooks through Apify integrations

It costs $2 per 1,000 filings, pay per filing, with no subscription.

```python
# examples/fetch_feed.py: stdlib only, needs your own APIFY_TOKEN
run_input = {"states": ["CA", "NY", "TX"], "minOfferingAmount": 1_000_000,
             "excludePooledFunds": True, "onlyNew": True, "maxItems": 200}
```

```bash
curl -X POST "https://api.apify.com/v2/acts/predictable_foothold~sec-form-d-funding-feed/run-sync-get-dataset-items?format=csv" \
  -H "Authorization: Bearer $APIFY_TOKEN" -H "Content-Type: application/json" \
  -d '{"lookbackDays": 1, "excludePooledFunds": true, "maxItems": 500}'
```

## Common uses

- **Sales prospecting:** companies that just raised often buy software and services next.
- **Investor and fund research:** new funds and SPVs, deal sizes and investor counts by sector.
- **Market maps:** private capital flowing into a state or an industry, week by week.
- **Compliance and KYB:** confirming that a counterparty filed a Regulation D notice.

## How it works

`build.py` reads the SEC EDGAR daily form index and each Form D's `primary_doc.xml`, following SEC fair-access rules (it declares a User-Agent and stays under 10 requests a second). It writes static pages to `docs/` for GitHub Pages and a compact daily file to `data/`. It runs each business day. Tests: `python -m unittest discover tests`.

**Reading the amounts.** The offering size is a target, not money raised. The amount sold is what the issuer reports. Neither is confirmed here. Filings that report money sold but no investor are left out.

Form D data is public information from the SEC. A Form D is a notice of an exempt offering. It is not a registration with the SEC or an endorsement by it, and none of this is investment advice.
