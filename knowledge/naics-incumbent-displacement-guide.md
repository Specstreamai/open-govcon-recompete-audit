# NAICS and incumbent displacement guide

Incumbents win most recompetes they bid. A challenger wins by finding the contracts where the incumbent is weakest and getting in early. This guide turns the audit's incumbent and NAICS tables into a short list of contracts you can take.

## Step 1: Pick the NAICS codes that pay

Run the audit on every NAICS code you are registered under in SAM.gov, then read the "By NAICS code" table:

* **Value with no options left** tells you where recompetes are certain. Rank your codes by it.
* **Contract count** tells you how many shots you get. A code with ten contracts worth $5B gives fewer chances than one with 200 contracts worth $2B.
* **Size standard.** Look up each code's size standard on SBA's table. If you are small under one code and not another, the code where you are small is the one where a set aside can work for you.

A code you are not registered under but that holds your work is worth adding to SAM.gov. Contracting officers search by NAICS.

## Step 2: Read the incumbent

For each incumbent in the "Incumbents with the most value at stake" table:

| Check | Where | What it tells you |
|---|---|---|
| Concentration | the audit CSV, filtered by `--incumbent` | Many awards ending in one quarter stretch the incumbent's proposal team |
| Size status | the row's business size, and the incumbent's SAM.gov entity record | A small incumbent that has grown, merged or been acquired may have to recertify as other than small, which can end its eligibility for a set aside follow on |
| Program status | SBA 8(a) certification dates | 8(a) participation lasts nine years; a graduated firm cannot win the 8(a) follow on |
| Ownership change | press releases, SEC filings | A novated or acquired contract often loses its key personnel in the first year |
| Performance signals | agency news, GAO protest decisions, contract modifications on USAspending | Many no cost modifications, repeated stop work orders or a sustained protest all mean friction |
| Workforce | job postings for the program | Hiring for the same roles over and over is a sign of turnover on the contract |

Score each incumbent from 0 to 3 on how many checks show weakness. Start with the 3s.

## Step 3: Choose how to compete

| Situation | Approach |
|---|---|
| Incumbent is small and has outgrown the size standard | Push for the same set aside in market research; bid as prime |
| Incumbent is large, the follow on may be set aside | Answer the sources sought with small business capability; show the rule of two is met |
| Incumbent is strong but stretched across many recompetes | Bid the one where its proposal team is thinnest, the quarter with most of its value ending |
| You lack the vehicle | Team with a holder of the vehicle as a sub; ask for a named workshare |
| Incumbent is a likely partner | Offer to team as a sub on its recompete, in exchange for a share of the work you can prove |

## Step 4: Build the case before the RFP

* **Map the people.** The contracting officer and the program office are on the award and on SAM.gov notices. The small business specialist is on the agency's OSDBU page.
* **Answer every RFI.** Market research is where a set aside is decided. A firm that never answers is not counted.
* **Prove the scope.** Past performance on contracts with the same NAICS code and similar scope text, at similar value, is what evaluators score.
* **Price from the burn rate.** Obligated amount divided by months performed is the budget reality. Bid against that, not the potential value.

## Step 5: Track it

Rerun the audit monthly with the same flags and compare `results.json`. A target whose end date moves out was extended; one that disappears was likely modified or closed. Keep the capture file in step with the data.

## Sources

* SBA table of size standards (13 CFR 121.201) and recertification rules (13 CFR 121.404).
* SBA 8(a) Business Development program, nine year term (13 CFR 124.2).
* FAR 19.502-2, set aside rule of two; FAR Part 10, market research.
* GAO bid protest decisions, published on gao.gov.
