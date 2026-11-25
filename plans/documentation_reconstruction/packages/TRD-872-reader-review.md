# Independent reader review for TRD-872

**Decision — PASS, 25 November 2026.** The production candidate delivers the approved menu. A new reader can choose the Console or Python tutorial, look up the exact strategy return contract, find capability status and contributor guidance separately, recover a run, or enter either requested package manual. All paths checked below passed.

## Candidate and method

Reviewed the generated output in /tmp/trader-nav-cutover-0u1pvu0b/cutover-combined. Compared it with the approved TRD-871 menu and with the running full preview at http://127.0.0.1:8001/revised/. The first build in site-combined reproduced two clipping problems on the approved preview. The revised publication candidate corrected both during this review.

Used real headless Chromium through the installed Playwright library, with non-loopback requests blocked. The candidate was served using python3 -u -m http.server 0 --bind 127.0.0.1 --directory /tmp/trader-nav-cutover-0u1pvu0b/cutover-combined. Browser checks drove rendered controls, followed links, measured visible text ranges and bounding boxes, checked dropdown hit targets, and entered real searches.

| Checked artifact | SHA-256 |
| --- | --- |
| Final index.html | 631b11b2bc966f3f33245fd024e740abb4fcfd3fbf738f2442c66120896e961a |
| Final stylesheets/extra.css | 17ae62c09424b00bb329b31a3dfcbe7cfa0e5f19dfefe0bbf37d68b452114070 |
| Approved TRD-871-menu.json | a73d84302dd6ba1c2a540b9432876fcad0c58f2d64b0ac440f77823a83d0c74c |

## Reader journeys

Traversed the menu on desktop (1440 × 900), at the expanded-menu breakpoint (992 × 768), and on a phone (360 × 640). Each of these checks passed on all three.

- Getting Started opened the tutorial chooser and both direct tutorials. The chooser itself opened the same Console and Python tutorials. The Console page covers starting the database and API, opening the browser, and reading the connection. The Python page covers loading bars, running the replay and reading its exports.
- Reference opened the “Closed custom strategy evaluations” section with its heading visible below the fixed header after scrolling settled. The next paragraph names Strategy.evaluate(context) and StrategyOutput. Generated strategy API opened “Strategy contracts” with Strategy, StrategyContext and StrategyOutput entries.
- Capability status opened “Capability status and history.” Project documentation → Contributor index opened the contributor index with planning, delivery, and documentation quality sections.
- Using Trader → Operate and recover a run opened Operations. The “Core order recovery runbook” link from that page opened the order-recovery-runbook fragment in the core operations manual.
- Package Manuals → Console frontend opened the Trader Console manual. Agents (trader_agents) opened the agent manual with its learning path and boundaries.
- Entering “reconciliation” into Search after local indexing produced results. Selecting “Documentation reconciliation” opened the corresponding page.
- Tab and Enter operated the collapsed navigation at phone width. ArrowDown opened a primary dropdown and stepped through its links, Escape returned focus to its trigger, and Enter followed the selected concepts link. The n and p shortcuts advanced to the tutorial chooser and returned home. The s and ? shortcuts opened Search and keyboard help, and Escape dismissed each dialog.

## Layout and approved-menu fidelity

The five primary and two utility labels, ordered together with all 41 destination labels and resolved links, matched TRD-871-menu.json at widths of 320, 360, 390, 991, 992, 1024, 1280 and 1440 CSS pixels. Each dropdown was opened. Labels fit inside the dropdown and viewport, displayed top-level controls had distinct bounds, and visible submenu labels accepted pointer hits. The exact strategy fragment was also checked across these eight widths.

At 992 pixels on the approved preview, the Project documentation dropdown extended about 19 pixels past the viewport, clipping roughly two pixels of “Documentation migration map”. On the candidate the menu spans x = 660–940. At 360 pixels on the approved preview, “Standard implementations (trader_standard)” extended to x = 388. The candidate wraps the full label within the x = 12–348 menu. Desktop controls wrap onto rows, while the narrower mobile menu opens from the hamburger. The candidate preserved menu contents and destination behavior across that transition.

## Scope

This decision covers local Chromium reader interactions, search, keyboard navigation and responsive menu geometry. External CDN assets were blocked in both builds. Hosted deployment, other browser engines, assistive technology and executing the tutorials themselves were outside this reader review.
