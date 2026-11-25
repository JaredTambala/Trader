# Choosing the Trader documentation menu

**Recommendation, 25 November 2026. Accept the revised five-entry menu for implementation.** Readers of the current and revised menus made equally appropriate first choices on eleven tasks. The revised menu presents 31 entries under five primary headings, compared with 122 under eleven headings in the current menu. It gives all eight manuals a named entrance. Current capability status and project documentation sit in the utility navigation. The articles, chapter sequences and their links are identical in the three views.

The Product Owner saw the [side-by-side local preview](http://127.0.0.1:8001/) before the trial and described the first proposal as “massively improved”. The first proposal subsequently returned for two navigation corrections. This record submits the [revised preview](http://127.0.0.1:8001/revised/) for Jared's design decision. The [current site](http://127.0.0.1:8001/current/) and [first proposal](http://127.0.0.1:8001/proposed/) remain available for comparison.

## What the comparison established

Six independent agent readers each received eleven task prompts, access to one menu and a desktop Chromium viewport of 1440 × 900. Two readers saw each version. Order varied between readers. Each recorded every first choice and expected content before opening a submenu. They then followed the visible links, recorded wrong turns and identified the page or section that supplied an answer. Each observation retains its reader, version, prior expectation, route, endpoint and outcome in the [reader evidence](TRD-871-reader-observations.jsonl).

| Result | Current menu | First proposal | Revised proposal |
| --- | ---: | ---: | ---: |
| Primary headings | 11 | 5 | 5 |
| First choices on a route identified before the trial | 22/22 | 20/22 | 22/22 |
| Endpoints independently judged to support the requested answer | 21/22 | 22/22 | 22/22 |
| Backtracks recorded by readers | 4 | 3 | 1 |
| Tasks using site search | 0 | 0 | 0 |

The current menu set a high bar. Each pair of readers found a suitable first heading for every task. One current-menu reader inferred the strategy return type from the generated API's separate class entry. The method entry itself omits the return annotation, so that endpoint received partial credit for the exact-type question. Both revised readers reached the explicit return type in the behavioural contract in two selections.

The proposed gate required at least 20 appropriate first choices and a score at least as high as the current menu. It also required both readers to find both first tutorials, the contract, recovery and both requested manuals through their intended entrance without search. The first proposal fell short of the current first-choice score. One reader also had to leave Reference to answer the return-type question. The revised proposal met both conditions. All six protected routes passed twice.

| Reader task | Appropriate first choices, current / first / revised | What happened on the revised menu |
| --- | --- | --- |
| Open the empty Console and verify its connection | 2 / 2 / 2 | Both chose Getting Started and reached the connection lesson. |
| Replay the supplied bars and explain the empty trades file | 2 / 2 / 2 | Both chose the independent Python entry under Getting Started. |
| Compare the realised account outcomes | 2 / 2 / 2 | Both followed Using Trader into research and the worked allocator comparison. A reader needed the example text to recognise the rejected short. |
| Find the exact strategy return type | 2 / 2 / 2 | Both selected Reference → Strategy evaluation and return type. The passage explicitly names `StrategyOutput`. |
| Investigate an interrupted run with a possibly open broker order | 2 / 2 / 2 | Both chose Using Trader → Operate and recover a run and reached the order inspection section. This tests discovery of the runbook. [TRD-866 and TRD-867](TRD-858-integrated-review.md#correction-ownership-and-independent-acceptance) own the separate instruction defects. |
| Read the Agents manual in order | 2 / 2 / 2 | Both opened Package Manuals → Agents and found the learning path. |
| Read the Console frontend manual | 2 / 2 / 2 | Both selected the frontend directly. The API is a separately named manual. |
| Check present capability and qualification | 2 / 0 / 2 | Both selected the Capability status shortcut, then the capability matrix. |
| Understand the ecosystem before running anything | 2 / 2 / 2 | Both chose What is Trader? and reached the explanation on Home or its conceptual handoff. |
| Find the rules for documenting a module change | 2 / 2 / 2 | Both chose Project documentation. One revisited the contributor index from the quality gate for the exposition standard, the one backtrack on the revised menu. |
| Locate decision evidence and relate it to the run | 2 / 2 / 2 | Both chose Reference → Database schema and record keys. The table identifies `signal_events`, `run_id` and `cycle_id`. The schema is a valid exact-record destination alongside the planned Event Store explanation. |

The predeclared current choices were Getting Started for cards 1–2, Research methods and examples or Journeys for 3, Reference for 4, 6 and 7, Operations or Journeys for 5, Capability status and history for 8, Home, Concepts or Architecture for 9, Operations or Reference for 10, and Concepts, Architecture, Reference or Journeys for 11. Each [proposed task card](TRD-871.md#first-click-comparison) specified its acceptable entrance before the trial. For the revision, the new Capability status shortcut also qualified for card 8. A successful detour via a historical roadmap did not earn first-choice credit. Readers knew neither this key nor the other menus.

## What changed after the first trial

**Current status.** Both first-proposal readers expected Project documentation to tell them what works today. Both entered the historical research roadmap and eventually recovered via a link to Product State. Moving **Capability status** beside **Project documentation** exposes that distinction before the reader opens either. The revised readers reached today's evidence directly.

**Exact lookup.** Both first-proposal readers chose the right section for the Python return type. The next link, **Strategy API**, delivered a generated method signature without a return annotation. The revision adds **Strategy evaluation and return type** beside the clearly labelled **Generated strategy API**. Both point to existing articles. The schema link now says **Database schema and record keys**, describing the destination it actually opens.

**Architecture.** A check of every old menu path found the cross-package ownership article had lost its contextual entrance from the overview. The revised **What is Trader?** menu offers **Package ownership and authority** alongside **System architecture**. This came from the coverage check. The trial did not contain a separate question about that page.

The last source of friction in the revised trial was the relationship between the documentation quality gate and the exposition standard. One contributor consulted both and returned to the index. That observation is available for the cutover review. These are small, formative agent trials. The numbers describe these tasks, and Jared's feedback is the human evidence about the experience.

## Coverage and reproducibility

The [122-entry route map](TRD-871-route-map.tsv) records the rendered current menu label, configured Markdown path, published route, resolved source file, proposed home, additional direct entrances and an observed link path. All 104 distinct configured source paths remain reachable. A package manual can link to the same source under a second published mount. The last column gives the shortest verified contextual route to either mount of that exact file. The preceding column retains the path to the original URL. The longest route to an original URL traverses eight pages. The less direct route to the specialist Superset demo traverses five pages from Using Trader, and the contributor index also links directly to it. The first-click tasks did not exercise that demo.

The [initial menu definition](TRD-871-menu-initial.json), [revised definition](TRD-871-menu.json) and [private renderer](TRD-871-preview.py) reproduce the views from the locally built site at `2f196e859be864cbca86d30edeb0de640d525fe2`. The prototype replaces global navigation in copies of those pages, retaining the original previous/next links. All three variants contain the same 187 HTML URLs, including the error page. Everything after the navigation, including all 186 article regions, is byte-identical. The other 84 files, including the search index, are identical. Rebuilding the complete private comparison reproduced all 814 output files byte for byte. The current product on main and the isolated Research/predictive integration have their own revision histories.

To reproduce, check out the pinned revision in a clean directory and build the site there. Run the renderer from the programme records checkout against that build and give it a new output directory. Serve only the generated comparison directory on loopback. The procedure uses the existing project environment. It does not require a new service or tracked generated HTML.

```text
uv run --no-sync mkdocs build --strict --clean --site-dir "$pinned_site"
uv run --no-sync python plans/documentation_reconstruction/packages/TRD-871-preview.py "$pinned_site" "$private_comparison"
python3 -m http.server 8001 --bind 127.0.0.1 --directory "$private_comparison"
```

Both proposal builds passed the published-link and direct home-to-Reference verifier. In Chromium, the five primary labels, project utility and keyboard navigation to the contract chooser worked at 1440 and 390 pixels wide. On the revision, the capability shortcut and a typed site search followed by opening a result also worked at both widths. The first search probe filled the box without a keyboard event, and an early mobile probe attempted to use the menu before it had reopened. Testing with typed input and awaiting the visible mobile menu confirmed the reader path. The decision tests ran on desktop. Mobile checks were functional probes.

```text
uv run --no-sync python tests/cross_package/documentation/support/verify_site_links.py "$private_comparison/proposed"
uv run --no-sync python tests/cross_package/documentation/support/verify_site_links.py "$private_comparison/revised"
uv run --no-sync ruff check plans/documentation_reconstruction/packages/TRD-871-preview.py
uv run --no-sync pytest tests/cross_package/documentation/{test_package_documentation,test_agent_orchestration_docs,test_controlled_qualification_docs,test_research_capability_docs,test_research_roadmap_docs,test_information_architecture,test_published_site_links,test_source_excerpts}.py -q -o addopts= -p no:cacheprovider
uv run --no-sync mkdocs build --strict --clean --site-dir "$programme_check_site"
```

The eight suites passed 68 tests with one upstream websockets deprecation warning. The private programme records are excluded from the product build, sitemap and search index. The checks used local rendered output and local Git targets. No hosted deployment or product behaviour changed.

## Product Owner decision

[TRD-871](https://app.notion.com/p/423e5fade83181cbbdbfd8f472944550) is in design review. Jared can accept the revised menu for implementation, return specific labels or retain the current menu. Record the decision against the revised menu definition and this report. Acceptance opens a bounded implementation package for the global navigation and the tests that encode it. The integrated Phase VI assessment and its five content corrections retain their own gates.
