# trader_mcp source and preservation ledger

Compare baseline `5854d42b471da9e01387772e639d95585577bc10` with candidate `30353775ff938a5ecc40d9f91156c5ccf1ea7f8b`. All positions below are one-based source lines at those revisions. Each mapping gives the original heading or paragraph start followed by the candidate line where its complete text can be found after whitespace normalization. A range of paragraphs is never inferred from a heading match. The reader enters through the package README. The work-package chapter table supplies the corresponding route, code authorities and checks.

Re-expressed or corrected passages have separately named destinations below the exact-text mappings. Use Git at the pinned revisions to recover both complete texts, including tables and code blocks.

## README.md

Canonical comparison surfaces include package facade, `runtime/composition.py`, `runtime/server.py` and canonical role/service responsibilities.

| Baseline section | Baseline → candidate paragraph starts |
| --- | --- |
| `trader_mcp` | 1→1, 3→18, 5→3, 8→6, 15→46, 21→52 |
| Product boundary | 26→29, 28→31, 30→see below, 35→38, 39→42 |
| Public surface | 43→57, 45→see below, 51→65, 54→68 |
| Learning path | 62→20, 64→see below, 70→84, 74→see below, 77→76 |

| Baseline paragraph | Disposition, candidate passage and scope |
| --- | --- |
| 30 | Corrected invocation semantics. See the Product boundary passage. Installed tool registration, adapter execution guards (including configured providers and disabled backtests), and caller role/approval are independently checked. Verified against tools/experiments.py and the default-policy/registration tests. |
| 45 | Corrected invocation semantics. See the Product boundary passage. Installed tool registration, adapter execution guards (including configured providers and disabled backtests), and caller role/approval are independently checked. Verified against tools/experiments.py and the default-policy/registration tests. |
| 64 | Re-expressed. Learning path maps the tutorial, configuration, reply, catalogue, architecture and client usage to four tasks. |
| 74 | Consolidated. The closing cross-package handoff and product boundaries route domain meaning to Research and model selection to Agents. |

## docs/architecture.md

Canonical comparison surfaces include `tools/coordination.py`, `protocol/adapters.py`, `protocol/authoring.py`, `runtime/composition.py` and the named SDK integration tests.

| Baseline section | Baseline → candidate paragraph starts |
| --- | --- |
| MCP Architecture | 1→1 |
| Position in the system | 3→3, 5→5, 12→12 |
| Purpose and system principles | 17→84, 19→86, 22→89, 24→see below, 32→98 |
| Composition | 35→101, 37→103, 41→107, 48→114, 54→120 |
| Source responsibilities | 59→183, 61→see below, 69→193 |
| Call lifecycle | 72→22, 74→24, 76→26, 87→37 |
| Verification ownership | 90→205, 92→207, 94→209, 100→215 |
| Envelope | 106→57, 108→59 |
| Side effects | 112→63, 114→65, 119→see below |
| Recovery | 123→74, 125→76, 129→80 |
| Extension process | 133→196, 135→198 |
| Diagnostic request metadata | 142→167, 144→169, 151→176 |
| Trusted component authoring composition | 158→125, 160→127, 167→134, 172→139, 174→141, 184→151, 190→157, 196→163 |

| Baseline paragraph | Disposition, candidate passage and scope |
| --- | --- |
| 24 | Corrected invocation semantics. See the Side effects and Purpose and system principles passage. Installed tool registration, adapter execution guards (including configured providers and disabled backtests), and caller role/approval are independently checked. Verified against tools/experiments.py and the default-policy/registration tests. |
| 61 | Corrected invocation semantics. See the Side effects and Purpose and system principles passage. Installed tool registration, adapter execution guards (including configured providers and disabled backtests), and caller role/approval are independently checked. Verified against tools/experiments.py and the default-policy/registration tests. |
| 119 | Corrected invocation semantics. See the Side effects and Purpose and system principles passage. Installed tool registration, adapter execution guards (including configured providers and disabled backtests), and caller role/approval are independently checked. Verified against tools/experiments.py and the default-policy/registration tests. |

## docs/configuration.md

Canonical comparison surfaces include `catalogue/policy.py`, runtime composition, owned registration tests and the verified read-only support fixture.

| Baseline section | Baseline → candidate paragraph starts |
| --- | --- |
| MCP Configuration | 1→1, 3→8, 7→12, 9→14, 14→19 |
| Capability gates | 17→25, 19→27, 23→31, 33→see below |
| Coding workspace | 37→48, 39→50 |
| Providers | 43→54, 45→56, 49→60, 52→see below |
| Backend diagnostics | 56→63, 58→65 |

| Baseline paragraph | Disposition, candidate passage and scope |
| --- | --- |
| 33 | Corrected invocation semantics. See the Capability gates and first health call passage. Installed tool registration, adapter execution guards (including configured providers and disabled backtests), and caller role/approval are independently checked. Verified against tools/experiments.py and the default-policy/registration tests. |
| 52 | Corrected invocation semantics. See the Capability gates and first health call passage. Installed tool registration, adapter execution guards (including configured providers and disabled backtests), and caller role/approval are independently checked. Verified against tools/experiments.py and the default-policy/registration tests. |

