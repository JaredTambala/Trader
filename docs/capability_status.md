# Capability status and history

If you are deciding whether to use a Trader capability, start with three questions. **Implementation** tells you which parts exist. **Qualification** tells you what someone exercised, on which revision and under which conditions. **Availability** tells you how you can reach that behaviour and which permissions or configuration you need. A release can qualify a capability that your server has disabled.

For example, suppose you want to run a parameter search. The controlled release exercised two built-in search providers. To decide whether you can use one today, check which provider the evidence covers, then check your server's execution gate. Follow the [worked parameter optimisation example](product_state.md#check-a-parameter-optimisation-run) from its status row to the release evidence and the current caller's checks. For another capability, start with the [product-state guide](product_state.md#how-to-read-capability-state) and find its row in the [capability matrix](product_state.md#capability-matrix).

## Current behaviour, intended journeys and history

Use [the product vision and operating model](https://app.notion.com/p/432e5fade83181db8348f4d6b556bbb5) when you want to understand the experience Trader is being designed to offer. To find out whether a proposed step is available now, bring that step back to Product State. The repository records behaviour and its evidence. The [development roadmap](https://app.notion.com/p/d1453b7a4da6468babead2a5cda7ef84) records delivery progress and dependencies.

For an older claim, the [historical records](history/README.md) identify earlier designs and audits. The [documentation reconciliation report](documentation_reconciliation.md) explains how pages were assigned to current behaviour, design intent or history. The [superseded documentation inventory](documentation_surface.md) preserves the earlier navigation proposal. When reviewing a change to one of these claims, use the [documentation quality gate](documentation_quality_gate.md) to check it against its source and qualifications.
