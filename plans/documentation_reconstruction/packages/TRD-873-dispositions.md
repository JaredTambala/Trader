# Disposition of the previous manual

The [page register](TRD-873-page-status.tsv) records where each article in the previous public manual came from and what happened to it. Look up a former URL in `former_route`, or search `checkout_source` to find every URL that exposed the same file. The former sources remain available for maintenance and historical comparison.

| Former route disposition | Count | Meaning |
| --- | ---: | --- |
| Replaced at same route | 1 | The ecosystem introduction occupies `/`. Its earlier source is `docs/start_here.md`. |
| Replaced at new route | 14 | A new destination takes over the publishing role of the former start-page alias, Getting Started chooser, eight package landings or four generated API selections. |
| Work In Progress | 127 | The former article is withheld. Reusing material requires reviewing the passage against an authorised chapter and its source. |
| Excluded | 44 | The reason identifies the scope decision for that article. Examples include named experiments, target designs, capability status and contributor material. |

A successor describes a reader's destination. The `former_source_status` column records the editorial decision for the actual source. An unreviewed old landing or API selection remains **Work In Progress** even when a new manual serves the same reader. Each alias carries the same editorial status for its shared source. For example, both former URLs for the core architecture chapter resolve to `src/trader/docs/architecture.md`. That chapter remains available for evidence and passage-level review.

The `excluded_material_in_former_article` column flags the 65 former article URLs whose indexed text explicitly mentions an experiment identifier from E1 through E6. It applies to mixed-content pages too. The old demonstration-journeys article itself is excluded. An empty cell means the literal identifier check found no match. Every source considered for reuse still requires a reading against the publication scope.

## Coverage evidence

The comparison uses the [TRD-872 combined cutover](TRD-872.md#product-change-and-source-revisions) at `02b6be29c2aa4a459a170de953035f99bdcc7b19`. Enumerating the build found **186 article HTML files** and the generated error page. The 186 distinct article paths exactly matched the 186 page-level entries in the previous search index. The error page has no authored article source.

Each article's rendered edit link supplied its MkDocs source path. Resolving every repository symlink in that revision's Git tree yielded **126 distinct source files**, all present in the checkout. Of those, 83 are marked Work In Progress and 43 are excluded. Comparing the old URLs with the 18 formal article URLs found one shared route, `/`. Fourteen rows name successors at different URLs. The remaining 171 rows have no successor recorded. A successor entry does not establish a redirect or passage-level coverage.

To repeat the comparison, sort the former article URLs in ascending Unicode order with a leading slash and directory trailing slash, join them with LF, include one final LF and hash the UTF-8 bytes with SHA-256. The previous build, previous search index and register produce `a7a0be5e7626b474d31705d6002a6d134e5e507590e7e8bee7d1bf977a5196ea`.

All 83 retained draft sources have an individual Work In Progress disposition. Seventy-four carry a visible notice below the title. Nine overlapping engineering edits have their notice in the register only. The `notice_at_cutover` column identifies them for later reconciliation. A current API reference labels its own coverage where public interfaces still await documentation.