## docs/contracts.md

Canonical comparison surfaces include `protocol/contracts.py`, `protocol/adapters.py`, actual scoped authoring ingress and the domain-owner/schema/test locators in each subsection. Retired contracts remain scoped to their original evidence.

| Baseline section | Baseline → candidate paragraph starts |
| --- | --- |
| MCP Tool Contracts | 1→1, 3→3, 5→5, 11→11, 16→16 |
| How to read this contract | 19→19, 21→21, 23→23, 28→28 |
| Envelope | 32→32, 34→34, 36→36, 51→51, 53→53, 65→65, 75→75, 82→82 |
| Contract design rule | 84→177, 86→179, 91→184, 96→189, 102→195 |
| Reusable-component authoring implementation contract | 109→269, 111→271, 118→278, 129→289, 134→294 |
| Functional Status Boundary | 145→202, 147→204, 155→212, 162→219, 168→225 |
| MLflow Contract Invariants | 172→811, 174→813, 178→817 |
| Durable Research Operation Contract | 196→584, 198→586, 208→596, 214→602, 219→607 |
| Deferred Walk-Forward Contract Invariants | 227→1451, 229→1453, 232→1456 |
| Control Plane And Execution Plane | 248→128, 250→130, 252→132, 254→134, 259→139, 261→141, 266→146, 268→148 |
| Orchestration Contracts | 281→416, 283→418, 286→421, 299→434 |
| Model-Backed Session Evidence | 303→438, 305→440, 308→443, 313→448, 323→458 |
| First-Slice Capability And Trust-Boundary Inventory | 328→463, 330→465, 335→470, 370→505 |
| Model-Backed Coordination And Specialist Contracts | 375→510, 377→512, 382→517, 387→522, 394→529 |
| Frozen Research Coordination Decision Contract (Removed) | 400→1294, 402→1296, 409→1303 |
| Frozen Specialist Task And Result Contracts (Removed) | 415→1309, 417→1311, 419→1313, 426→1320, 436→1330, 444→1338, 451→1345, 456→1350 |
| Frozen Research Composition Contracts (Removed) | 461→1355, 463→1357, 468→1362, 475→1369 |
| Frozen Operational Resume Contract (Removed) | 483→1377, 485→1379, 490→1384, 495→1389 |
| Frozen Deterministic Execution Contract (Removed) | 499→1393, 501→1395, 504→1398, 509→1403, 514→1408, 520→1414, 525→1419, 527→1421, 535→1429, 541→1435, 549→1443 |
| Side Effects | 555→105, 557→107, 565→115, 568→118, 571→121, 574→124 |
| Initial Data Agent Tools | 578→229, 580→231, 587→238, 593→244, 601→252, 603→254 |
| Agent Tool Inventory | 610→1216, 612→1218 |
| Canonical Implementation, Specification, And Optimisation Contracts | 682→615, 684→617, 702→635, 712→645, 726→659 |
| Runtime Prediction And Deployment Contracts | 742→728, 744→730, 750→736, 755→741, 762→748, 768→754, 774→760, 776→762, 791→777, 803→789, 810→796, 814→800, 819→805 |
| Method Package Artifacts | 825→835, 827→837, 830→840, 832→842, 837→847, 839→849, 845→855 |
| Maintained Implementation Template Catalog | 851→861, 853→863, 855→865, 861→871, 873→883, 875→885, 877→887, 880→890, 885→895, 888→904, 890→906, 914→930, 916→932, 919→935, 943→961, 945→963, 1013→1033, 1015→1035, 1024→1044, 1026→1046, 1033→1053, 1035→1055, 1042→1062, 1044→1064, 1059→1079, 1061→1081, 1070→1092, 1072→1094, 1090→1112, 1092→1114, 1104→1126, 1106→1128, 1121→1145, 1123→1147, 1145→1169, 1147→1171, 1163→1189, 1165→1191, 1178→1204, 1180→1206 |
| LangGraph Use | 1190→535, 1192→537, 1196→541, 1198→543, 1209→554 |
| Integrated approved-experiment qualification | 1212→557, 1214→559, 1221→566 |
| Canonical experiment session association | 1228→573, 1230→575 |
| Library-produced session evidence | 1239→261, 1241→263, 1243→265, 1245→267 |
| Human Python bundle registration | 1247→675, 1249→677, 1256→684, 1260→688, 1267→695, 1275→703, 1281→709, 1286→714 |
| Diagnostic request metadata | 1292→161, 1294→163, 1301→170 |
| Backtest admission comparison identity | 1308→720, 1310→722 |
| Component authoring ingress, custody and recovery | 1316→305, 1318→307, 1325→314, 1331→320, 1337→326, 1339→328, 1347→336, 1349→338, 1355→344, 1363→352, 1369→358, 1374→363, 1381→370, 1388→377, 1395→384 |
| Root proposal creation and actual authoring transport | 1401→389, 1403→391, 1409→397, 1414→402 |
| Authoring attempt outcome recovery | 1417→405, 1419→407, 1426→414 |

