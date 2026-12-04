# Open GovCon recompete audit

A free, open source federal capture tool for Claude Code. Name your NAICS codes, agencies or the incumbents you want to displace; it ranks the US federal prime contracts that end from December 2026 to December 2028, puts the ones with **no option years left** first, and writes a BD ready report and a ranked CSV with the USAspending award on every row.

No API key. No sign up. MIT licensed.

**305,035** prime contracts worth **$2.46T** end in that window. Among the 10,000 highest value ($2.16T), **5,788** have no option years left, worth **$1.49T**. Each of those will be recompeted, bridged or dropped. (USAspending.gov records, read December 2, 2026.)

## Install

In Claude Code:

```
/plugin marketplace add Specstreamai/open-govcon-recompete-audit
/plugin install open-govcon-recompete-audit@specstream
```

Then ask: *"Find the recompetes in NAICS 541512 and 541519 at Veterans Affairs with no option years left."*

Or run the script on its own (Python 3.9 or newer, standard library only):

```bash
python3 scripts/govcon_audit.py --naics 541512,541519 --agency "Veterans Affairs"
python3 scripts/govcon_audit.py --incumbent "booz allen" --zero-options-only
python3 scripts/govcon_audit.py --naics 5413 --min-value 10000000 --ends-within 540
python3 scripts/govcon_audit.py --offline-sample   # 40 real awards bundled, no network
```

## What you get

| File | Contents |
|---|---|
| `govcon-audit/report.md` | Headline, top recompete targets with a 0 to 100 score, views by agency, NAICS code, incumbent and quarter, next actions |
| `govcon-audit/recompetes.csv` | Every matching contract, ranked: incumbent, UEI, agency, NAICS, set aside, obligated and potential value, current and potential end, days left, options left, USAspending link |
| `govcon-audit/results.json` | Every number, for comparing the next run |

Sample report excerpt (the bundled sample):

```
| # | Score | Incumbent                          | Agency                      | NAICS  | Potential value | Ends       | Options left |
| 1 | 100.0 | CONSOLIDATED NUCLEAR SECURITY, LLC | Department of Energy        | 561210 | $54.06B         | 2027-09-30 | none         |
| 2 | 99.7  | LOCKHEED MARTIN CORPORATION        | Department of the Navy      | 336411 | $30.40B         | 2028-06-01 | none         |
| 3 | 99.1  | THE BOEING COMPANY                 | Department of the Air Force | 336411 | $8.52B          | 2028-02-07 | none         |
```

## Flags

| Flag | Does |
|---|---|
| `--naics 541512,5415` | NAICS codes or prefixes, comma separated or repeated |
| `--agency "Veterans Affairs"` | Agency or sub agency, by name or part of it |
| `--incumbent leidos` | Incumbent by name (part of it) or UEI |
| `--zero-options-only` | Only contracts with no option years left |
| `--min-value 10000000` | Lowest potential value in USD |
| `--ends-within 540` | Only contracts ending within this many days |
| `--csv export.csv` | Your own export (SAM.gov, GovWin, a CRM) instead of the open list |
| `--offline-sample` | The bundled sample, no network |
| `--no-live` | Skip the live list counts |
| `--top 50` | Rows in the report table (the CSV has all) |

## How it works

1. **Rows.** The open list of the 10,000 highest value contracts ([`SpecStreamAI/us-federal-expiring-contracts-2026-2028`](https://huggingface.co/datasets/SpecStreamAI/us-federal-expiring-contracts-2026-2028) on Hugging Face) is downloaded once and cached.
2. **Live lists.** For each NAICS code and agency, SpecStream's free list API gives the full count of contracts ending and the newest rows (`GET https://api.specstream.ai/v1/data/lists?page=/data/expiring-contracts/naics/541512`). No key; a refused call is listed in the report and the run goes on.
3. **No options left.** A contract whose potential end equals its current end has used every option. The agency recompetes it, bridges it, or lets it lapse.
4. **Score.** Value 50 points (log scale), timing 30 (full marks 6 to 18 months before the end, when capture still shapes the solicitation), no options left 20. Every part is in the CSV, so a reviewer can redo it.

## Knowledge base

| Playbook | Use it for |
|---|---|
| [`knowledge/zero-option-recompete-playbook.md`](knowledge/zero-option-recompete-playbook.md) | Reading end dates and options, the 24 month capture timeline, the steps for each target, bid or no bid gates, questions for the contracting officer |
| [`knowledge/naics-incumbent-displacement-guide.md`](knowledge/naics-incumbent-displacement-guide.md) | Picking the NAICS codes that pay, reading an incumbent's weak points, choosing how to compete, building the case before the RFP |

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## More free skills from SpecStream

The `specstream` marketplace above also installs:

| Plugin | What it does |
|---|---|
| [`open-dora-audit`](https://github.com/Specstreamai/open-dora-audit) | EU DORA fourth party subprocessor and GLEIF LEI audit, with ESA register CSVs |
| [`open-backlink-audit`](https://github.com/Specstreamai/open-backlink-audit) | Domain authority, referring domain gap and anchor text audit against your competitors |
| [`open-cse-migration`](https://github.com/Specstreamai/open-cse-migration-skill) | Finds and patches every Google Custom Search JSON API call before the January 1, 2027 shutdown |

## Every contract

This audit reads the top 10,000. [SpecStream](https://specstream.ai/tools/expiring-contract-lookup) holds all 305,035, with a list for every NAICS code and agency, by CSV, API or a recurring feed.

## Related data and plans

* Expiring contracts refreshed daily: [specstream.ai/data/expiring-contracts](https://specstream.ai/data/expiring-contracts)
* Open sample with a DOI: [US federal expiring contracts and EU UK public tenders 2026](https://zenodo.org/records/24808928)
* API reference, quickstarts and the MCP server: [specstream.ai/docs](https://specstream.ai/docs)
* Every request ready to run in Postman: [SpecStream API collection](https://www.postman.com/specstream-9463290/specstream/collection/b1o0cmn/specstream-api)
* Ready datasets searched in plain words: [dataset finder](https://specstream.ai/tools/dataset-finder)
* Current offers: [specstream.ai/deals](https://specstream.ai/deals)
* Monthly plans: Starter $49, Growth $199 and Scale $499, each fee paid back as API credit; Enterprise from $2,500 a month. Every new account starts with $2 of credit, no card: [specstream.ai/pricing](https://specstream.ai/pricing)

## License

MIT. See [LICENSE](LICENSE).
