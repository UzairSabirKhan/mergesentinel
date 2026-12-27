# MergeSentinel dashboard test plan

## Application Overview

Covers the pull request list (filters and paging), the pull request report and the Policy Validator. Expected results were observed in Chromium against the seeded data, running the dashboard as a dev server.

**Seed file:** `tests/ai/seed.spec.js` (project `chromium`). Generated tests go in `tests/ai/generated/` and import `{ test, expect }` from `../../../fixtures`.

**Starting state for every scenario:** freshly seeded data, signed in, no `ms_repo` cookie. Scenarios are independent and can run in any order. None of them changes stored data (validation saves nothing).

**URLs** (base `http://localhost:3000`):
- LIST = `/pulls?repo=e2e0000000000000000000000000r001` (UzairSabirKhan/httpx)
- VALIDATOR = `/policy-validator?repo=e2e0000000000000000000000000r001`
- REPORT(x) = `/pulls/x`. httpx #1 to #7 are `e2e000000000000000000000000p0001` to `p0007`; #8 is `e2e0000000000000000000000000f008`.

**Seeded httpx data:** 27 pull requests (25 analyzed, #6 Pending, #7 Failed), average risk 0.44, model Baseline. #8 to #27 are "Maintenance change NN" (0.45 Medium, Medium quality). Even numbers among them are by UzairSabirKhan, odd numbers by momin-ahmad.

**Conventions**
- "Validate the draft" means: open VALIDATOR, wait for "File path" to have the value `policies/architecture.apl`, replace the path if the scenario gives another one, enter the listed lines into "Policy text" (one editor line per numbered item, without the backticks), and click "Validate".
- Summary line format: `Syntax errors: N · Semantic errors: N · Configuration errors: N · Warnings: N`.
- Issue row format: `CODE file:line message`.
- A flagged line is a line number highlighted in the editor gutter (`ol[aria-hidden] li.bg-red-100`).
- Do not assert the "analyzed" date and time on a report, which depends on locale and time zone.
- Do not assert the header "Repository" selector outside scenario 5.2, because of the defect described there.
- Server error detail text (error page and oversized draft) was seen on a dev server only. A production build (`E2E_PROD=1` or CI) normally replaces it, which was not checked here. Assert only the parts marked as stable.

**Suite 5 describes correct behaviour and fails today.** Current behaviour that is wrong is never an expected result in suites 1 to 4; it is covered only in suite 5. In each suite 5 test, call `test.fail(true, "<what is wrong today>")` immediately before the first assertion that fails because of the defect, not at the top of the test. A broken setup step then still fails the test instead of counting as the expected failure. Tag these tests `@defect`.

## Test Scenarios

### 1. Pull request filters

**Seed:** `tests/ai/seed.spec.js`

#### 1.1. Unfiltered list shows summary and newest first

**File:** `tests/ai/generated/filters-default.spec.js`

**Steps:**
  1. Open LIST.
    - expect: Heading is 'Pull Requests UzairSabirKhan/httpx'
    - expect: Model is 'Baseline', Analyzed pull requests is '25', Average risk is '0.44'
    - expect: 20 data rows, #27 first and #8 last
    - expect: Pager reads '27 pull requests · page 1 of 2' with a Next link and no Previous link
    - expect: Controls read: empty text box, 'Any risk band', 'Any status', 'Any quality', 'Newest first'
    - expect: No 'Clear filters' link

#### 1.2. Risk band filter, all four bands

**File:** `tests/ai/generated/filters-risk-band.spec.js`

**Steps:**
  1. On LIST select Risk band 'Low' and click Apply.
    - expect: Rows #5, #1 in that order
    - expect: Pager '2 pull requests · page 1 of 1'
    - expect: Link 'Clear filters (band: low)'
  2. Select 'Medium' and click Apply.
    - expect: Pager '21 pull requests · page 1 of 2', 20 rows from #27 to #8
    - expect: 'Clear filters (band: medium)'
  3. Select 'High' and click Apply.
    - expect: Only #3, risk '0.71 High'
    - expect: Pager shows a total of 1 and 'page 1 of 1'. Accept either 'pull request' or 'pull requests' here; the wrong plural is a defect, see scenario 5.5
  4. Select 'Critical' and click Apply.
    - expect: Only #4, risk '0.91 Critical', 2 new violations
    - expect: 'Clear filters (band: critical)'

#### 1.3. Analysis status filter

**File:** `tests/ai/generated/filters-status.spec.js`

**Steps:**
  1. On LIST select Analysis status 'Pending' and click Apply.
    - expect: Only #6 'Bump certifi', with a dash for Risk, New violations and Quality, and status 'Pending'
    - expect: 'Clear filters (status: pending)'
  2. Select 'Failed' and click Apply.
    - expect: Only #7 'Experimental HTTP/3 support', with dashes and status 'Failed'
    - expect: 'Clear filters (status: failed)'
  3. Select 'Analyzed' and click Apply.
    - expect: Pager '25 pull requests · page 1 of 2', 20 rows

#### 1.4. PR quality filter

**File:** `tests/ai/generated/filters-quality.spec.js`

**Steps:**
  1. On LIST select PR Quality Category 'Low' and click Apply.
    - expect: Rows #4, #3, #1
    - expect: Pager '3 pull requests · page 1 of 1'
    - expect: 'Clear filters (quality: low)'
  2. Select 'Medium' and click Apply.
    - expect: Pager '21 pull requests · page 1 of 2'
  3. Select 'High' and click Apply.
    - expect: Only #5 'Fix a typo in the README'

#### 1.5. Text filter matches title and author, ignoring case and outer spaces

**File:** `tests/ai/generated/filters-text.spec.js`

**Steps:**
  1. On LIST type `transport` in 'Title or author' and press Enter.
    - expect: Rows #4, #1
    - expect: 'Clear filters (q: transport)'
  2. Replace the text with `  TRANSPORT ` (two leading spaces, one trailing) and click Apply.
    - expect: Same rows #4, #1
  3. Replace with `momin-ahmad` and click Apply.
    - expect: Pager '14 pull requests · page 1 of 1'
    - expect: Rows #27, #25, #23, #21, #19, #17, #15, #13, #11, #9, #7, #5, #4, #2

#### 1.6. No matching results

**File:** `tests/ai/generated/filters-no-match.spec.js`

**Steps:**
  1. On LIST type `zzz-no-such-pr` and click Apply.
    - expect: The table shows 'No pull requests match.'
    - expect: Pager '0 pull requests · page 1 of 1' with no Next or Previous
    - expect: 'Clear filters (q: zzz-no-such-pr)'
    - expect: The summary still shows 25 analyzed and average 0.44
  2. Replace the text with `#27` and click Apply.
    - expect: 'No pull requests match.' (the list filter does not search by number)
  3. Replace the text with `demo/` and click Apply.
    - expect: 'No pull requests match.' (branch names are not searched)

#### 1.7. Combined filters narrow the result

**File:** `tests/ai/generated/filters-combined.spec.js`

**Steps:**
  1. On LIST select Risk band 'Low' and Quality 'High', then click Apply.
    - expect: Only #5
    - expect: 'Clear filters (band: low, quality: high)'
  2. Open LIST again. Type `momin`, select band 'Medium', status 'Analyzed', sort 'Highest risk first', then click Apply.
    - expect: Pager '11 pull requests · page 1 of 1'
    - expect: Rows #27, #25, #23, #21, #19, #17, #15, #13, #11, #9, #2
    - expect: 'Clear filters (q: momin, band: medium, status: analyzed)' (sort is not listed)
  3. Open LIST again. Select band 'Critical' and status 'Pending', then click Apply.
    - expect: 'No pull requests match.' and '0 pull requests · page 1 of 1'
    - expect: 'Clear filters (band: critical, status: pending)'

#### 1.8. Sort by highest risk and back to newest

**File:** `tests/ai/generated/filters-sort.spec.js`

**Steps:**
  1. On LIST select Sort 'Highest risk first' and click Apply.
    - expect: First rows #4, #3, #27, #26; the twentieth row is #10
    - expect: Pager '27 pull requests · page 1 of 2'
    - expect: No 'Clear filters' link, since sort alone is not a filter
  2. Click Next.
    - expect: Rows #9, #8, #2, #5, #1, #7, #6 (unscored pull requests last)
    - expect: The Sort control still reads 'Highest risk first'
  3. Select 'Newest first' and click Apply.
    - expect: Page 1 of 2, first row #27

#### 1.9. Clear filters restores the full list

**File:** `tests/ai/generated/filters-clear.spec.js`

**Steps:**
  1. On LIST type `typo`, select band 'Low' and sort 'Highest risk first', then click Apply.
    - expect: Only #5
    - expect: 'Clear filters (q: typo, band: low)'
  2. Click the 'Clear filters' link.
    - expect: URL is exactly LIST, with no other query parameters
    - expect: Pager '27 pull requests · page 1 of 2', first row #27 (sort is reset too)
    - expect: The 'Clear filters' link is gone
    - expect: Do not assert the dropdown values here; see scenario 5.1

#### 1.10. Filters are held in the URL

**File:** `tests/ai/generated/filters-url-persistence.spec.js`

**Steps:**
  1. On LIST select band 'Medium' and click Apply, then reload the page.
    - expect: URL contains `band=medium`
    - expect: The Risk band control reads 'Medium'
    - expect: Pager '21 pull requests · page 1 of 2'
  2. Click Next, then use browser Back.
    - expect: Page 1 of the Medium results, control still 'Medium'

#### 1.11. Invalid filter values in the URL show the error page

**File:** `tests/ai/generated/filters-invalid-url.spec.js`

**Steps:**
  1. Open LIST with `&band=bogus` appended.
    - expect: An alert reads 'This page could not be loaded.' with a 'Try again' button (stable)
    - expect: No table is shown
    - expect: On the dev server the detail reads 'Unprocessable Content Check that the API is running, then try again.'
  2. Repeat separately with `&sort=bogus`, `&page=0`, `&page=abc`, and `&q=` followed by 201 letters `a`.
    - expect: Each shows 'This page could not be loaded.' and 'Try again'
  3. Click 'Try again'.
    - expect: The same error page remains, because the URL is unchanged

#### 1.12. Unknown or other-tenant repository id falls back without leaking data

**File:** `tests/ai/generated/filters-repo-isolation.spec.js`

**Steps:**
  1. Open `/pulls?repo=e2e0000000000000000000000000r003` (belongs to another tenant).
    - expect: Heading 'Pull Requests UzairSabirKhan/express-lite', rows #2 and #1
    - expect: The texts 'other-org/secret-service' and 'Rotate the secret service keys' do not appear
  2. Open `/pulls?repo=nonexistent`.
    - expect: The same express-lite list: '2 pull requests · page 1 of 1'

### 2. Paging

**Seed:** `tests/ai/seed.spec.js`

#### 2.1. Next and Previous move between the two pages

**File:** `tests/ai/generated/paging-next-previous.spec.js`

**Steps:**
  1. On LIST click Next.
    - expect: URL has `page=2`
    - expect: Pager '27 pull requests · page 2 of 2'
    - expect: Rows #7, #6, #5, #4, #3, #2, #1
    - expect: Previous link present, no Next link
  2. Click Previous.
    - expect: URL has `page=1`, 20 rows from #27 to #8
    - expect: Next link present, no Previous link

#### 2.2. Paging keeps filters and applying a filter returns to page 1

**File:** `tests/ai/generated/paging-with-filters.spec.js`

**Steps:**
  1. On LIST click Next, then select band 'Medium' and click Apply.
    - expect: Page 1: '21 pull requests · page 1 of 2', 20 rows
  2. Click Next.
    - expect: URL has `band=medium` and `page=2`
    - expect: Only #2
    - expect: '21 pull requests · page 2 of 2', 'Clear filters (band: medium)' still shown

#### 2.3. Direct link to the last page

**File:** `tests/ai/generated/paging-direct-link.spec.js`

**Steps:**
  1. Open LIST with `&page=2`.
    - expect: 7 rows, '27 pull requests · page 2 of 2'
    - expect: Previous link present, no Next link
    - expect: Pages past the end are a defect, see scenario 5.6

### 3. Pull request report

**Seed:** `tests/ai/seed.spec.js`

#### 3.1. Open a report from the filtered list and return

**File:** `tests/ai/generated/report-open-and-back.spec.js`

**Steps:**
  1. On LIST select band 'Critical', click Apply, then click the link '#4 Rewrite the transport layer'.
    - expect: URL is REPORT(e2e000000000000000000000000p0004)
    - expect: Heading '#4 Rewrite the transport layer'
  2. Use browser Back.
    - expect: The list with 'Critical' still applied, only #4
  3. Open the report again and click '← Pull requests'.
    - expect: URL is LIST; the unfiltered list shows 27 pull requests (the link does not restore filters)
  4. Click Next, then open '#4 Rewrite the transport layer'.
    - expect: The same report opens from page 2

#### 3.2. Full report of pull request 1

**File:** `tests/ai/generated/report-full.spec.js`

**Steps:**
  1. Open REPORT(e2e000000000000000000000000p0001).
    - expect: Header: '#1 Reuse the client's default sentinel in the transport', 'UzairSabirKhan', 'demo/transport-shortcut → master', 'head 0000000', 'Analyzed', 'Low quality'
    - expect: Risk card: '0.01', 'Low', 'baseline model'
    - expect: Contributions: lines_added / 1 / -2.80; delta_complexity / 0 / -0.48; change_impact / 0.600 / -0.47; note 'Contributions are on the log-odds scale.'
    - expect: Change Impact Score '0.60' and '2 direct dependents, 34 indirect, 5 modules affected'
    - expect: CDI delta '+0.21', 'Limited Debt Mode, provisional', and the components 'complexity +0', 'coupling +1', 'duplication' and 'violations +1'
    - expect: Do not assert the duplication value here; it is shown unrounded, which is a defect, see scenario 5.4
    - expect: Heading 'New violations (3)'
    - expect: Note 'AI summary: not part of this release. MergeSentinel reports findings only; it does not block or approve merges.'
  2. Read the three violations in order.
    - expect: High, 'httpx/_transports/default.py:38', 'deny:transports->client', message "'httpx/_transports/default.py' (transports) imports 'httpx/_client.py' (client); denied by 'deny transports -> client'", 'Fix: remove the import or move the code out of layer client'
    - expect: Medium, 'httpx/_transports/default.py', 'builtin:coupling', "has fan-out 8, above the limit of 7", 'Fix: split the file or reduce its dependencies'
    - expect: Medium, 'custom:TRANSPORT_IMPORT_ALLOWLIST', 'transport imports httpx/_client.py, which is outside its allow list', with no 'Fix:' line

#### 3.3. Critical report with two violations

**File:** `tests/ai/generated/report-critical.spec.js`

**Steps:**
  1. Open REPORT(e2e000000000000000000000000p0004).
    - expect: '0.91 Critical', 'Low quality', lines_added / 1200 / -1.20
    - expect: 'New violations (2)'
    - expect: High 'httpx/_transports/http2.py:12' 'deny:transports->client'
    - expect: Critical 'httpx/_transports/http2.py:14' 'deny:transports->api'
    - expect: CDI delta reads 'Fewer than 30 recorded merges, so no CDI yet.'

#### 3.4. Analyzed reports without violations

**File:** `tests/ai/generated/report-no-violations.spec.js`

**Steps:**
  1. Open REPORT(e2e000000000000000000000000p0003).
    - expect: '0.71 High', 'Low quality'
    - expect: 'New violations (0)' and 'This pull request introduces no violations.'
    - expect: Change Impact '0.20' and '3 indirect'. Do not assert the wording of the two counts of 1 here, see scenario 5.5
  2. Open REPORT(e2e0000000000000000000000000f008).
    - expect: '#8 Maintenance change 08', '0.45 Medium', 'Medium quality', 'New violations (0)'

#### 3.5. Pending report has no results

**File:** `tests/ai/generated/report-pending.spec.js`

**Steps:**
  1. Open REPORT(e2e000000000000000000000000p0006).
    - expect: '#6 Bump certifi' with status 'Pending'
    - expect: 'Analysis is pending; this page shows the report once it finishes.'
    - expect: No Risk, Change Impact or New violations card, no quality pill, no analyzed time

#### 3.6. Failed report shows the reason

**File:** `tests/ai/generated/report-failed.spec.js`

**Steps:**
  1. Open REPORT(e2e000000000000000000000000p0007).
    - expect: Status 'Failed'
    - expect: An alert in main reads 'Analysis failed: git fetch failed: the head commit is no longer on GitHub. Push a new commit to analyse again.'
    - expect: No Risk, Change Impact or New violations card

#### 3.7. Nonexistent and other-tenant reports are not found

**File:** `tests/ai/generated/report-not-found.spec.js`

**Steps:**
  1. Open `/pulls/not-a-real-id`.
    - expect: '404' and 'This page could not be found.' inside the dashboard layout
    - expect: The HTTP status is wrong today (200), which is a defect, see scenario 5.7
  2. Open `/pulls/e2e000000000000000000000000p9999`.
    - expect: The same not-found page
  3. Open `/pulls/e2e000000000000000000000000p0201` (other tenant).
    - expect: The same not-found page
    - expect: 'Rotate the secret service keys' and 'eve' are not shown in the main area

#### 3.8. Report from the second repository links back to it

**File:** `tests/ai/generated/report-second-repository.spec.js`

**Steps:**
  1. Open `/pulls/e2e000000000000000000000000p0101`.
    - expect: '#1 Add request timeouts to the router', 'feature/router-timeouts → main', '0.20 Low', 'High quality'
  2. Click '← Pull requests'.
    - expect: Heading 'Pull Requests UzairSabirKhan/express-lite' with 2 rows

### 4. Policy Validator

**Seed:** `tests/ai/seed.spec.js`

#### 4.1. Initial state

**File:** `tests/ai/generated/validator-initial.spec.js`

**Steps:**
  1. Open VALIDATOR.
    - expect: Heading 'Policy Validator UzairSabirKhan/httpx'
    - expect: 'Checks a policy draft together with the other policy files on master. Nothing is saved; policies take effect only when committed.'
    - expect: 'File path' is `policies/architecture.apl`
    - expect: 'Policy text' is empty, with one gutter line and a three-line example placeholder
    - expect: Validate and Clear buttons; no result panel

#### 4.2. Valid drafts pass

**File:** `tests/ai/generated/validator-valid.spec.js`

**Steps:**
  1. Validate the draft: (1) `layer api = "httpx/_api.py"` (2) `layer client = "httpx/_client.py"` (3) `deny client -> api severity high`
    - expect: 'Validation passed'
    - expect: 'Syntax errors: 0 · Semantic errors: 0 · Configuration errors: 0 · Warnings: 0'
    - expect: No issue rows, no flagged lines, 3 gutter lines
  2. Set File path to `policies/extra.apl` and validate: (1) `layer extra = "httpx/_extra.py"` (2) `deny extra -> client`
    - expect: 'Validation passed' (uses a layer from the committed file)
  3. Restore `policies/architecture.apl` and validate: (1) `layer api = "httpx/_api.py"` (2) `deny api -> package "requests" severity low`
    - expect: 'Validation passed'

#### 4.3. Empty and comment-only drafts pass

**File:** `tests/ai/generated/validator-empty.spec.js`

**Steps:**
  1. Open VALIDATOR and click Validate without typing.
    - expect: 'Validation passed', all four counts 0, no issue rows
  2. Validate: (1) three spaces (2) empty line (3) `# only a comment`
    - expect: 'Validation passed', all counts 0, 3 gutter lines

#### 4.4. E001 syntax errors

**File:** `tests/ai/generated/validator-e001.spec.js`

**Steps:**
  1. Validate: (1) `layer api = "httpx/_api.py"` (2) `layr client`
    - expect: 'Validation failed'
    - expect: 'Syntax errors: 1 · Semantic errors: 0 · Configuration errors: 0 · Warnings: 0'
    - expect: `E001 policies/architecture.apl:2 expected 'layer', 'allow' or 'deny', found 'layr'`
    - expect: Only line 2 flagged
  2. Validate: (1) `layer api = "httpx/_api.py"` (2) `layer client = "httpx/_client.py"` (3) `deny client -> api severity urgent`
    - expect: `E001 policies/architecture.apl:3 invalid severity 'urgent' — expected low, medium, high or critical`
    - expect: Line 3 flagged
  3. Validate: (1) `layer api = "httpx/_api.py` (closing quote missing)
    - expect: `E001 policies/architecture.apl:1 unterminated string`
  4. Validate: (1) `layer api = "httpx/_api.py"` (2) `layer client = "httpx/_client.py"` (3) `allow client ->> api`
    - expect: `E001 policies/architecture.apl:3 '->>' is only valid in deny rules`
  5. Validate: (1) `layer api = @`
    - expect: `E001 policies/architecture.apl:1 unexpected character '@'`
  6. Validate: (1) `layer api = "httpx/_api.py"` (2) `deny api ->> package "requests"`
    - expect: `E001 policies/architecture.apl:2 '->>' cannot target a package`
  7. Validate: (1) `layer package = "x/**"`
    - expect: `E001 policies/architecture.apl:1 'package' is a reserved word and cannot be a layer name`
  8. Validate: (1) `layer api = ""`
    - expect: `E001 policies/architecture.apl:1 empty pattern`
    - expect: Each draft in this scenario has exactly one issue, counted as a syntax error

#### 4.5. E002 conflicting allow and deny

**File:** `tests/ai/generated/validator-e002.spec.js`

**Steps:**
  1. Validate: (1) `layer api = "httpx/_api.py"` (2) `layer client = "httpx/_client.py"` (3) `allow client -> api` (4) `deny client -> api severity high`
    - expect: 'Validation failed', 'Semantic errors: 1', other counts 0
    - expect: `E002 policies/architecture.apl:4 conflicting rules — allow and deny both declared for client -> api (see line 3)`
    - expect: Line 4 flagged
  2. Swap lines 3 and 4 and click Validate.
    - expect: The same message, on line 4 (always the later rule)
  3. Set File path to `policies/extra.apl` and validate: (1) `allow transports -> client`
    - expect: `E002 policies/extra.apl:1 conflicting rules — allow and deny both declared for transports -> client (see policies/architecture.apl:5)`
    - expect: Line 1 flagged

#### 4.6. E003 undeclared layer

**File:** `tests/ai/generated/validator-e003.spec.js`

**Steps:**
  1. Validate: (1) `layer api = "httpx/_api.py"` (2) `deny api -> nowhere severity high`
    - expect: 'Validation failed', 'Semantic errors: 1'
    - expect: `E003 policies/architecture.apl:2 undeclared layer 'nowhere'`
    - expect: Line 2 flagged
  2. Validate: (1) `deny ghost -> phantom`
    - expect: One issue only: `E003 policies/architecture.apl:1 undeclared layer 'ghost'`
  3. Set File path to `policies/extra.apl` and validate: (1) `deny client -> cache`
    - expect: `E003 policies/extra.apl:1 undeclared layer 'cache'`

#### 4.7. E004 duplicate layer

**File:** `tests/ai/generated/validator-e004.spec.js`

**Steps:**
  1. Validate: (1) `layer api = "httpx/_api.py"` (2) `layer api = "httpx/_client.py"`
    - expect: 'Validation failed', 'Semantic errors: 1'
    - expect: `E004 policies/architecture.apl:2 duplicate layer 'api' (also declared in policies/architecture.apl:1)`
    - expect: Line 2 flagged
  2. Set File path to `policies/extra.apl` and validate: (1) `layer client = "httpx/other.py"`
    - expect: `E004 policies/extra.apl:1 duplicate layer 'client' (also declared in policies/architecture.apl:3)`
    - expect: Line 1 flagged

#### 4.8. E005 layer denies itself

**File:** `tests/ai/generated/validator-e005.spec.js`

**Steps:**
  1. Validate: (1) `layer api = "httpx/_api.py"` (2) `deny api -> api severity high`
    - expect: 'Validation failed', 'Semantic errors: 1'
    - expect: `E005 policies/architecture.apl:2 layer 'api' cannot deny itself: dependencies inside a layer are always allowed`
    - expect: Line 2 flagged
  2. Replace line 2 with `deny api ->> api` and click Validate.
    - expect: The same E005 message on line 2

#### 4.9. Several errors are all reported in line order

**File:** `tests/ai/generated/validator-multiple.spec.js`

**Steps:**
  1. Validate: (1) `layer api = "httpx/_api.py"` (2) `layer api = "httpx/_client.py"` (3) `layer data = "d/**"` (4) `allow api -> data` (5) `deny api -> data` (6) `deny api -> nowhere` (7) `deny data -> data` (8) `layr x`
    - expect: 'Validation failed'
    - expect: 'Syntax errors: 1 · Semantic errors: 4 · Configuration errors: 0 · Warnings: 0'
    - expect: Five rows in order: E004 line 2, E002 line 5, E003 line 6, E005 line 7, E001 line 8
    - expect: Lines 2, 5, 6, 7, 8 flagged; lines 1, 3, 4 not flagged

#### 4.10. Correcting a draft and using Clear

**File:** `tests/ai/generated/validator-correct-and-clear.spec.js`

**Steps:**
  1. Validate: (1) `layer api = "httpx/_api.py"` (2) `layr x`
    - expect: 'Validation failed' with one E001 on line 2
  2. Delete line 2 without clicking Validate.
    - expect: The old result panel stays until the next validation
  3. Click Validate.
    - expect: 'Validation passed', no issue rows
  4. Set File path to `policies/extra.apl`, then click Clear.
    - expect: 'Policy text' is empty, one gutter line, no result panel
    - expect: File path keeps `policies/extra.apl`
  5. Reload the page.
    - expect: File path is back to `policies/architecture.apl` and the editor is empty (drafts are not saved)

#### 4.11. Draft over 256 KiB is rejected

**File:** `tests/ai/generated/validator-oversize.spec.js`

**Steps:**
  1. Open VALIDATOR, fill 'Policy text' with `# ` followed by 262144 letters `a`, and click Validate.
    - expect: An alert appears in main (stable)
    - expect: Neither 'Validation passed' nor 'Validation failed' is shown
    - expect: The HTTP 500 behind this alert is a defect, see scenario 5.8
  2. Click Clear.
    - expect: The alert and the text are removed

### 5. Known defects (fail today)

**Seed:** `tests/ai/seed.spec.js`

#### 5.1. Clear filters should reset the dropdowns

**File:** `tests/ai/generated/defect-clear-filters-controls.spec.js`

**Steps:**
  1. On LIST select status 'Failed' and click Apply. Wait until the new page is interactive (hydrated), then click the 'Clear filters' link. An earlier click reloads the whole page, which resets the dropdowns and hides the defect.
    - expect: The list shows 27 pull requests (works today)
    - expect: The Analysis status control should read 'Any status'. Today it still reads 'Failed', and clicking Apply filters by Failed again

#### 5.2. Header repository selector should match the page

**File:** `tests/ai/generated/defect-repo-selector.spec.js`

**Steps:**
  1. In a fresh session with no `ms_repo` cookie, open LIST.
    - expect: The page shows UzairSabirKhan/httpx
    - expect: The header 'Repository' selector should show UzairSabirKhan/httpx. Today it shows UzairSabirKhan/express-lite
  2. Open `/pulls` (shows express-lite) and choose UzairSabirKhan/httpx in the header selector.
    - expect: The heading changes to httpx (works today)
    - expect: The selector should show httpx. Today it stays on express-lite until the page is reloaded

#### 5.3. Menu navigation from a report should keep the repository

**File:** `tests/ai/generated/defect-report-nav-repository.spec.js`

**Steps:**
  1. In a fresh session, open LIST, click Next, open '#4 Rewrite the transport layer', then click 'Pull Requests' in the left menu.
    - expect: The list should be for UzairSabirKhan/httpx. Today it shows UzairSabirKhan/express-lite, because the menu link from a report has no `repo` parameter

#### 5.4. CDI component values should be rounded

**File:** `tests/ai/generated/defect-cdi-rounding.spec.js`

**Steps:**
  1. Open REPORT(e2e000000000000000000000000p0001) and read the CDI components line.
    - expect: The line contains 'duplication' followed by a number (works today)
    - expect: The duplication value should be rounded: no more than 3 decimal places. Today it reads '-0.0006051730189661209'. Same defect as DEF-01 in `tests/ui/report.spec.js`

#### 5.5. Counts of one should be singular

**File:** `tests/ai/generated/defect-singular-counts.spec.js`

**Steps:**
  1. On LIST select Risk band 'High' and click Apply.
    - expect: Only #3 (works today)
    - expect: The pager should read '1 pull request · page 1 of 1'. Today it reads '1 pull requests · page 1 of 1'
  2. Open REPORT(e2e000000000000000000000000p0003).
    - expect: Change Impact should read '1 direct dependent, 3 indirect, 1 module affected'. Today it reads '1 direct dependents, 3 indirect, 1 modules affected'

#### 5.6. The pager should not show a page past the last one

**File:** `tests/ai/generated/defect-page-past-end.spec.js`

**Steps:**
  1. Open LIST with `&page=99`.
    - expect: The pager shows a total of 27 pull requests (works today)
    - expect: The current page number should not be greater than the number of pages. Today the pager reads 'page 99 of 2'

#### 5.7. A missing report should return HTTP 404

**File:** `tests/ai/generated/defect-not-found-status.spec.js`

**Steps:**
  1. Open `/pulls/e2e000000000000000000000000p9999` and keep the navigation response.
    - expect: 'This page could not be found.' (works today)
    - expect: The response status should be 404. Today it is 200, because `app/(app)/loading.tsx` starts streaming the response before `notFound()` runs

#### 5.8. An oversized draft should not cause a server error

**File:** `tests/ai/generated/defect-oversize-status.spec.js`

**Steps:**
  1. Open VALIDATOR, fill 'Policy text' with `# ` followed by 262144 letters `a`, start waiting for the POST response to `/policy-validator`, and click Validate.
    - expect: An alert appears in main (works today)
    - expect: The POST response status should be below 500. Today it is 500, although the API itself answers 413
    - expect: The alert should read 'policy text is larger than 256 KiB', on a production build as well

#### 5.9. A failed analysis should not be labelled 'analyzed'

**File:** `tests/ai/generated/defect-failed-analyzed-label.spec.js`

**Steps:**
  1. Open REPORT(e2e000000000000000000000000p0007).
    - expect: The report header (`article header`) shows '#7 Experimental HTTP/3 support' and status 'Failed' (works today)
    - expect: An alert in main reads 'Analysis failed: git fetch failed: the head commit is no longer on GitHub. Push a new commit to analyse again.' (works today)
    - expect: The report header should not say 'analyzed'. Today it reads 'analyzed <time>', because the API returns the run's finish time as `analyzed_at` whatever the status. Do not assert the time format