## docs/tools.md

Canonical comparison surfaces include `catalogue/definitions.py`, `runtime/server.py`, actual discovered tool registrations, and Research `governance/ownership.py`.

| Baseline section | Baseline → candidate paragraph starts |
| --- | --- |
| MCP Tool Catalogue | 1→1, 3→3, 7→7, 10→10 |
| Backing Service Packages | 15→49, 17→51, 19→53 |
| Support Tools | 36→21, 38→23 |
| Orchestration Surface | 43→70, 45→72, 50→77 |
| Research Coordinator Evidence Tools | 56→83, 58→85 |
| Data Agent Tools | 66→93, 68→95 |
| Quantitative Methods Tools | 76→151, 78→153, 110→185, 115→190 |
| Knowledge Tool Functional Position | 127→202, 129→204, 132→207 |
| ML Agent Tools | 145→220, 147→222, 152→227 |
| Experiment Design Agent Tools | 156→231, 158→233, 162→237, 166→241, 168→243 |
| Strategy Engineering Tools | 172→247, 174→249, 197→272, 201→276 |
| Quant Research Supervisor Tools | 208→283, 210→285, 230→305 |
| Evaluation Tools | 234→329, 236→331 |
| Adversarial Tools | 240→335, 242→337 |
| Capability Flags And Gates | 247→28, 249→see below, 251→32 |
| Planned Tool Ownership | 268→348, 270→350, 275→355, 277→357, 282→362, 290→370 |
| Remaining Planned MLflow Tool Universe | 293→373, 295→375, 298→378, 311→391 |
| Durable execution boundary | 316→309, 318→see below |
| Deferred Walk-Forward Tool Universe | 326→396, 328→398, 331→401, 339→409, 344→324 |
| Scoped component authoring and public conversation | 349→103, 351→105, 355→109, 370→124, 377→131, 382→136, 386→140, 393→147 |

| Baseline paragraph | Disposition, candidate passage and scope |
| --- | --- |
| 249 | Corrected invocation semantics. See the Capability Flags And Gates passage. Installed tool registration, adapter execution guards (including configured providers and disabled backtests), and caller role/approval are independently checked. Verified against tools/experiments.py and the default-policy/registration tests. |
| 318 | Corrected. Durable execution boundary retains bounded control, idempotency, leases and ambiguous recovery. It distinguishes registered approved-experiment admission from planned walk-forward and training tools. Compare the actual registration and deferred catalogue sections. |

## docs/tutorial.md

Canonical comparison surfaces include real stdio tutorial block, `tests/trader_mcp/runtime/test_server_lifecycle.py`, protocol contracts and the scoped component admission fixture.

| Baseline section | Baseline → candidate paragraph starts |
| --- | --- |
| MCP Tutorial | 1→1, 3→see below |
| 1. Understand what crosses the wire | 7→7, 9→9, 24→24 |
| 2. Configure a local read-only server | 26→26, 28→28, 30→30, 32→32, 39→39, 44→44, 73→73 |
| 3. Discover before calling | 78→78, 80→80 |
| 4. Call and validate | 82→82, 84→84, 86→86, 88→88 |
| 5. Handle unavailable capability | 90→90, 92→see below |
| 6. Compose and extend the boundary | 95→131, 97→133, 102→138 |
| Trace a tool operation | 105→98, 107→100 |
| Follow a component through specialist tools | 113→106, 115→108, 121→114, 129→122, 134→127 |

| Baseline paragraph | Disposition, candidate passage and scope |
| --- | --- |
| 3 | Re-expressed. The opening gives the observable read-only result. The local envelope and same-session SDK walkthrough establish how to obtain and interpret it. |
| 92 | Corrected invocation semantics. See the Handle unavailable capability and concluding Configuration link passage. Installed tool registration, adapter execution guards (including configured providers and disabled backtests), and caller role/approval are independently checked. Verified against tools/experiments.py and the default-policy/registration tests. |

## docs/usage.md

Canonical comparison surfaces include `runtime/server.py`, `runtime/composition.py`, `protocol/authoring.py`, executable role example and scoped authoring tests.

| Baseline section | Baseline → candidate paragraph starts |
| --- | --- |
| MCP Usage Reference | 1→1 |
| Entrypoints | 3→29, 5→31, 10→36, 15→41, 17→43 |
| Server lifecycle | 24→7, 26→9, 30→13, 34→17, 36→see below, 44→27 |
| Adding a tool | 46→109, 48→111, 55→118 |
| Prohibited shortcuts | 58→121, 60→123 |
| Embed a scoped authoring server | 66→50, 68→52, 73→57, 78→62, 81→65, 100→84 |
| Enable source-backed component review | 105→95, 107→97, 115→105 |

| Baseline paragraph | Disposition, candidate passage and scope |
| --- | --- |
| 36 | Corrected invocation semantics. See the Server lifecycle observation table passage. Installed tool registration, adapter execution guards (including configured providers and disabled backtests), and caller role/approval are independently checked. Verified against tools/experiments.py and the default-policy/registration tests. |
