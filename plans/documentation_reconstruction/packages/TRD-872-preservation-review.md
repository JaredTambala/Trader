# Independent preservation and route review for TRD-872

**Pass for the navigation cutover.** The normal MkDocs build presents the accepted five headings, 31 primary choices and two utilities. Each of the eight manuals opens through its own label. Getting Started still opens the Console connection lesson or the Python replay. Reference opens the contract chooser directly. Every article retains its existing URL, body, anchors and previous/next controls on each of the two checked publication candidates.

## Candidates and checks

Main was compared with its own pre-cutover site at `91777366393559d68c9b347c2bdf55b36042f804`. The combined comparison uses its own pre-cutover site at `2f196e859be864cbca86d30edeb0de640d525fe2`. The resulting candidate revisions are `e7db0a3f9efcaab7e4b80fe17a3ade1f539f385a` and `02b6be29c2aa4a459a170de953035f99bdcc7b19`, respectively. I checked the TRD-872 acceptance criteria, its linked initiative, the TRD-871 trial, the accepted menu JSON and both columns of the accepted route map.

| Measured from rendered files | Main | Combined |
| --- | ---: | ---: |
| All files / HTML routes | 271 / 187 | 271 / 187 |
| Byte-identical article regions | 186 / 186 | 186 / 186 |
| HTML IDs and named anchors preserved, with order and duplicates | 5,814 | 5,842 |
| Enabled previous/next destinations preserved | 206 | 206 |
| Identical search-index entries | 4,087 | 4,109 |
| Ordered menu destinations resolved under their specified labels | 7,667 / 7,667 | 7,667 / 7,667 |
| Working article links across the site | 1,982 / 1,982 | 2,054 / 2,054 |
| Working article links from the original 109 source routes | 1,230 / 1,230 | 1,269 / 1,269 |

The checks compared raw article blocks, all page titles, search dialog and trigger markup, and enabled and disabled paging controls. They also compared all material before and after the global navigation apart from the generated homepage build comment. The 404 message and its anchors match. Each candidate retained 83 of its 84 non-HTML files byte for byte. The one changed file was the navigation stylesheet. Both sitemaps and search index files were byte-identical to their respective baselines. Neither site contains a programme file, sitemap route or search location under `documentation_reconstruction/`.

From each of the 187 HTML files, the script compared the ordered headings, link labels, targets and fragments with the accepted JSON. It applied the actual directory URL for an article and an arbitrary deep missing request URL for a 404. This checks all 41 menu destinations from every page, including the home page, nested package articles and the error page. The eight distinct manual titles include **Trader Console** and **Trader Console API**. Both Python replay paths (`/_packages/trader/docs/tutorial/` and `/_packages/trader/tutorial/`) open the replay, and `/workflows/console_connection/` opens the Console lesson. The strategy contract link reaches its named section. I rebuilt the site under the root configuration and with a versioned site URL of `https://trader.readthedocs.io/en/latest/`. All 7,667 target checks also passed in the simulated versioned deployment. This exercised the emitted 404 menu at a nested missing URL. No external site was contacted.

## Old entrances and historical links

All 122 old menu placements, representing 104 distinct configured paths, remain reachable from their proposed headings on both sites. On combined, all 375 article-edge occurrences in the two route-map columns reproduce. The accepted map was drawn on combined. Main reproduces all 122 shorter same-source routes. Three literal walks to the original URL use two article links that already differed on main. They are Research architecture → Coding and Product State → Agents roles and authority (also used on the Specialists walk). All three exact destinations remain reachable through Package Manuals → Core platform → contributor index → historical documentation surface → named chapter, verified from rendered article links. The relevant Research or Agents manual also directly opens its copy of the same chapter. Full byte parity with the main baseline establishes those differences predate the menu change.

I joined the 249 failure rows and 738 working rows by the exact source and historical href, applied the 80 TRD-860 overrides and the four label changes recorded in the last integrated audit. The failure ledger reproduces all 249 original source, route, href, label and cause tuples. The combined replay checked current article identity, href or labelled replacement hop, final target and fragment, and repository revision and path as applicable.

| Historically observed result | Combined candidate |
| --- | --- |
| 249 originally broken | 211 direct, 32 repaired, six verified replacements |
| 738 originally working | 696 direct, 28 verified replacements, 14 separate predictive-feature dependencies |

All 973 non-deferred historical rows account for a destination on combined. The 13 deferred handoffs remain absent, and the surviving fourteenth link opens the narrower equity qualification. TRD-855 owns the older independent-alpha claim. On main, the older Research manual lacks five labelled hops across four combined-specific replacement rows and uses different link text on six direct handoffs with the same destinations. Those differences are already present on its own baseline.

For the all-article crawl, main has 1,691 site links, 284 repository links against main and seven revision-pinned links. Combined has 1,737, 310 and seven, respectively. The counts and the original 109-route counts reproduce the last integrated review exactly. Both sites retain the dispositions of all 179 earlier publication returns: 177 repaired handoffs, one narrower live pointer and one checkout path retained as historical prose. These are distinct from the 14 original predictive-feature exceptions. Repository checks used local files, pinned Git objects, source line bounds and named Markdown headings. The original discovery build itself was not reconstructed again; the historical side of the comparison uses the retained Phase II and integrated ledgers.

## Commands and scope

Shell commands below were run from the temporary review directory with absolute destinations. `preservation_check.py` and the captured `preservation-check.log` are beside this report. The Python script uses the rendered HTML and the frozen decision files, independent of the product menu test implementation.

```sh
cd /tmp/trader-nav-cutover-0u1pvu0b/main
env PYTHONDONTWRITEBYTECODE=1 /home/jared/Trader/.venv/bin/python -m mkdocs build --strict --clean --site-dir /tmp/trader-nav-cutover-0u1pvu0b/independent-normal
env PYTHONDONTWRITEBYTECODE=1 /home/jared/Trader/.venv/bin/python - <<'PY'
from mkdocs.config import load_config
from mkdocs.commands.build import build
build(load_config(config_file='mkdocs.yml', site_url='https://trader.readthedocs.io/en/latest/', site_dir='/tmp/trader-nav-cutover-0u1pvu0b/independent-versioned', strict=True))
PY
cd /tmp/trader-nav-cutover-0u1pvu0b
/usr/bin/python3 preservation_check.py
git -C main status --short
git -C combined status --short
```

The independent strict rebuild, versioned build and final comparison completed successfully. The script prints the known cross-baseline differences described above. Both source worktrees had clean short status at the final check. This review covered preservation, static routes, the search index and local build behavior. Browser interaction, local server switching, and disposition of the separate passage reviews are outside this reviewer's assignment. No source or Notion records were edited by this reviewer.
