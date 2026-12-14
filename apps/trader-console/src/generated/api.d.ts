export interface paths {
    "/api/agent-sessions/{session_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Agent Session
         * @description Return one redacted session workspace to its human owner.
         */
        get: operations["get_agent_session_api_agent_sessions__session_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/agent-sessions/{session_id}/commands": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Agent Session Commands
         * @description Return bounded command history for one authorized session.
         */
        get: operations["list_agent_session_commands_api_agent_sessions__session_id__commands_get"];
        put?: never;
        /**
         * Command Agent Session
         * @description Persist one human interrupt, resume, cancel, or inspect intent.
         */
        post: operations["command_agent_session_api_agent_sessions__session_id__commands_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/agent-sessions/{session_id}/commands/{command_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Agent Session Command
         * @description Return one exact command receipt after rechecking session ownership.
         */
        get: operations["get_agent_session_command_api_agent_sessions__session_id__commands__command_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/authentication": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Authentication
         * @description Check identity without prompting, or challenge and return to Connection.
         *
         *     The explicit sign-in navigation uses the browser's native HTTP Basic dialog.
         *     Its /api/ credential scope covers later same-origin API fetches. Status checks
         *     omit a challenge so merely opening Connection never opens a password dialog.
         */
        get: operations["get_authentication_api_authentication_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/backtests/catalogue": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Backtest Catalogue
         * @description Return the allowlisted strategy and risk profiles.
         */
        get: operations["backtest_catalogue_api_backtests_catalogue_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/backtests/definitions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Backtest Definitions
         * @description List latest immutable revisions in the configured scope.
         */
        get: operations["list_backtest_definitions_api_backtests_definitions_get"];
        put?: never;
        /**
         * Create Backtest Definition
         * @description Preflight and persist the first immutable revision for a definition.
         */
        post: operations["create_backtest_definition_api_backtests_definitions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/backtests/definitions/{definition_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Backtest Definition
         * @description Return the latest or an explicitly pinned immutable definition revision.
         */
        get: operations["get_backtest_definition_api_backtests_definitions__definition_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/backtests/definitions/{definition_id}/revisions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Create Backtest Definition Revision
         * @description Preflight and append one immutable revision to an existing definition.
         */
        post: operations["create_backtest_definition_revision_api_backtests_definitions__definition_id__revisions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/backtests/executions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Backtest Executions
         * @description List durable commands in the configured scope.
         */
        get: operations["list_backtest_executions_api_backtests_executions_get"];
        put?: never;
        /**
         * Submit Backtest Execution
         * @description Submit one idempotent queued command for an immutable definition.
         */
        post: operations["submit_backtest_execution_api_backtests_executions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/backtests/executions/{execution_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Backtest Execution
         * @description Return durable status for one execution command.
         */
        get: operations["get_backtest_execution_api_backtests_executions__execution_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/backtests/implementation-admissions/{admission_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Implementation Admission
         * @description Reopen owner-bound evidence and reject current source or canonical-report drift.
         */
        get: operations["get_implementation_admission_api_backtests_implementation_admissions__admission_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/backtests/maintained-implementations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Maintained Implementations
         * @description Discover exact installed choices and actual findings without creating evidence.
         */
        get: operations["maintained_implementations_api_backtests_maintained_implementations_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/backtests/maintained-implementations/{kind}/{profile_id}/admissions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Admit Maintained Implementation
         * @description Actually register and validate only the inspected server-maintained source version.
         */
        post: operations["admit_maintained_implementation_api_backtests_maintained_implementations__kind___profile_id__admissions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/backtests/preflight": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Backtest Preflight
         * @description Normalize and validate a draft without persisting or queueing it.
         */
        post: operations["backtest_preflight_api_backtests_preflight_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/context": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Context
         * @description Return configured scope, not verified broker identity or trading health.
         */
        get: operations["get_context"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/data-scope-comparisons": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Compare Data Scopes
         * @description Return pairwise evidence and exclusions for selected saved scopes.
         */
        post: operations["compare_data_scopes_api_data_scope_comparisons_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/data-scopes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Saved Data Scopes
         * @description List saved scopes without changing their evidence state.
         */
        get: operations["list_saved_data_scopes_api_data_scopes_get"];
        put?: never;
        /**
         * Create Saved Data Scope
         * @description Persist one exact scope and matching manifest/quality references.
         */
        post: operations["create_saved_data_scope_api_data_scopes_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/data-scopes/{saved_scope_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Saved Data Scope
         * @description Reopen one saved scope with its persisted evidence qualification.
         */
        get: operations["get_saved_data_scope_api_data_scopes__saved_scope_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/data-scopes/{saved_scope_id}/revalidate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Revalidate Saved Data Scope
         * @description Re-read exact producer evidence and persist active/stale/unavailable state.
         */
        post: operations["revalidate_saved_data_scope_api_data_scopes__saved_scope_id__revalidate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/experiments": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Experiments
         * @description Discover experiment groups from published backtest runs.
         */
        get: operations["experiments_api_experiments_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/experiments/{experiment_id}/comparison-views": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Comparison Views
         * @description List saved definitions for one experiment and configured scope.
         */
        get: operations["list_comparison_views_api_experiments__experiment_id__comparison_views_get"];
        put?: never;
        /**
         * Create Comparison View
         * @description Persist a new user-authored comparison definition.
         */
        post: operations["create_comparison_view_api_experiments__experiment_id__comparison_views_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/experiments/{experiment_id}/comparison-views/preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Preview Comparison View
         * @description Evaluate a draft against current evidence without saving it.
         */
        post: operations["preview_comparison_view_api_experiments__experiment_id__comparison_views_preview_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/experiments/{experiment_id}/comparison-views/{view_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Comparison View
         * @description Load one definition and reevaluate its selected evidence now.
         */
        get: operations["get_comparison_view_api_experiments__experiment_id__comparison_views__view_id__get"];
        /**
         * Replace Comparison View
         * @description Replace a definition only when its revision is still current.
         */
        put: operations["replace_comparison_view_api_experiments__experiment_id__comparison_views__view_id__put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/experiments/{experiment_id}/runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Experiment Runs
         * @description List runs and comparison eligibility within one experiment.
         */
        get: operations["experiment_runs_api_experiments__experiment_id__runs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/hypothesis-briefs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Hypothesis Briefs
         * @description List the authenticated owner's latest revisions in the configured scope.
         */
        get: operations["list_hypothesis_briefs_api_hypothesis_briefs_get"];
        put?: never;
        /**
         * Create Hypothesis Brief
         * @description Create or append one immutable revision; exact retries return the original.
         */
        post: operations["create_hypothesis_brief_api_hypothesis_briefs_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/hypothesis-briefs/{brief_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Hypothesis Brief
         * @description Reopen one exact immutable revision or the latest owner-visible revision.
         */
        get: operations["get_hypothesis_brief_api_hypothesis_briefs__brief_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/library/components": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Components
         * @description Search and filter a stable page of all owner-visible semantic versions.
         */
        get: operations["list_components_api_library_components_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/library/components/formal-reports/{artifact_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Formal Report
         * @description Reopen the cited formal report and the exact definition recorded by its validator.
         */
        get: operations["formal_report_api_library_components_formal_reports__artifact_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/library/components/{definition_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Component
         * @description Reopen an exact canonical definition with independent check and decision facts.
         */
        get: operations["get_component_api_library_components__definition_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/library/components/{definition_id}/adoptions/{receipt_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Adoption
         * @description Reopen the exact human adoption used to prepare a study handoff.
         */
        get: operations["get_adoption_api_library_components__definition_id__adoptions__receipt_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/library/components/{definition_id}/evidence/{artifact_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Component Evidence
         * @description Page complete expected or actual case results tied to one exact meaning.
         */
        get: operations["component_evidence_api_library_components__definition_id__evidence__artifact_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/library/components/{definition_id}/history": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Component History
         * @description Page every immutable version in the selected definition's predecessor lineage.
         */
        get: operations["component_history_api_library_components__definition_id__history_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/library/components/{definition_id}/sources": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Component Sources
         * @description Read the recorded origins and citations for this exact revision.
         */
        get: operations["component_sources_api_library_components__definition_id__sources_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/library/components/{definition_id}/sources/{citation_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Component Passage
         * @description Recheck permission and open one exact passage without accepting browser file paths.
         */
        get: operations["component_passage_api_library_components__definition_id__sources__citation_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/library/components/{definition_id}/sources/{citation_id}/document": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Component Document
         * @description Open a whole authorised textbook for local reading, without caching or executing its contents.
         */
        get: operations["component_document_api_library_components__definition_id__sources__citation_id__document_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/market-data/bars": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Market Data Bars
         * @description Return bounded OHLCV observations ordered from earliest to latest.
         */
        get: operations["market_data_bars_api_market_data_bars_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/market-data/datasets": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Market Datasets
         * @description List available symbol/timeframe/source market-data slices.
         */
        get: operations["market_datasets_api_market_data_datasets_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/market-data/evidence": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Market Data Evidence
         * @description Return qualified Data evidence for one exact bounded scope.
         */
        get: operations["market_data_evidence_api_market_data_evidence_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/market-data/qualifications": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Data Qualification Jobs
         * @description Recover bounded current-owner command history without revalidating stored source bars.
         */
        get: operations["list_data_qualification_jobs_api_market_data_qualifications_get"];
        put?: never;
        /**
         * Qualify Existing Data
         * @description Durably admit an exact stored selection for the separate qualification worker.
         */
        post: operations["qualify_existing_data_api_market_data_qualifications_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/market-data/qualifications/{qualification_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Data Qualification
         * @description Reopen actual owner-bound evidence and report content or source drift explicitly.
         */
        get: operations["get_data_qualification_api_market_data_qualifications__qualification_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/market-data/qualifications/{qualification_id}/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Data Qualification Status
         * @description Poll persisted progress and retained completion, without claiming fresh source validity.
         */
        get: operations["get_data_qualification_status_api_market_data_qualifications__qualification_id__status_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/market-data/snapshots": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Frozen Equity Snapshots
         * @description Return source-aware capture metadata without transferring selected bars.
         */
        get: operations["list_frozen_equity_snapshots_api_market_data_snapshots_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/named-experiments": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Named Experiments
         * @description List a bounded owner-filtered page.
         */
        get: operations["list_named_experiments_api_named_experiments_get"];
        put?: never;
        /**
         * Create Named Experiment
         * @description Create one owner-bound identity or return its exact creation replay.
         */
        post: operations["create_named_experiment_api_named_experiments_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/named-experiments/{experiment_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Named Experiment
         * @description Reopen only the authenticated owner's metadata.
         */
        get: operations["get_named_experiment_api_named_experiments__experiment_id__get"];
        /**
         * Edit Named Experiment
         * @description Replace name/question with optimistic revision conflict detection.
         */
        put: operations["edit_named_experiment_api_named_experiments__experiment_id__put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/named-experiments/{experiment_id}/executions/{execution_id}/observations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Execution Observations
         * @description Reopen exact command notes even when a failed execution has no published producer run.
         */
        get: operations["execution_observations_api_named_experiments__experiment_id__executions__execution_id__observations_get"];
        put?: never;
        /**
         * Create Execution Observation
         * @description Record a human observation while requiring exact displayed command/run membership.
         */
        post: operations["create_execution_observation_api_named_experiments__experiment_id__executions__execution_id__observations_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/paper/commands": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Paper Operator Commands
         * @description Return bounded command audit history for the authorized operator.
         */
        get: operations["list_paper_operator_commands_api_paper_commands_get"];
        put?: never;
        /**
         * Submit Paper Operator Command
         * @description Validate and queue one human-authorized paper-runtime command.
         */
        post: operations["submit_paper_operator_command_api_paper_commands_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/paper/commands/{command_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Paper Operator Command
         * @description Return one durable command receipt for operator polling.
         */
        get: operations["get_paper_operator_command_api_paper_commands__command_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/paper/runtime": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Paper Runtime
         * @description Return read-only paper operational evidence with explicit qualifiers.
         */
        get: operations["paper_runtime_api_paper_runtime_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/protocol-proposals/{proposal_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Protocol Review
         * @description Read one exact owner proposal without expanding protected artifact payloads.
         */
        get: operations["get_protocol_review_api_protocol_proposals__proposal_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/protocol-proposals/{proposal_id}/decisions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Decide Protocol
         * @description Retain an explicit approve, deny or revision request; never start execution.
         */
        post: operations["decide_protocol_api_protocol_proposals__proposal_id__decisions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/research/components": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Create Component
         * @description Retain an original canonical definition and operational root without accepting it.
         */
        post: operations["create_component_api_research_components_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/research/components/open": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Open Component
         * @description Open an existing exact root, retaining its current selection on retry.
         */
        post: operations["open_component_api_research_components_open_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/research/components/{working_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Read Component
         * @description Reopen owned current state without mutation or growing history payloads.
         */
        get: operations["read_component_api_research_components__working_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/research/components/{working_id}/attempts": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Component Attempts
         * @description Read original reservations with their actual pending, failed or ambiguous outcomes.
         */
        get: operations["component_attempts_api_research_components__working_id__attempts_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/research/components/{working_id}/decisions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Decide Component
         * @description Record separate human meaning acceptance, work authorization or exact checked adoption.
         */
        post: operations["decide_component_api_research_components__working_id__decisions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/research/components/{working_id}/formal-checks": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Check Component
         * @description Retain actual independent semantic checks, including blocked outcomes.
         */
        post: operations["check_component_api_research_components__working_id__formal_checks_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/research/components/{working_id}/receipts": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Component Receipts
         * @description Read one bounded page of immutable human decision receipts.
         */
        get: operations["component_receipts_api_research_components__working_id__receipts_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/research/components/{working_id}/revisions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Revise Component
         * @description Commit a manual successor and exact working-selection receipt together.
         */
        post: operations["revise_component_api_research_components__working_id__revisions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/research/conversations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Start Conversation
         * @description Persist an idea and an idempotent receipt without claiming model execution.
         */
        post: operations["start_conversation_api_research_conversations_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/research/conversations/{conversation_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Read Conversation
         * @description Read the actual current revision and bounded selected context.
         */
        get: operations["read_conversation_api_research_conversations__conversation_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/research/conversations/{conversation_id}/signal-draft": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Signal Draft
         * @description Open, preview, check or freeze the two editor files for one exact owned revision.
         */
        post: operations["signal_draft_api_research_conversations__conversation_id__signal_draft_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/research/conversations/{conversation_id}/turns": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Conversation History
         * @description Page deliberate public dialogue and actual dispatch state, never a provider transcript.
         */
        get: operations["conversation_history_api_research_conversations__conversation_id__turns_get"];
        put?: never;
        /**
         * Submit Turn
         * @description Record an exact public intent, question answer or stop request.
         */
        post: operations["submit_turn_api_research_conversations__conversation_id__turns_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/research/source-attachments": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Source Attachment History
         * @description Find a bounded page of the owner's attachments and their current state.
         */
        get: operations["source_attachment_history_api_research_source_attachments_get"];
        put?: never;
        /**
         * Submit Source Attachment
         * @description Save original bytes and queue one exact research edition.
         */
        post: operations["submit_source_attachment_api_research_source_attachments_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/research/source-attachments/readiness": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Source Import Readiness
         * @description Report local storage and embedding configuration for an authenticated human.
         */
        get: operations["source_import_readiness_api_research_source_attachments_readiness_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/research/source-attachments/{attachment_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Source Attachment Status
         * @description Read one owned edition and any page-level extraction evidence.
         */
        get: operations["source_attachment_status_api_research_source_attachments__attachment_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/research/source-attachments/{attachment_id}/document": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Source Attachment Document
         * @description Read the exact uploaded PDF under the same owner and scope as its receipt.
         */
        get: operations["source_attachment_document_api_research_source_attachments__attachment_id__document_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/research/source-attachments/{attachment_id}/retry": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Retry Source Attachment
         * @description Ask the worker to recover the same bytes and operation identity.
         */
        post: operations["retry_source_attachment_api_research_source_attachments__attachment_id__retry_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Run Detail
         * @description Return a backtest run and its published evidence sections.
         */
        get: operations["run_detail_api_runs__run_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}/chart": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Run Chart
         * @description Reduce the entire run or an inclusive UTC range to bounded original points.
         */
        get: operations["run_chart_api_runs__run_id__chart_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}/comparison-evidence": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Comparison Evidence
         * @description Return the published sections required for one run's comparison review.
         */
        get: operations["comparison_evidence_api_runs__run_id__comparison_evidence_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}/decision-basis": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Decision Basis
         * @description Return verified references without writing a decision or launching execution.
         */
        get: operations["get_decision_basis_api_runs__run_id__decision_basis_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}/next-decisions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Next Research Decisions
         * @description List the latest decision revision for each decision stream on a run.
         */
        get: operations["list_next_research_decisions_api_runs__run_id__next_decisions_get"];
        put?: never;
        /**
         * Record Next Research Decision
         * @description Record one human-owned reject, refine, or continue decision.
         */
        post: operations["record_next_research_decision_api_runs__run_id__next_decisions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}/next-decisions/{decision_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Next Research Decision
         * @description Read the latest or one exact immutable decision revision.
         */
        get: operations["get_next_research_decision_api_runs__run_id__next_decisions__decision_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}/observations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Run Observations
         * @description Resolve the exact owner-bound command for a producer run; historical reads confer no note ownership.
         */
        get: operations["run_observations_api_runs__run_id__observations_get"];
        put?: never;
        /**
         * Create Run Observation
         * @description Append ordinary prose to the command's retained run identity without scientific claims.
         */
        post: operations["create_run_observation_api_runs__run_id__observations_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}/risk-decisions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Risk Decisions
         * @description Return a bounded, filterable manager decision trace for one run.
         */
        get: operations["risk_decisions_api_runs__run_id__risk_decisions_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/runs/{run_id}/trades": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Run Trades
         * @description Return exact fills with stable producer ordering and complete page totals.
         */
        get: operations["run_trades_api_runs__run_id__trades_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/strategy-candidates": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Create Candidate
         * @description Create an inspectable candidate from a reviewed comparison without executing it.
         */
        post: operations["create_candidate_api_strategy_candidates_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/strategy-candidates/comparisons": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Compare Candidate
         * @description Retain bounded compatibility evidence for the exact human-selected inputs.
         */
        post: operations["compare_candidate_api_strategy_candidates_comparisons_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/strategy-candidates/comparisons/{comparison_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Candidate Comparison
         * @description Reopen one retained comparison and refuse stale or substituted evidence.
         */
        get: operations["get_candidate_comparison_api_strategy_candidates_comparisons__comparison_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/strategy-candidates/implementations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Candidate Implementations
         * @description Discover exact admitted choices; excluded versions remain explicit and unselectable.
         */
        get: operations["get_candidate_implementations_api_strategy_candidates_implementations_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/strategy-candidates/{candidate_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Strategy Candidate
         * @description Inspect one exact candidate; missing or altered lineage never grants authority.
         */
        get: operations["get_strategy_candidate_api_strategy_candidates__candidate_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/strategy-candidates/{candidate_id}/executions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Submit Candidate Execution
         * @description Admit one exact approved proposal; retries retain the canonical job identity.
         */
        post: operations["submit_candidate_execution_api_strategy_candidates__candidate_id__executions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/strategy-candidates/{candidate_id}/executions/{job_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Candidate Execution
         * @description Read the existing canonical lifecycle without admitting another job.
         */
        get: operations["get_candidate_execution_api_strategy_candidates__candidate_id__executions__job_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/strategy-candidates/{candidate_id}/protocol-proposals": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Create Human Protocol Proposal
         * @description Create only an unapproved exploratory protocol from exact accepted candidate evidence.
         */
        post: operations["create_human_protocol_proposal_api_strategy_candidates__candidate_id__protocol_proposals_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/health/live": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Liveness
         * @description Translate the service's process-liveness contract to HTTP.
         */
        get: operations["liveness_health_live_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/health/ready": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Readiness
         * @description Translate the service's database readiness to HTTP.
         */
        get: operations["readiness_health_ready_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/health/workflows": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Workflows
         * @description Read capability prerequisites without granting execution or broker authority.
         */
        get: operations["workflows_health_workflows_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /**
         * AgentSessionBudgetLimits
         * @description Human-readable hard ceilings for one agent session.
         */
        AgentSessionBudgetLimits: {
            /** Concurrency Limit */
            concurrency_limit: number;
            /** Max Duration Seconds */
            max_duration_seconds: number;
            /** Max Model Calls */
            max_model_calls: number;
            /** Max Mutations */
            max_mutations: number;
            /** Max Revisions */
            max_revisions: number;
            /** Max Tokens */
            max_tokens: number;
            /** Max Tool Calls */
            max_tool_calls: number;
        };
        /**
         * AgentSessionBudgetUsage
         * @description Cumulative public resource counters at an accepted transition.
         */
        AgentSessionBudgetUsage: {
            /** Duration Ms */
            duration_ms: number;
            /** Model Calls */
            model_calls: number;
            /** Mutations */
            mutations: number;
            /** Revisions */
            revisions: number;
            /** Tokens */
            tokens: number;
            /** Tool Calls */
            tool_calls: number;
        };
        /**
         * AgentSessionCommandRecord
         * @description Durable audit receipt for one human-owned agent command intent.
         */
        AgentSessionCommandRecord: {
            /** Approved */
            approved?: boolean | null;
            /**
             * Attempt
             * @default 0
             */
            attempt: number;
            /**
             * Command
             * @enum {string}
             */
            command: "inspect" | "interrupt" | "resume" | "cancel";
            /** Command Id */
            command_id: string;
            /** Completed At */
            completed_at?: string | null;
            /** Heartbeat At */
            heartbeat_at?: string | null;
            /** Idempotency Key */
            idempotency_key: string;
            /** Lease Expires At */
            lease_expires_at?: string | null;
            /** Operator Answer */
            operator_answer?: string | null;
            /** Outcome Code */
            outcome_code?: string | null;
            /** Outcome Message */
            outcome_message?: string | null;
            /** Reason */
            reason?: string | null;
            /**
             * Requested At
             * Format: date-time
             */
            requested_at: string;
            /** Requested By */
            requested_by: string;
            /** Result Request Id */
            result_request_id?: string | null;
            /** Session Id */
            session_id: string;
            /** Started At */
            started_at?: string | null;
            /**
             * Status
             * @enum {string}
             */
            status: "requested" | "accepted" | "completed" | "rejected" | "ambiguous";
            /** Worker Id */
            worker_id?: string | null;
        };
        /**
         * AgentSessionCommandRequest
         * @description Human command intent forwarded to the agent runtime boundary.
         */
        AgentSessionCommandRequest: {
            /** Approved */
            approved?: boolean | null;
            /**
             * Command
             * @enum {string}
             */
            command: "inspect" | "interrupt" | "resume" | "cancel";
            /** Idempotency Key */
            idempotency_key: string;
            /** Operator Answer */
            operator_answer?: string | null;
            /** Reason */
            reason?: string | null;
            /** Result Request Id */
            result_request_id?: string | null;
        };
        /**
         * AgentSessionCommandsResponse
         * @description Bounded command history for one agent session.
         */
        AgentSessionCommandsResponse: {
            /** Items */
            items: components["schemas"]["AgentSessionCommandRecord"][];
            page: components["schemas"]["PageInfo"];
        };
        /**
         * AgentSessionDelegation
         * @description Bounded specialist progress visible to the human operator.
         */
        AgentSessionDelegation: {
            /** Attempt Id */
            attempt_id?: string | null;
            /**
             * Blockers
             * @default []
             */
            blockers: string[];
            /** Branch Id */
            branch_id: string;
            /** Delegation Id */
            delegation_id?: string | null;
            /**
             * Evidence Refs
             * @default []
             */
            evidence_refs: components["schemas"]["AgentSessionEvidenceReference"][];
            handoff?: components["schemas"]["AgentSessionHandoff"] | null;
            /**
             * Next Actions
             * @default []
             */
            next_actions: string[];
            /**
             * Role
             * @enum {string}
             */
            role: "data_research" | "strategy_engineering" | "research_coordinator";
            /** Sequence */
            sequence: number;
            /**
             * Specialist Status
             * @default running
             * @enum {string}
             */
            specialist_status: "running" | "complete" | "partial" | "failed" | "blocked" | "stale" | "unavailable";
            /**
             * Status
             * @enum {string}
             */
            status: "active" | "ready" | "running" | "accepted" | "awaiting_operator" | "blocked" | "cancelled" | "failed" | "terminal" | "completed";
            /** Summary */
            summary: string;
        };
        /**
         * AgentSessionEvent
         * @description Public, redacted lifecycle event reconstructed from an accepted receipt.
         */
        AgentSessionEvent: {
            /** Attempt Id */
            attempt_id?: string | null;
            /**
             * Blockers
             * @default []
             */
            blockers: string[];
            /** Branch Id */
            branch_id: string;
            budget_used: components["schemas"]["AgentSessionBudgetUsage"];
            /** Delegation Id */
            delegation_id?: string | null;
            /** Event Id */
            event_id: string;
            /** Event Type */
            event_type: string;
            /**
             * Evidence Refs
             * @default []
             */
            evidence_refs: components["schemas"]["AgentSessionEvidenceReference"][];
            /**
             * Next Actions
             * @default []
             */
            next_actions: string[];
            /** Recorded At */
            recorded_at?: string | null;
            /** Sequence */
            sequence: number;
            /** Session Id */
            session_id: string;
            /**
             * Status
             * @enum {string}
             */
            status: "active" | "ready" | "running" | "accepted" | "awaiting_operator" | "blocked" | "cancelled" | "failed" | "terminal" | "completed";
            /** Summary */
            summary: string;
        };
        /**
         * AgentSessionEvidenceReference
         * @description Exact public identity of an artifact cited by an agent session.
         */
        AgentSessionEvidenceReference: {
            /** Artifact Id */
            artifact_id: string;
            /** Artifact Type */
            artifact_type: string;
            /** Domain Owner */
            domain_owner: string;
            /** Payload Sha256 */
            payload_sha256?: string | null;
            /** Producer Status */
            producer_status?: string | null;
            /** Revision */
            revision?: number | null;
            /** Source Hash */
            source_hash?: string | null;
            /**
             * Status
             * @default available
             * @enum {string}
             */
            status: "available" | "stale" | "missing" | "unavailable" | "incompatible";
            /** Uri */
            uri: string;
        };
        /**
         * AgentSessionHandoff
         * @description Typed specialist handoff state visible to a human reviewer.
         */
        AgentSessionHandoff: {
            /**
             * Artifact Refs
             * @default []
             */
            artifact_refs: components["schemas"]["AgentSessionEvidenceReference"][];
            /** Attempt Id */
            attempt_id: string;
            /**
             * Blockers
             * @default []
             */
            blockers: string[];
            /** Branch Id */
            branch_id: string;
            /** Construction Mode */
            construction_mode?: ("reused" | "adapted" | "authored" | "failed_admission") | null;
            /** Delegation Id */
            delegation_id: string;
            /** Digest */
            digest?: string | null;
            /** Owner */
            owner: string;
            /**
             * Status
             * @enum {string}
             */
            status: "running" | "complete" | "partial" | "failed" | "blocked" | "stale" | "unavailable";
        };
        /**
         * AgentSessionInterrupt
         * @description Operator-facing interrupt state without a model prompt or transcript.
         */
        AgentSessionInterrupt: {
            /** Kind */
            kind: string;
            /** Question */
            question: string;
            /** Requested Action */
            requested_action: string;
            /**
             * Result Request Ids
             * @default []
             */
            result_request_ids: string[];
        };
        /**
         * AgentSessionProjection
         * @description Complete redacted read model for one human-owned agent session.
         *
         *     This contract intentionally carries summaries and exact references only. It
         *     has no field for prompts, completions, hidden reasoning, raw tool payloads,
         *     credentials, source code, or arbitrary model metadata.
         */
        AgentSessionProjection: {
            /** Agenda Summary */
            agenda_summary?: string | null;
            /** Agent Program Ids */
            agent_program_ids: string[];
            /** Available Commands */
            available_commands: ("inspect" | "interrupt" | "resume" | "cancel")[];
            budget_limits: components["schemas"]["AgentSessionBudgetLimits"];
            budget_used: components["schemas"]["AgentSessionBudgetUsage"];
            /** Checkpoint Sequence */
            checkpoint_sequence?: number | null;
            /**
             * Command Ids
             * @default []
             */
            command_ids: string[];
            /**
             * Delegations
             * @default []
             */
            delegations: components["schemas"]["AgentSessionDelegation"][];
            /**
             * Events
             * @default []
             */
            events: components["schemas"]["AgentSessionEvent"][];
            /**
             * Evidence Refs
             * @default []
             */
            evidence_refs: components["schemas"]["AgentSessionEvidenceReference"][];
            /** Model Profile Id */
            model_profile_id: string;
            /** Objective */
            objective: string;
            /** Operator Id */
            operator_id: string;
            pending_interrupt?: components["schemas"]["AgentSessionInterrupt"] | null;
            /** Scope Summary */
            scope_summary?: {
                [key: string]: unknown;
            };
            /** Session Digest */
            session_digest: string;
            /** Session Id */
            session_id: string;
            /**
             * Status
             * @enum {string}
             */
            status: "active" | "ready" | "running" | "accepted" | "awaiting_operator" | "blocked" | "cancelled" | "failed" | "terminal" | "completed";
            /** Success Definition */
            success_definition: string;
            terminal_decision?: components["schemas"]["AgentSessionTerminalDecision"] | null;
            /** Tool Catalog Id */
            tool_catalog_id: string;
        };
        /**
         * AgentSessionTerminalDecision
         * @description Terminal public decision summary and exact evidence lineage.
         */
        AgentSessionTerminalDecision: {
            /** Action */
            action: string;
            /**
             * Blockers
             * @default []
             */
            blockers: string[];
            /** Branch Id */
            branch_id: string;
            /**
             * Evidence Refs
             * @default []
             */
            evidence_refs: components["schemas"]["AgentSessionEvidenceReference"][];
            /** Sequence */
            sequence: number;
            /**
             * Status
             * @enum {string}
             */
            status: "active" | "ready" | "running" | "accepted" | "awaiting_operator" | "blocked" | "cancelled" | "failed" | "terminal" | "completed";
            /** Summary */
            summary: string;
        };
        /**
         * ApiError
         * @description Stable error envelope for resource failures.
         */
        ApiError: {
            /** Code */
            code: string;
            /** Message */
            message: string;
        };
        /** ArtifactReference */
        ArtifactReference: {
            /** Artifact Type */
            artifact_type: string;
            /** Metadata */
            metadata?: {
                [key: string]: unknown;
            };
            /** Path */
            path?: string | null;
            /** Uri */
            uri?: string | null;
        };
        /**
         * AttemptStatus
         * @description Observed attempt lifecycle, including an unresolved recovery outcome.
         * @enum {string}
         */
        AttemptStatus: "reserved" | "running" | "succeeded" | "failed" | "cancelled" | "ambiguous";
        /**
         * AuthenticationStatus
         * @description Public credential-check result with no password or connection information.
         */
        AuthenticationStatus: {
            /** Authenticated */
            authenticated: boolean;
            /** Principal Id */
            principal_id?: string | null;
            /** Scope Id */
            scope_id?: string | null;
        };
        /**
         * AuthoringBudget
         * @description Human-approved attempt count and aggregate deadline per attempt.
         *
         *     Attributes:
         *         max_attempts: Total reservations permitted by this one authorization.
         *         max_wall_time_seconds: Aggregate deadline across an attempt's workers;
         *             Experiments also enforces its existing per-worker ExecutionLimits.
         */
        AuthoringBudget: {
            /** Max Attempts */
            max_attempts: number;
            /** Max Wall Time Seconds */
            max_wall_time_seconds: number;
        };
        /**
         * AuthoringReservation
         * @description Budget consumed before a possible worker effect, with exact recovery identity.
         *
         *     Reserved or ambiguous outcomes never confer permission to relaunch on retry.
         *     Terminal implementation/report references describe actual independent checks.
         */
        AuthoringReservation: {
            /** Actor */
            actor: string;
            /** Authorization Receipt Id */
            authorization_receipt_id: string;
            /** Command Digest */
            command_digest: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            implementation_ref?: {
                [key: string]: unknown;
            } | null;
            /** Operation Key */
            operation_key: string;
            pins: components["schemas"]["ComponentPins"];
            /** Reason */
            reason?: string | null;
            report_ref?: {
                [key: string]: unknown;
            } | null;
            /** Request Digest */
            request_digest: string;
            /** Requested By */
            requested_by: string;
            /** Reservation Id */
            reservation_id: string;
            /** Revision */
            revision: number;
            /** Scope Id */
            scope_id: string;
            /**
             * Status
             * @default reserved
             * @enum {string}
             */
            status: "reserved" | "completed" | "failed" | "ambiguous";
            /** Timeout Seconds */
            timeout_seconds: number;
            /** Working Id */
            working_id: string;
        };
        /**
         * BacktestAssumptions
         * @description Bounded execution and missing-data assumptions for preflight.
         */
        BacktestAssumptions: {
            /**
             * Allow Latest Prior Bar
             * @default true
             */
            allow_latest_prior_bar: boolean;
            /**
             * Allow Price Carry Forward
             * @default true
             */
            allow_price_carry_forward: boolean;
            /**
             * Fee Bps
             * @default 0
             */
            fee_bps: number;
            /**
             * Fee Fixed Per Order
             * @default 0
             */
            fee_fixed_per_order: number;
            /**
             * Fee Minimum
             * @default 0
             */
            fee_minimum: number;
            /**
             * Fill Model
             * @default full_fill
             * @constant
             */
            fill_model: "full_fill";
            /**
             * Latency Ms
             * @default 0
             * @constant
             */
            latency_ms: 0;
            /**
             * Slippage Bps
             * @default 0
             */
            slippage_bps: number;
        };
        /**
         * BacktestCatalogueResponse
         * @description Versioned allowlisted strategy and risk catalogue.
         */
        BacktestCatalogueResponse: {
            /** Catalogue Version */
            catalogue_version: string;
            /** Risk Profiles */
            risk_profiles: components["schemas"]["CatalogueProfile"][];
            /** Strategy Profiles */
            strategy_profiles: components["schemas"]["CatalogueProfile"][];
        };
        /**
         * BacktestCoverageCheck
         * @description Read-only data coverage evidence returned by preflight.
         */
        BacktestCoverageCheck: {
            /**
             * Asset Class
             * @constant
             */
            asset_class: "stock";
            /** Available */
            available: boolean;
            /**
             * Bar Count
             * @default 0
             */
            bar_count: number;
            /** First Ts */
            first_ts?: string | null;
            /** Last Ts */
            last_ts?: string | null;
            /**
             * Requested End
             * Format: date-time
             */
            requested_end: string;
            /**
             * Required Start
             * Format: date-time
             */
            required_start: string;
            /** Symbol */
            symbol: string;
            /** Timeframe */
            timeframe: string;
            /** Warmup Bars */
            warmup_bars: number;
            /** Warmup Satisfied */
            warmup_satisfied: boolean;
        };
        /**
         * BacktestDataScopeHandoff
         * @description Exact saved Data evidence handed into backtest authoring.
         *
         *     The handoff repeats the immutable scope identity and evidence references so
         *     a preflight can detect a stale client or a changed selection.  The server
         *     resolves ``saved_scope_id`` and never widens the selection to a new
         *     catalogue or aggregate coverage query.
         */
        "BacktestDataScopeHandoff-Input": {
            /**
             * Asset Class
             * @constant
             */
            asset_class: "stock";
            /**
             * End
             * Format: date-time
             */
            end: string;
            /** Evidence Reason */
            evidence_reason?: string | null;
            evidence_status: components["schemas"]["DataScopeEvidenceStatus"];
            /** Fingerprint */
            fingerprint: string;
            /** Interval */
            interval: string;
            /** Manifest Artifact Id */
            manifest_artifact_id: string;
            /** Quality Artifact Id */
            quality_artifact_id: string;
            /**
             * Saved Scope Id
             * Format: uuid
             */
            saved_scope_id: string;
            source_policy: components["schemas"]["DataScopeSourcePolicy"];
            /**
             * Start
             * Format: date-time
             */
            start: string;
            /** Symbols */
            symbols: string[];
            /** Timeframe */
            timeframe: string;
            /** Universe */
            universe?: string | null;
        };
        /**
         * BacktestDataScopeHandoff
         * @description Exact saved Data evidence handed into backtest authoring.
         *
         *     The handoff repeats the immutable scope identity and evidence references so
         *     a preflight can detect a stale client or a changed selection.  The server
         *     resolves ``saved_scope_id`` and never widens the selection to a new
         *     catalogue or aggregate coverage query.
         */
        "BacktestDataScopeHandoff-Output": {
            /**
             * Asset Class
             * @constant
             */
            asset_class: "stock";
            /**
             * End
             * Format: date-time
             */
            end: string;
            /** Evidence Reason */
            evidence_reason?: string | null;
            evidence_status: components["schemas"]["DataScopeEvidenceStatus"];
            /** Fingerprint */
            fingerprint: string;
            /** Interval */
            interval: string;
            /** Manifest Artifact Id */
            manifest_artifact_id: string;
            /** Quality Artifact Id */
            quality_artifact_id: string;
            /**
             * Saved Scope Id
             * Format: uuid
             */
            saved_scope_id: string;
            source_policy: components["schemas"]["DataScopeSourcePolicy"];
            /**
             * Start
             * Format: date-time
             */
            start: string;
            /** Symbols */
            symbols: string[];
            /** Timeframe */
            timeframe: string;
            /** Universe */
            universe?: string | null;
        };
        /**
         * BacktestDefinition
         * @description Normalized, content-addressed input to one future backtest execution.
         */
        BacktestDefinition: {
            /**
             * Asset Class
             * @constant
             */
            asset_class: "stock";
            assumptions?: components["schemas"]["BacktestAssumptions"];
            /**
             * Benchmark Id
             * @default buy_hold
             * @enum {string}
             */
            benchmark_id: "buy_hold" | "none";
            data_scope: components["schemas"]["BacktestDataScopeHandoff-Output"];
            /** Display Name */
            display_name: string;
            /**
             * End
             * Format: date-time
             */
            end: string;
            /** Initial Cash */
            initial_cash: number;
            /**
             * Initial Positions
             * @default []
             */
            initial_positions: components["schemas"]["InitialPositionInput"][];
            resource_limits?: components["schemas"]["BacktestResourceLimits"];
            /** Risk Catalogue Version */
            risk_catalogue_version: string;
            risk_implementation_lineage: components["schemas"]["ImplementationLineage"];
            /** Risk Parameters */
            risk_parameters?: {
                [key: string]: unknown;
            };
            /** Risk Profile Id */
            risk_profile_id: string;
            /**
             * Start
             * Format: date-time
             */
            start: string;
            /** Strategy Catalogue Version */
            strategy_catalogue_version: string;
            strategy_implementation_lineage: components["schemas"]["ImplementationLineage"];
            /** Strategy Parameters */
            strategy_parameters?: {
                [key: string]: unknown;
            };
            /** Strategy Profile Id */
            strategy_profile_id: string;
            /** Symbols */
            symbols: string[];
            /** Timeframe */
            timeframe: string;
        };
        /**
         * BacktestDefinitionRevision
         * @description Immutable Console-owned definition revision returned after persistence.
         */
        BacktestDefinitionRevision: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            definition: components["schemas"]["BacktestDefinition"];
            /** Definition Id */
            definition_id: string;
            /**
             * Definition Version
             * @default 1
             * @constant
             */
            definition_version: 1;
            /** Fingerprint */
            fingerprint: string;
            /** Revision */
            revision: number;
            /** Scope Id */
            scope_id: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * BacktestDefinitionsResponse
         * @description Bounded page of the latest immutable revision for each definition.
         */
        BacktestDefinitionsResponse: {
            /** Items */
            items: components["schemas"]["BacktestDefinitionRevision"][];
            page: components["schemas"]["PageInfo"];
        };
        /**
         * BacktestExecutionRecord
         * @description Durable execution command state linked to one immutable definition.
         */
        BacktestExecutionRecord: {
            /** Attempt */
            attempt: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Definition Fingerprint */
            definition_fingerprint: string;
            /** Definition Id */
            definition_id: string;
            /** Definition Revision */
            definition_revision: number;
            /** Execution Id */
            execution_id: string;
            /** Experiment Id */
            experiment_id?: string | null;
            /** Finished At */
            finished_at?: string | null;
            /** Heartbeat At */
            heartbeat_at?: string | null;
            /** Idempotency Key */
            idempotency_key: string;
            /** Last Decision At */
            last_decision_at?: string | null;
            /** Lease Expires At */
            lease_expires_at?: string | null;
            /** Processed Cycles */
            processed_cycles: number;
            /** Run Id */
            run_id?: string | null;
            /** Scope Id */
            scope_id: string;
            /** Source Execution Id */
            source_execution_id?: string | null;
            /** Started At */
            started_at?: string | null;
            /**
             * Status
             * @enum {string}
             */
            status: "queued" | "running" | "completed" | "partial" | "failed" | "reconciliation_required";
            /** Terminal Error Code */
            terminal_error_code?: string | null;
            /** Terminal Error Message */
            terminal_error_message?: string | null;
            /** Total Cycles */
            total_cycles?: number | null;
            /**
             * Warning Summary
             * @default []
             */
            warning_summary: string[];
            /** Worker Id */
            worker_id?: string | null;
        };
        /**
         * BacktestExecutionSubmit
         * @description Idempotent request to enqueue one persisted definition revision.
         */
        BacktestExecutionSubmit: {
            /**
             * Definition Id
             * Format: uuid
             */
            definition_id: string;
            /** Definition Revision */
            definition_revision?: number | null;
            /** Experiment Id */
            experiment_id?: string | null;
            /** Idempotency Key */
            idempotency_key: string;
            /** Source Execution Id */
            source_execution_id?: string | null;
        };
        /**
         * BacktestExecutionsResponse
         * @description Bounded page of durable execution command records.
         */
        BacktestExecutionsResponse: {
            /** Items */
            items: components["schemas"]["BacktestExecutionRecord"][];
            page: components["schemas"]["PageInfo"];
        };
        /**
         * BacktestPreflightRequest
         * @description User-authored draft validated before persistence or execution.
         */
        BacktestPreflightRequest: {
            /** Asset Class */
            asset_class: string;
            assumptions?: components["schemas"]["BacktestAssumptions"];
            /**
             * Benchmark Id
             * @default buy_hold
             * @enum {string}
             */
            benchmark_id: "buy_hold" | "none";
            data_scope: components["schemas"]["BacktestDataScopeHandoff-Input"];
            /**
             * Display Name
             * @default Untitled backtest
             */
            display_name: string;
            /**
             * End
             * Format: date-time
             */
            end: string;
            /**
             * Initial Cash
             * @default 100000
             */
            initial_cash: number;
            /**
             * Initial Positions
             * @default []
             */
            initial_positions: components["schemas"]["InitialPositionInput"][];
            resource_limits?: components["schemas"]["BacktestResourceLimits"];
            /** Risk Catalogue Version */
            risk_catalogue_version?: string | null;
            risk_implementation_lineage?: components["schemas"]["ImplementationLineage"] | null;
            /** Risk Parameters */
            risk_parameters?: {
                [key: string]: unknown;
            };
            /**
             * Risk Profile Id
             * @default noop
             */
            risk_profile_id: string;
            /**
             * Start
             * Format: date-time
             */
            start: string;
            /** Strategy Catalogue Version */
            strategy_catalogue_version?: string | null;
            strategy_implementation_lineage?: components["schemas"]["ImplementationLineage"] | null;
            /** Strategy Parameters */
            strategy_parameters?: {
                [key: string]: unknown;
            };
            /** Strategy Profile Id */
            strategy_profile_id: string;
            /** Symbols */
            symbols: string[];
            /** Timeframe */
            timeframe: string;
        };
        /**
         * BacktestPreflightResponse
         * @description Normalized preflight result with no producer or command side effects.
         */
        BacktestPreflightResponse: {
            /** Catalogue Version */
            catalogue_version: string;
            /**
             * Coverage
             * @default []
             */
            coverage: components["schemas"]["BacktestCoverageCheck"][];
            /** Definition Fingerprint */
            definition_fingerprint?: string | null;
            /**
             * Issues
             * @default []
             */
            issues: components["schemas"]["PreflightIssue"][];
            normalized_definition?: components["schemas"]["BacktestDefinition"] | null;
            /** Valid */
            valid: boolean;
        };
        /**
         * BacktestResourceLimits
         * @description Explicit bounded resources accepted by a backtest definition.
         */
        BacktestResourceLimits: {
            /**
             * Max Bars
             * @default 5000000
             */
            max_bars: number;
            /**
             * Max Cycles
             * @default 1000000
             */
            max_cycles: number;
            /**
             * Timeout Seconds
             * @default 3600
             */
            timeout_seconds: number;
        };
        /**
         * BarPoint
         * @description One producer-owned OHLCV observation.
         */
        BarPoint: {
            /** Close */
            close?: number | null;
            /** High */
            high?: number | null;
            /** Ingested At */
            ingested_at?: string | null;
            /** Low */
            low?: number | null;
            /** Open */
            open?: number | null;
            /** Source */
            source?: string | null;
            /** Symbol */
            symbol: string;
            /** Timeframe */
            timeframe: string;
            /** Trade Count */
            trade_count?: number | null;
            /**
             * Ts
             * Format: date-time
             */
            ts: string;
            /** Volume */
            volume?: number | null;
            /** Vwap */
            vwap?: number | null;
        };
        /**
         * BarsResponse
         * @description A page of OHLCV observations.
         */
        BarsResponse: {
            /** Items */
            items: components["schemas"]["BarPoint"][];
            page: components["schemas"]["PageInfo"];
        };
        /**
         * BlockedEvidenceBasisContract
         * @description Terminal blocked evidence; scientific reviews remain unassessed.
         */
        BlockedEvidenceBasisContract: {
            /** Blockers */
            blockers: components["schemas"]["BlockedEvidenceIssueContract"][];
            outcome_ref: components["schemas"]["NextDecisionArtifactReference"];
            /**
             * Scientific Review Status
             * @default not_assessed
             * @constant
             */
            scientific_review_status: "not_assessed";
            session_ref?: components["schemas"]["NextDecisionArtifactReference"] | null;
        };
        /**
         * BlockedEvidenceIssueContract
         * @description Canonical unresolved blocker including its producer-owned details.
         */
        BlockedEvidenceIssueContract: {
            /** Code */
            code: string;
            /** Details */
            details?: {
                [key: string]: unknown;
            };
            /** Message */
            message: string;
        };
        /** BookLink */
        BookLink: {
            /** Conversation Id */
            conversation_id: string;
            /** File Sha256 */
            file_sha256: string;
            /** Generation Sha256 */
            generation_sha256: string;
            /** Page */
            page: number;
            /** Source Id */
            source_id: string;
            /** Title */
            title: string;
        };
        /**
         * BoundedNextExperimentContract
         * @description Bounded successor experiment attached to a refine or continue decision.
         */
        BoundedNextExperimentContract: {
            /** Assumptions */
            assumptions?: {
                [key: string]: unknown;
            };
            data_ref: components["schemas"]["NextDecisionArtifactReference"];
            /**
             * Evaluation End
             * Format: date-time
             */
            evaluation_end: string;
            /**
             * Evaluation Start
             * Format: date-time
             */
            evaluation_start: string;
            /** Implementation Refs */
            implementation_refs: components["schemas"]["NextDecisionArtifactReference"][];
            /** Max Runs */
            max_runs: number;
            /** Question */
            question: string;
            /** Success Criteria */
            success_criteria: string[];
        };
        /**
         * BrokerAccountBinding
         * @description Evidence level for the scope's configured brokerage binding.
         * @enum {string}
         */
        BrokerAccountBinding: "configured" | "not_applicable";
        /**
         * CandidateArtifactEvidence
         * @description One canonical artifact identity, digest and bounded public payload.
         */
        CandidateArtifactEvidence: {
            /** Artifact Id */
            artifact_id: string;
            /** Artifact Type */
            artifact_type: string;
            /** Domain Owner */
            domain_owner: string;
            /** Payload */
            payload: {
                [key: string]: unknown;
            };
            /** Payload Sha256 */
            payload_sha256: string;
            /** Source Hash */
            source_hash?: string | null;
            /** Uri */
            uri: string;
        };
        /**
         * CandidateComparisonRequest
         * @description Reviewed intent, Data and exact implementation choices to compare and retain.
         */
        "CandidateComparisonRequest-Input": {
            brief_handoff: components["schemas"]["HypothesisBriefHandoffContract"];
            data_scope: components["schemas"]["BacktestDataScopeHandoff-Input"];
            requirements: components["schemas"]["CandidateCompatibilityRequirements"];
            /** Risk Managers */
            risk_managers: components["schemas"]["CandidateImplementationSelection"][];
            /** Risk Requirements */
            risk_requirements: components["schemas"]["CandidateCompatibilityRequirements"][];
            strategy: components["schemas"]["CandidateImplementationSelection"];
        };
        /**
         * CandidateComparisonRequest
         * @description Reviewed intent, Data and exact implementation choices to compare and retain.
         */
        "CandidateComparisonRequest-Output": {
            brief_handoff: components["schemas"]["HypothesisBriefHandoffContract"];
            data_scope: components["schemas"]["BacktestDataScopeHandoff-Output"];
            requirements: components["schemas"]["CandidateCompatibilityRequirements"];
            /** Risk Managers */
            risk_managers: components["schemas"]["CandidateImplementationSelection"][];
            /** Risk Requirements */
            risk_requirements: components["schemas"]["CandidateCompatibilityRequirements"][];
            strategy: components["schemas"]["CandidateImplementationSelection"];
        };
        /**
         * CandidateComparisonResponse
         * @description Immutable comparison and exact inputs for one later human candidate command.
         */
        CandidateComparisonResponse: {
            /**
             * Blockers
             * @default []
             */
            blockers: string[];
            /** Comparison */
            comparison: {
                [key: string]: unknown;
            };
            /** Comparison Id */
            comparison_id: string;
            /** Data Refs */
            data_refs: components["schemas"]["NextDecisionArtifactReference"][];
            /** Eligible */
            eligible: boolean;
            inputs: components["schemas"]["CandidateComparisonRequest-Output"];
            /**
             * Limitations
             * @default [
             *       "Compatibility checks declared fields; it does not establish semantic equivalence or efficacy",
             *       "This authoring path requires one exact Data requirement and existing independently admitted versions",
             *       "Candidate creation uses exact reuse; source generation and adaptation require separate admission"
             *     ]
             */
            limitations: string[];
            /** Payload Sha256 */
            payload_sha256: string;
            /** Risk Comparisons */
            risk_comparisons: {
                [key: string]: unknown;
            }[];
        };
        /**
         * CandidateCompatibilityRequirements
         * @description Human-declared build requirements; missing requirements remain unknown.
         */
        CandidateCompatibilityRequirements: {
            /** Portfolio Mode */
            portfolio_mode?: string | null;
            /**
             * Required Capabilities
             * @default []
             */
            required_capabilities: string[];
        };
        /**
         * CandidateCreateRequest
         * @description Create only from an exact, owner-retained compatible comparison.
         */
        CandidateCreateRequest: {
            /** Comparison Id */
            comparison_id: string;
            /** Comparison Payload Sha256 */
            comparison_payload_sha256: string;
            /** Next Decision */
            next_decision: string;
        };
        /**
         * CandidateCreateResponse
         * @description The immutable canonical candidate and exact retry result.
         */
        CandidateCreateResponse: {
            candidate: components["schemas"]["StrategyCandidateResponse"];
            /** Idempotent Replay */
            idempotent_replay: boolean;
        };
        /**
         * CandidateExecutionRequest
         * @description Pins displayed candidate and the explicitly approved prospective design.
         */
        CandidateExecutionRequest: {
            /** Approved Protocol Id */
            approved_protocol_id: string;
            /** Approved Protocol Sha256 */
            approved_protocol_sha256: string;
            /** Candidate Sha256 */
            candidate_sha256: string;
            /** Proposal Id */
            proposal_id: string;
            /** Proposal Sha256 */
            proposal_sha256: string;
        };
        /**
         * CandidateExecutionResponse
         * @description The existing ResearchJob lifecycle, bound to the human-reviewed candidate.
         */
        CandidateExecutionResponse: {
            /** Actor */
            actor: string;
            /** Attempt */
            attempt: number;
            /**
             * Blockers
             * @default []
             */
            blockers: components["schemas"]["CandidateJobIssue"][];
            /** Candidate Id */
            candidate_id: string;
            /** Candidate Sha256 */
            candidate_sha256: string;
            /** Code Identity */
            code_identity: string;
            /** Environment Identity */
            environment_identity: string;
            /**
             * Idempotent Replay
             * @default false
             */
            idempotent_replay: boolean;
            /** Job Id */
            job_id: string;
            /** Lease Expires At */
            lease_expires_at?: string | null;
            /**
             * Produced Artifact Refs
             * @default []
             */
            produced_artifact_refs: components["schemas"]["NextDecisionArtifactReference"][];
            /** Proposal Id */
            proposal_id: string;
            /** Request Digest */
            request_digest: string;
            /** Request Ref */
            request_ref: string;
            /** Requested By */
            requested_by: string;
            /** Retryable */
            retryable: boolean;
            /**
             * Status
             * @enum {string}
             */
            status: "queued" | "running" | "partial" | "succeeded" | "failed" | "cancelled" | "ambiguous" | "reconciliation_required";
            /**
             * Warnings
             * @default []
             */
            warnings: components["schemas"]["CandidateJobIssue"][];
        };
        /**
         * CandidateImplementationOption
         * @description Source-free discovery result; unavailable admission has no selectable identity.
         */
        CandidateImplementationOption: {
            /**
             * Blockers
             * @default []
             */
            blockers: string[];
            /**
             * Capabilities
             * @default []
             */
            capabilities: string[];
            /** Execution Profile */
            execution_profile?: string | null;
            /**
             * Implementation Kind
             * @enum {string}
             */
            implementation_kind: "strategy" | "risk_manager";
            /** Implementation Version Id */
            implementation_version_id: string;
            lineage?: components["schemas"]["ImplementationLineage"] | null;
            /** Name */
            name: string;
            /** Parameter Schema */
            parameter_schema?: {
                [key: string]: unknown;
            };
            /** Portfolio Mode */
            portfolio_mode?: string | null;
            /** Resource Bounds */
            resource_bounds?: {
                [key: string]: unknown;
            };
            /** Runtime Contract */
            runtime_contract?: string | null;
            selection?: components["schemas"]["CandidateImplementationSelection"] | null;
            /**
             * Status
             * @enum {string}
             */
            status: "admitted" | "unavailable";
        };
        /**
         * CandidateImplementationSelection
         * @description An exact admitted version and report, with both displayed payloads pinned.
         */
        CandidateImplementationSelection: {
            /** Implementation Payload Sha256 */
            implementation_payload_sha256: string;
            /** Implementation Validation Id */
            implementation_validation_id: string;
            /** Implementation Version Id */
            implementation_version_id: string;
            /** Parameters */
            parameters?: {
                [key: string]: unknown;
            };
            /** Source Hash */
            source_hash: string;
            /** Validation Payload Sha256 */
            validation_payload_sha256: string;
        };
        /**
         * CandidateImplementationsResponse
         * @description A bounded page of exact versions with honest admission availability.
         */
        CandidateImplementationsResponse: {
            /** Items */
            items: components["schemas"]["CandidateImplementationOption"][];
            page: components["schemas"]["PageInfo"];
        };
        /**
         * CandidateJobIssue
         * @description Bounded canonical warning or blocker without hidden execution traces.
         */
        CandidateJobIssue: {
            /** Code */
            code: string;
            /** Details */
            details?: {
                [key: string]: components["schemas"]["JsonValue"];
            };
            /** Message */
            message: string;
        };
        /**
         * CatalogueParameter
         * @description Public typed parameter metadata for one allowlisted profile.
         */
        CatalogueParameter: {
            /** Default */
            default?: unknown;
            /** Description */
            description?: string | null;
            /** Maximum */
            maximum?: number | null;
            /** Minimum */
            minimum?: number | null;
            /** Name */
            name: string;
            /**
             * Required
             * @default false
             */
            required: boolean;
            /**
             * Type
             * @enum {string}
             */
            type: "integer" | "number" | "boolean" | "string";
        };
        /**
         * CatalogueProfile
         * @description One discoverable strategy or risk profile.
         */
        CatalogueProfile: {
            /** Description */
            description: string;
            /**
             * Evidence Requirements
             * @default []
             */
            evidence_requirements: string[];
            /**
             * Kind
             * @enum {string}
             */
            kind: "strategy" | "risk";
            /**
             * Lookback Bars
             * @default 0
             */
            lookback_bars: number;
            /**
             * Manager Ids
             * @default []
             */
            manager_ids: string[];
            /** Name */
            name: string;
            /**
             * Parameters
             * @default []
             */
            parameters: components["schemas"]["CatalogueParameter"][];
            /** Profile Id */
            profile_id: string;
            /**
             * Reason Codes
             * @default []
             */
            reason_codes: string[];
            /**
             * Supported Asset Classes
             * @default []
             */
            supported_asset_classes: string[];
            /**
             * Supported Timeframes
             * @default []
             */
            supported_timeframes: string[];
            /** Version */
            version: string;
        };
        /**
         * ComparisonEvaluation
         * @description Live admission result, independent of the saved definition's revision.
         */
        ComparisonEvaluation: {
            /** Eligible Run Ids */
            eligible_run_ids: string[];
            /** Runs */
            runs: components["schemas"]["ComparisonRunEligibility"][];
            /**
             * State
             * @enum {string}
             */
            state: "empty" | "unavailable" | "one_run" | "ready";
        };
        /**
         * ComparisonEvidence
         * @description Published run identity, scope, comparison curves and research review evidence.
         */
        ComparisonEvidence: {
            chart: components["schemas"]["RunChartResponse"];
            comparison_summary?: components["schemas"]["ResourceRecord"] | null;
            configuration?: components["schemas"]["BacktestDefinitionRevision"] | null;
            /**
             * Review Evidence
             * @default []
             */
            review_evidence: components["schemas"]["ReviewEvidence"][];
            run: components["schemas"]["ExperimentRunSummary"];
            scope?: components["schemas"]["ResourceRecord"] | null;
        };
        /**
         * ComparisonRunEligibility
         * @description Current eligibility of one selected ID; excluded IDs retain their reason.
         */
        ComparisonRunEligibility: {
            /** Eligible */
            eligible: boolean;
            /** Exclusion Reason */
            exclusion_reason?: string | null;
            /** Run Id */
            run_id: string;
            /** Scope Fingerprint */
            scope_fingerprint?: string | null;
        };
        /**
         * ComparisonViewDefinition
         * @description User intent only; unknown keys and duplicate selections are rejected.
         */
        ComparisonViewDefinition: {
            /**
             * Metric Keys
             * @default [
             *       "strategy_total_return"
             *     ]
             */
            metric_keys: ("strategy_total_return" | "benchmark_total_return" | "strategy_max_drawdown" | "benchmark_max_drawdown" | "strategy_sharpe" | "strategy_trade_count" | "warnings_count")[];
            /** Name */
            name: string;
            /** Reference Run Id */
            reference_run_id?: string | null;
            /**
             * Run Ids
             * @default []
             */
            run_ids: string[];
            /**
             * Series Keys
             * @default [
             *       "strategy_normalized"
             *     ]
             */
            series_keys: ("strategy_normalized" | "benchmark_normalized" | "strategy_drawdown" | "benchmark_drawdown")[];
        };
        /**
         * ComparisonViewDetail
         * @description Saved intent and its freshly evaluated exclusions.
         */
        ComparisonViewDetail: {
            evaluation: components["schemas"]["ComparisonEvaluation"];
            view: components["schemas"]["SavedComparisonView"];
        };
        /**
         * ComparisonViewUpdate
         * @description Complete replacement guarded against lost edits.
         */
        ComparisonViewUpdate: {
            /** Expected Revision */
            expected_revision: number;
            /**
             * Metric Keys
             * @default [
             *       "strategy_total_return"
             *     ]
             */
            metric_keys: ("strategy_total_return" | "benchmark_total_return" | "strategy_max_drawdown" | "benchmark_max_drawdown" | "strategy_sharpe" | "strategy_trade_count" | "warnings_count")[];
            /** Name */
            name: string;
            /** Reference Run Id */
            reference_run_id?: string | null;
            /**
             * Run Ids
             * @default []
             */
            run_ids: string[];
            /**
             * Series Keys
             * @default [
             *       "strategy_normalized"
             *     ]
             */
            series_keys: ("strategy_normalized" | "benchmark_normalized" | "strategy_drawdown" | "benchmark_drawdown")[];
        };
        /**
         * ComparisonViewsResponse
         * @description A bounded page of definitions without live evidence queries per item.
         */
        ComparisonViewsResponse: {
            /** Items */
            items: components["schemas"]["SavedComparisonView"][];
            page: components["schemas"]["PageInfo"];
        };
        /**
         * ComponentAttemptPage
         * @description Bounded original attempts with their current observed outcomes.
         */
        ComponentAttemptPage: {
            /** Items */
            items: components["schemas"]["AuthoringReservation"][];
            /** Next After Revision */
            next_after_revision: number | null;
        };
        /**
         * ComponentCheckRequest
         * @description Check one exact retained meaning; no implementation or worker is invented.
         */
        ComponentCheckRequest: {
            definition_ref: components["schemas"]["ArtifactReference"];
        };
        /**
         * ComponentCheckResponse
         * @description Actual formal blockers/case references; this says nothing about generated code.
         */
        ComponentCheckResponse: {
            definition_ref: {
                [key: string]: unknown;
            } | null;
            formal_report_ref: {
                [key: string]: unknown;
            } | null;
            reference_cases_ref: {
                [key: string]: unknown;
            } | null;
            /** Report */
            report: {
                [key: string]: unknown;
            };
            working: components["schemas"]["ComponentWorkingView"];
        };
        /**
         * ComponentCreateRequest
         * @description Canonical Methodology proposal; domain validation owns its semantic fields.
         */
        ComponentCreateRequest: {
            /** Definition */
            definition: {
                [key: string]: unknown;
            };
        };
        /**
         * ComponentDecisionCommand
         * @description Closed human command; trusted actor and scope are deliberately absent.
         *
         *     An operation key identifies one request, including its expected revision.
         *     Exact retries return the retained result before stale-revision validation.
         */
        "ComponentDecisionCommand-Input": {
            /**
             * Action
             * @enum {string}
             */
            action: "select_version" | "accept_meaning" | "authorize_work" | "revoke_authority" | "adopt" | "reject";
            budget?: components["schemas"]["AuthoringBudget"] | null;
            definition_ref: components["schemas"]["ArtifactReference"];
            /** Expected Revision */
            expected_revision: number;
            formal_report_ref?: components["schemas"]["ArtifactReference"] | null;
            implementation_ref?: components["schemas"]["ArtifactReference"] | null;
            /** Operation Key */
            operation_key: string;
            /** Rationale */
            rationale: string;
            report_ref?: components["schemas"]["ArtifactReference"] | null;
        };
        /**
         * ComponentDecisionCommand
         * @description Closed human command; trusted actor and scope are deliberately absent.
         *
         *     An operation key identifies one request, including its expected revision.
         *     Exact retries return the retained result before stale-revision validation.
         */
        "ComponentDecisionCommand-Output": {
            /**
             * Action
             * @enum {string}
             */
            action: "select_version" | "accept_meaning" | "authorize_work" | "revoke_authority" | "adopt" | "reject";
            budget?: components["schemas"]["AuthoringBudget"] | null;
            definition_ref: {
                [key: string]: unknown;
            } | null;
            /** Expected Revision */
            expected_revision: number;
            formal_report_ref?: {
                [key: string]: unknown;
            } | null;
            implementation_ref?: {
                [key: string]: unknown;
            } | null;
            /** Operation Key */
            operation_key: string;
            /** Rationale */
            rationale: string;
            report_ref?: {
                [key: string]: unknown;
            } | null;
        };
        /**
         * ComponentDecisionReceipt
         * @description Append-only fact acknowledged only after its working-state transaction commits.
         */
        ComponentDecisionReceipt: {
            /** Actor */
            actor: string;
            command: components["schemas"]["ComponentDecisionCommand-Output"];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Meaning Receipt Id */
            meaning_receipt_id?: string | null;
            pins?: components["schemas"]["ComponentPins"] | null;
            /** Receipt Id */
            receipt_id: string;
            /** Request Digest */
            request_digest: string;
            /** Requested By */
            requested_by: string;
            /** Revision */
            revision: number;
            /** Scope Id */
            scope_id: string;
            /** Working Id */
            working_id: string;
        };
        /**
         * ComponentDecisionResponse
         * @description Original immutable acknowledgement plus the currently observed working selection.
         */
        ComponentDecisionResponse: {
            receipt: components["schemas"]["ComponentDecisionReceipt"];
            working: components["schemas"]["ComponentWorkingView"];
        };
        /**
         * ComponentEvidencePage
         * @description An exact immutable check with complete canonical case rows, never source code.
         */
        ComponentEvidencePage: {
            artifact_ref: components["schemas"]["ArtifactReference"];
            /** Cases */
            cases: {
                [key: string]: unknown;
            }[];
            definition_ref: components["schemas"]["ArtifactReference"];
            /** Metadata */
            metadata: {
                [key: string]: unknown;
            };
            page: components["schemas"]["PageInfo"];
        };
        /**
         * ComponentLibraryDetail
         * @description Canonical meaning and latest evidence, without source code or model traces.
         */
        ComponentLibraryDetail: {
            /**
             * Checked Workspace Id
             * @description Unique local candidate folder matching the selected implementation in that conversation.
             */
            checked_workspace_id?: string | null;
            /** Definition */
            definition: {
                [key: string]: unknown;
            };
            /** Formal Blockers */
            formal_blockers: string[];
            /**
             * Independent Numerical Cases
             * @default false
             */
            independent_numerical_cases: boolean;
            item: components["schemas"]["ComponentLibraryItem"];
            /** Numerical Examples */
            numerical_examples?: {
                [key: string]: components["schemas"]["NumericalExampleResult"][];
            };
            /**
             * Originating Conversation Id
             * @description Owner-visible conversation for the adopted check, latest check, or the Methods delegation that authored an unchecked definition. Null when the retained evidence does not identify exactly one conversation.
             */
            originating_conversation_id?: string | null;
            signal_caller?: components["schemas"]["SignalCaller"] | null;
            /** Technical Blockers */
            technical_blockers: string[];
        };
        /**
         * ComponentLibraryItem
         * @description An exact semantic version with independent check and human decision facts.
         *
         *     These historical facts confer no execution authority or predictive claim.
         *     The latest technical attempt and latest human decision may concern different
         *     implementation versions; each carries its own exact evidence reference.
         */
        ComponentLibraryItem: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Definition Id */
            definition_id: string;
            definition_ref: components["schemas"]["ArtifactReference"];
            /**
             * Formal
             * @enum {string}
             */
            formal: "unchecked" | "passed" | "blocked";
            formal_report_ref?: components["schemas"]["ArtifactReference"] | null;
            /** Has Successor */
            has_successor: boolean;
            /**
             * Human
             * @enum {string}
             */
            human: "undecided" | "adopted" | "rejected";
            human_implementation_ref?: components["schemas"]["ArtifactReference"] | null;
            /** Human Receipt Id */
            human_receipt_id?: string | null;
            implementation_ref?: components["schemas"]["ArtifactReference"] | null;
            /**
             * Kind
             * @enum {string}
             */
            kind: "signal" | "composite" | "allocation";
            /** Lineage Root Id */
            lineage_root_id: string;
            /** Name */
            name: string;
            /** Purpose */
            purpose: string;
            /**
             * Scientific Status
             * @default unassessed
             * @constant
             */
            scientific_status: "unassessed";
            /**
             * Technical
             * @enum {string}
             */
            technical: "unchecked" | "passed" | "blocked";
            technical_report_ref?: components["schemas"]["ArtifactReference"] | null;
        };
        /**
         * ComponentLibraryPage
         * @description A stable keyset page; refresh without a cursor to include later commits.
         */
        ComponentLibraryPage: {
            /** Items */
            items: components["schemas"]["ComponentLibraryItem"][];
            /** Next Cursor */
            next_cursor: string | null;
        };
        /**
         * ComponentOpenRequest
         * @description Open an existing canonical lineage root without implying acceptance.
         */
        ComponentOpenRequest: {
            definition_ref: components["schemas"]["ArtifactReference"];
        };
        /**
         * ComponentPins
         * @description Exact immutable meaning, formal review and independent case manifest.
         */
        ComponentPins: {
            case_set_ref: {
                [key: string]: unknown;
            };
            definition_ref: {
                [key: string]: unknown;
            };
            formal_report_ref: {
                [key: string]: unknown;
            };
        };
        /**
         * ComponentReceiptPage
         * @description Bounded receipt page ordered by immutable working revision.
         */
        ComponentReceiptPage: {
            /** Items */
            items: components["schemas"]["ComponentDecisionReceipt"][];
            /** Next After Revision */
            next_after_revision: number | null;
        };
        /**
         * ComponentRevisionRequest
         * @description Manual meaning successor and working selection admitted in one transaction.
         */
        ComponentRevisionRequest: {
            base_ref: components["schemas"]["ArtifactReference"];
            /** Definition */
            definition: {
                [key: string]: unknown;
            };
            /** Expected Revision */
            expected_revision: number;
            /** Operation Key */
            operation_key: string;
            /** Rationale */
            rationale: string;
        };
        /**
         * ComponentSourceCheck
         * @description Recorded choices and documentary context, independent of implementation checks.
         */
        ComponentSourceCheck: {
            /** Context */
            context: components["schemas"]["SourceCitation"][];
            /** Definition Id */
            definition_id: string;
            /** Notes */
            notes: string[];
            /** Rules */
            rules: components["schemas"]["SourceRule"][];
        };
        /**
         * ComponentWorkingView
         * @description Current owned meaning and separate human facts, without growing history arrays.
         */
        ComponentWorkingView: {
            /** Accepted Formal Report Sha256 */
            accepted_formal_report_sha256?: string | null;
            /** Adoption Receipt Id */
            adoption_receipt_id: string | null;
            /** Authorization Receipt Id */
            authorization_receipt_id: string | null;
            /** Definition */
            definition: {
                [key: string]: unknown;
            };
            definition_ref: {
                [key: string]: unknown;
            };
            latest_attempt: components["schemas"]["AuthoringReservation"] | null;
            /** Meaning Receipt Id */
            meaning_receipt_id: string | null;
            /** Remaining Checks */
            remaining_checks?: number | null;
            /** Revision */
            revision: number;
            /** Working Id */
            working_id: string;
        };
        /**
         * ConsoleEnvironment
         * @description Execution environment represented by one isolated Console scope.
         * @enum {string}
         */
        ConsoleEnvironment: "paper" | "backtest" | "synthetic_demo";
        /**
         * ConsoleScope
         * @description Safe public description of one server-configured API scope.
         *
         *     The database URL and brokerage provider reference are deliberately absent.
         *     One API process serves one scope backed by one isolated database.
         */
        ConsoleScope: {
            broker_account_binding: components["schemas"]["BrokerAccountBinding"];
            /** Broker Account Display Label */
            broker_account_display_label?: string | null;
            /**
             * Data Source Kind
             * @default postgresql
             * @constant
             */
            data_source_kind: "postgresql";
            /** Display Name */
            display_name: string;
            environment: components["schemas"]["ConsoleEnvironment"];
            /**
             * Isolation Kind
             * @default isolated_database
             * @constant
             */
            isolation_kind: "isolated_database";
            /**
             * Presentation Timezone
             * @default UTC
             */
            presentation_timezone: string;
            /** Scope Id */
            scope_id: string;
        };
        /**
         * ConversationActivity
         * @description Latest observed activity from the currently admitted research session.
         */
        ConversationActivity: {
            /** Role */
            role: string;
            /**
             * Stage
             * @enum {string}
             */
            stage: "working" | "model_failed" | "tool_started" | "tool_completed" | "tool_failed" | "returned";
            /** Tool Name */
            tool_name?: string | null;
        };
        /**
         * ConversationAttempt
         * @description One fenced bounded attempt, linked before any external work begins.
         */
        ConversationAttempt: {
            /** Attempt Id */
            attempt_id: string;
            context: components["schemas"]["ConversationContext-Output"];
            /**
             * Job Ids
             * @default []
             */
            job_ids: string[];
            /** Outcome */
            outcome?: string | null;
            /** Session Id */
            session_id?: string | null;
            /** @default reserved */
            status: components["schemas"]["AttemptStatus"];
            /**
             * Stop Requested
             * @default false
             */
            stop_requested: boolean;
            /** Turn Id */
            turn_id: string;
            /** Writer Id */
            writer_id: string;
        };
        /**
         * ConversationCommandResponse
         * @description A retained public intent receipt, not a claim that a model has executed it.
         */
        ConversationCommandResponse: {
            conversation: components["schemas"]["ConversationView"];
            receipt: components["schemas"]["TurnReceipt"];
        };
        /**
         * ConversationContext
         * @description Exact selection and evidence captured at submission, independent of panes.
         */
        "ConversationContext-Input": {
            /**
             * Document Editions
             * @description Explore exact saved PDFs. Omit to continue, or use [] to clear the selection.
             */
            document_editions?: components["schemas"]["DocumentEdition"][] | null;
            /**
             * Evidence Refs
             * @default []
             */
            evidence_refs: components["schemas"]["ArtifactReference"][];
            /** Result Turn Id */
            result_turn_id?: string | null;
            selected_ref?: components["schemas"]["ArtifactReference"] | null;
        };
        /**
         * ConversationContext
         * @description Exact selection and evidence captured at submission, independent of panes.
         */
        "ConversationContext-Output": {
            /**
             * Document Editions
             * @description Explore exact saved PDFs. Omit to continue, or use [] to clear the selection.
             */
            document_editions?: components["schemas"]["DocumentEdition"][] | null;
            /** Evidence Refs */
            evidence_refs?: {
                [key: string]: unknown;
            }[];
            /** Result Turn Id */
            result_turn_id?: string | null;
            selected_ref?: {
                [key: string]: unknown;
            } | null;
        };
        /**
         * ConversationHistoryItem
         * @description Public turn with server-derived dispatch and question disposition across all pages.
         */
        ConversationHistoryItem: {
            attempt_status?: components["schemas"]["AttemptStatus"] | null;
            dispatch: components["schemas"]["TurnDispatch"] | null;
            /** Question Status */
            question_status: ("open" | "answered" | "stale") | null;
            turn: components["schemas"]["PublicTurn"];
        };
        /**
         * ConversationHistoryPage
         * @description Bounded ordered history; no raw provider transcript or hidden reasoning.
         */
        ConversationHistoryPage: {
            /** Items */
            items: components["schemas"]["ConversationHistoryItem"][];
            /** Next After Sequence */
            next_after_sequence: number | null;
        };
        /**
         * ConversationView
         * @description Bounded current public context; history and statuses have separate pages.
         */
        ConversationView: {
            active_attempt: components["schemas"]["ConversationAttempt"] | null;
            activity?: components["schemas"]["ConversationActivity"] | null;
            /**
             * Agent Activities
             * @default []
             */
            agent_activities: components["schemas"]["ObservedAgentActivity"][];
            context: components["schemas"]["ConversationContext-Output"];
            /** Conversation Id */
            conversation_id: string;
            /** Editable Workspace */
            editable_workspace?: boolean | null;
            /** Editor Port */
            editor_port?: number | null;
            /** Revision */
            revision: number;
            snapshot: components["schemas"]["PublicSnapshot"];
        };
        /**
         * DataEvidenceArtifact
         * @description Bounded public reference and payload projection for one Data artifact.
         */
        DataEvidenceArtifact: {
            /** Artifact Id */
            artifact_id: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Payload */
            payload: {
                [key: string]: unknown;
            };
            /** Schema Version */
            schema_version: string;
            /** Source Hash */
            source_hash?: string | null;
            /** Status */
            status?: string | null;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Uri */
            uri: string;
        };
        /**
         * DataEvidenceScope
         * @description Exact bounded scope used to resolve Data-owned evidence.
         */
        DataEvidenceScope: {
            /**
             * Asset Class
             * @constant
             */
            asset_class: "stock";
            /** Bar Type */
            bar_type: string;
            /**
             * End
             * Format: date-time
             */
            end: string;
            /** Interval */
            interval: string;
            /** Provider */
            provider?: string | null;
            /** Source Policy */
            source_policy?: string | null;
            /**
             * Start
             * Format: date-time
             */
            start: string;
            /** Symbols */
            symbols: string[];
            /** Timeframe */
            timeframe: string;
        };
        /**
         * DataQualificationJob
         * @description Owner-bound durable progress; completed results retain the Data readiness outcome.
         *
         *     Status reads report committed progress, not fresh source revalidation. Historical
         *     receipts project completed state without inventing execution timestamps or attempts.
         */
        DataQualificationJob: {
            /** Attempt */
            attempt: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            error?: components["schemas"]["DataQualificationJobError"] | null;
            /** Finished At */
            finished_at?: string | null;
            /** Heartbeat At */
            heartbeat_at?: string | null;
            /**
             * Idempotent Replay
             * @default false
             */
            idempotent_replay: boolean;
            /** Owner */
            owner: string;
            /**
             * Phase
             * @enum {string}
             */
            phase: "queued" | "reading_source" | "verifying_source" | "qualifying" | "retaining" | "completed" | "failed";
            /** Processed Items */
            processed_items?: number | null;
            /**
             * Qualification Id
             * Format: uuid
             */
            qualification_id: string;
            result?: components["schemas"]["DataQualificationResponse"] | null;
            /** Scope Id */
            scope_id: string;
            /** Started At */
            started_at?: string | null;
            /**
             * Status
             * @enum {string}
             */
            status: "queued" | "running" | "completed" | "failed";
            /** Total Items */
            total_items?: number | null;
        };
        /**
         * DataQualificationJobError
         * @description Actionable worker failure, distinct from a retained blocked Data finding.
         */
        DataQualificationJobError: {
            /** Code */
            code: string;
            /** Message */
            message: string;
            /**
             * Retryable
             * @default false
             */
            retryable: boolean;
        };
        /**
         * DataQualificationJobsResponse
         * @description Bounded owner/scope recovery listing of admitted qualification commands.
         */
        DataQualificationJobsResponse: {
            /** Items */
            items: components["schemas"]["DataQualificationJob"][];
            /** Limit */
            limit: number;
            /** Offset */
            offset: number;
            /** Total */
            total: number;
        };
        /**
         * DataQualificationRequest
         * @description Exact existing-data selection; actor, source facts and evidence are server-owned.
         */
        DataQualificationRequest: {
            /**
             * Accept Extended Hours
             * @default false
             */
            accept_extended_hours: boolean;
            /**
             * Asset Class
             * @constant
             */
            asset_class: "stock";
            /**
             * End
             * Format: date-time
             */
            end: string;
            equity_policy?: components["schemas"]["EquityQualificationPolicy"] | null;
            /** Equity Snapshot Id */
            equity_snapshot_id?: string | null;
            /** Idempotency Key */
            idempotency_key: string;
            /** Name */
            name: string;
            /** Provider */
            provider: string;
            /** Source */
            source?: string | null;
            /**
             * Start
             * Format: date-time
             */
            start: string;
            /** Symbols */
            symbols: string[];
            /** Timeframe */
            timeframe: string;
        };
        /**
         * DataQualificationResponse
         * @description Persisted canonical Data evidence, exact saved scope and explicit readiness.
         */
        DataQualificationResponse: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Equity Quality */
            equity_quality?: {
                [key: string]: components["schemas"]["JsonValue"];
            } | null;
            handoff: components["schemas"]["BacktestDataScopeHandoff-Output"];
            /**
             * Idempotent Replay
             * @default false
             */
            idempotent_replay: boolean;
            /**
             * Limitations
             * @default []
             */
            limitations: string[];
            /** Manifest */
            manifest: {
                [key: string]: components["schemas"]["JsonValue"];
            };
            /** Owner */
            owner: string;
            policy?: components["schemas"]["EquityQualificationPolicy"] | null;
            /**
             * Qualification Id
             * Format: uuid
             */
            qualification_id: string;
            /** Quality */
            quality: {
                [key: string]: components["schemas"]["JsonValue"];
            };
            saved_scope: components["schemas"]["SavedDataScope"];
            /** Scope Id */
            scope_id: string;
            /**
             * Status
             * @enum {string}
             */
            status: "qualified" | "blocked" | "stale";
            /**
             * Warnings
             * @default []
             */
            warnings: string[];
        };
        /**
         * DataScopeComparisonAlternative
         * @description One selected scope with its independent evidence and pair exclusions.
         */
        DataScopeComparisonAlternative: {
            /** Eligible */
            eligible: boolean;
            evidence: components["schemas"]["MarketDataEvidenceResponse"];
            /**
             * Exclusion Reasons
             * @default []
             */
            exclusion_reasons: string[];
            scope: components["schemas"]["SavedDataScope"];
        };
        /**
         * DataScopeComparisonPair
         * @description Pairwise compatibility and differences for two selected scopes.
         */
        DataScopeComparisonPair: {
            /** Differences */
            differences?: {
                [key: string]: unknown;
            };
            /** Eligible */
            eligible: boolean;
            /** Equal Dimensions */
            equal_dimensions: string[];
            /**
             * Exclusion Reasons
             * @default []
             */
            exclusion_reasons: string[];
            /**
             * Left Scope Id
             * Format: uuid
             */
            left_scope_id: string;
            /**
             * Right Scope Id
             * Format: uuid
             */
            right_scope_id: string;
            /** Varied Dimensions */
            varied_dimensions: string[];
        };
        /**
         * DataScopeComparisonRequest
         * @description Select two or more immutable scopes and allowed comparison dimensions.
         */
        DataScopeComparisonRequest: {
            /**
             * Comparison Dimensions
             * @default [
             *       "source",
             *       "window"
             *     ]
             */
            comparison_dimensions: ("source" | "window")[];
            /** Saved Scope Ids */
            saved_scope_ids: string[];
        };
        /**
         * DataScopeComparisonResponse
         * @description A reviewable comparison that never merges alternative evidence.
         */
        DataScopeComparisonResponse: {
            /** Alternatives */
            alternatives: components["schemas"]["DataScopeComparisonAlternative"][];
            /** Comparable Pair Count */
            comparable_pair_count: number;
            /** Comparison Dimensions */
            comparison_dimensions: ("source" | "window")[];
            /** Excluded Pair Count */
            excluded_pair_count: number;
            /** Pairs */
            pairs: components["schemas"]["DataScopeComparisonPair"][];
            /**
             * State
             * @enum {string}
             */
            state: "ready" | "partial" | "unavailable";
        };
        /**
         * DataScopeEvidenceStatus
         * @description Current qualification state of the referenced Data evidence.
         * @enum {string}
         */
        DataScopeEvidenceStatus: "active" | "stale" | "unavailable";
        /**
         * DataScopePageInfo
         * @description Pagination evidence for saved scope collections.
         */
        DataScopePageInfo: {
            /** Has More */
            has_more: boolean;
            /** Limit */
            limit: number;
            /** Offset */
            offset: number;
            /** Total */
            total: number;
        };
        /**
         * DataScopeSourcePolicy
         * @description Provider and source policy frozen into a saved data scope.
         */
        DataScopeSourcePolicy: {
            /**
             * Accept Extended Hours
             * @default false
             */
            accept_extended_hours: boolean;
            /**
             * Allow Fallback
             * @default false
             */
            allow_fallback: boolean;
            /** Calendar Id */
            calendar_id?: string | null;
            /** Corporate Actions Status */
            corporate_actions_status?: ("unqualified" | "retained") | null;
            /** Equity Snapshot Id */
            equity_snapshot_id?: string | null;
            /** Equity Source */
            equity_source?: {
                [key: string]: components["schemas"]["JsonValue"];
            } | null;
            /** Provider */
            provider: string;
            /** Source */
            source?: string | null;
        };
        /**
         * DecisionBasisResponse
         * @description Read-only evidence availability, identity and permitted human outcomes.
         */
        DecisionBasisResponse: {
            evidence?: components["schemas"]["DecisionEvidenceBasis"] | null;
            /**
             * Limitations
             * @default []
             */
            limitations: string[];
            /**
             * Permitted Outcomes
             * @default []
             */
            permitted_outcomes: ("reject" | "refine" | "continue")[];
            /** Reason */
            reason: string;
            /** Run Id */
            run_id: string;
            /**
             * Status
             * @enum {string}
             */
            status: "available" | "unavailable" | "incompatible";
        };
        /**
         * DecisionEvidenceBasis
         * @description Canonical references copied unchanged into a human decision command.
         */
        DecisionEvidenceBasis: {
            /** Assumptions */
            assumptions?: {
                [key: string]: unknown;
            };
            blocked_evidence?: components["schemas"]["BlockedEvidenceBasisContract"] | null;
            data_ref: components["schemas"]["NextDecisionArtifactReference"];
            /** Implementation Refs */
            implementation_refs: components["schemas"]["NextDecisionArtifactReference"][];
            /**
             * Review Refs
             * @default []
             */
            review_refs: components["schemas"]["NextDecisionArtifactReference"][];
            session_review?: components["schemas"]["SessionReviewLinkContract"] | null;
            source_run_ref: components["schemas"]["NextDecisionArtifactReference"];
        };
        /**
         * DispatchStatus
         * @description Operational disposition separate from the immutable submitted turn.
         * @enum {string}
         */
        DispatchStatus: "ready" | "queued" | "dispatched" | "cancelled" | "stale";
        /**
         * DocumentEdition
         * @description Exact uploaded edition selected by the researcher, subject to host authorisation.
         */
        DocumentEdition: {
            /** Content Sha256 */
            content_sha256: string;
            /** Source Id */
            source_id: string;
        };
        /**
         * DraftComparison
         * @description One worked or independent case and its separate container output.
         */
        DraftComparison: {
            /** Actual */
            actual: {
                [key: string]: unknown;
            };
            /** Example */
            example: boolean;
            /** Expected */
            expected: {
                [key: string]: unknown;
            };
            /** Name */
            name: string;
            /** Passed */
            passed: boolean;
        };
        /**
         * EquityQualificationPolicy
         * @description Optional study-specific session and decision-window eligibility requirements.
         */
        EquityQualificationPolicy: {
            /**
             * Decision Clock
             * Format: time
             * @default 11:30:00
             */
            decision_clock: string;
            /**
             * History Minutes
             * @default 60
             */
            history_minutes: number;
            /**
             * Maximum Age Seconds
             * @default 60
             */
            maximum_age_seconds: number;
            /**
             * Normal Sessions Only
             * @default true
             */
            normal_sessions_only: boolean;
            /**
             * Require Positive Volume
             * @default true
             */
            require_positive_volume: boolean;
        };
        /**
         * ExperimentRunSummary
         * @description A backtest run and its current comparison eligibility.
         */
        ExperimentRunSummary: {
            /** Asset Class */
            asset_class?: string | null;
            /** Benchmark Id */
            benchmark_id?: string | null;
            /**
             * Comparison Eligible
             * @default false
             */
            comparison_eligible: boolean;
            /** Comparison Exclusion Reason */
            comparison_exclusion_reason?: string | null;
            /**
             * Comparison Projection Available
             * @default false
             */
            comparison_projection_available: boolean;
            /** Created At */
            created_at?: string | null;
            /** Data Scope Fingerprint */
            data_scope_fingerprint?: string | null;
            /** Data Scope Id */
            data_scope_id?: string | null;
            /** End Ts */
            end_ts?: string | null;
            /** Experiment Id */
            experiment_id: string;
            /** Experiment Run Id */
            experiment_run_id: string;
            /** Finished At */
            finished_at?: string | null;
            /** Mode */
            mode?: string | null;
            /** Run Id */
            run_id: string;
            /** Saved Scope Id */
            saved_scope_id?: string | null;
            /** Scope Fingerprint */
            scope_fingerprint?: string | null;
            /** Session Id */
            session_id?: string | null;
            /** Start Ts */
            start_ts?: string | null;
            /** Status */
            status: string;
            /** Strategy Id */
            strategy_id?: string | null;
            /** Strategy Name */
            strategy_name?: string | null;
            /** Strategy Version */
            strategy_version?: string | null;
            /**
             * Symbols
             * @default []
             */
            symbols: string[];
            /** Timeframe */
            timeframe?: string | null;
            /** Variant Fingerprint */
            variant_fingerprint?: string | null;
            /** Variant Strategy Id */
            variant_strategy_id?: string | null;
            /** Variant Strategy Version */
            variant_strategy_version?: string | null;
        };
        /**
         * ExperimentRunsResponse
         * @description A page of runs belonging to one experiment.
         */
        ExperimentRunsResponse: {
            /** Items */
            items: components["schemas"]["ExperimentRunSummary"][];
            page: components["schemas"]["PageInfo"];
        };
        /**
         * ExperimentSummary
         * @description An experiment grouping discovered from its published run projections.
         */
        ExperimentSummary: {
            /** Experiment Id */
            experiment_id: string;
            /** Latest Created At */
            latest_created_at?: string | null;
            /**
             * Metadata Available
             * @default false
             */
            metadata_available: boolean;
            /** Run Count */
            run_count: number;
            /**
             * Statuses
             * @default []
             */
            statuses: string[];
        };
        /**
         * ExperimentsResponse
         * @description A page of experiment groups.
         */
        ExperimentsResponse: {
            /** Items */
            items: components["schemas"]["ExperimentSummary"][];
            page: components["schemas"]["PageInfo"];
        };
        /**
         * FrozenEquitySnapshot
         * @description Capture metadata for selection without transferring its bars to the browser.
         */
        FrozenEquitySnapshot: {
            /**
             * End
             * Format: date-time
             */
            end: string;
            /** Row Count */
            row_count: number;
            /** Snapshot Id */
            snapshot_id: string;
            /** Source */
            source: {
                [key: string]: components["schemas"]["JsonValue"];
            };
            /**
             * Start
             * Format: date-time
             */
            start: string;
            /** Symbols */
            symbols: string[];
            /** Timeframe */
            timeframe: string;
        };
        /**
         * FrozenEquitySnapshotsResponse
         * @description Bounded metadata page and server calendar availability.
         */
        FrozenEquitySnapshotsResponse: {
            /** Calendar Id */
            calendar_id?: string | null;
            /**
             * Calendar Status
             * @enum {string}
             */
            calendar_status: "available" | "unavailable";
            /** Items */
            items: components["schemas"]["FrozenEquitySnapshot"][];
            /** Limit */
            limit: number;
            /** Offset */
            offset: number;
            /** Total */
            total: number;
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /**
         * HumanProtocolProposalRequest
         * @description Bounded exploratory choices; candidate parameters and accepted question stay pinned.
         */
        HumanProtocolProposalRequest: {
            /** Brief Payload Sha256 */
            brief_payload_sha256: string;
            /** Candidate Payload Sha256 */
            candidate_payload_sha256: string;
            /**
             * Claim Scope
             * @constant
             */
            claim_scope: "exploratory_single_backtest";
            /** Commission Per Order */
            commission_per_order: number;
            /**
             * Currency
             * @constant
             */
            currency: "USD";
            data_scope: components["schemas"]["BacktestDataScopeHandoff-Input"];
            /** Deterministic Seed */
            deterministic_seed: number;
            /** Idempotency Key */
            idempotency_key: string;
            /** Initial Cash */
            initial_cash: number;
            /** Max Bars */
            max_bars: number;
            /**
             * Max Runs
             * @constant
             */
            max_runs: 1;
            /** Slippage Bps */
            slippage_bps: number;
        };
        /**
         * HumanProtocolProposalResponse
         * @description Immutable unapproved proposal identity for the separate human review surface.
         */
        HumanProtocolProposalResponse: {
            /** Candidate Id */
            candidate_id: string;
            /** Design Digest */
            design_digest: string;
            /** Idempotent Replay */
            idempotent_replay: boolean;
            /**
             * Limitations
             * @default [
             *       "One single-symbol exploratory baseline backtest; no independent confirmation, optimization or training/test split is claimed.",
             *       "The proposal is unapproved. Human protocol approval and job submission are separate commands."
             *     ]
             */
            limitations: string[];
            /** Objective Id */
            objective_id: string;
            /** Proposal Id */
            proposal_id: string;
            /** Proposal Sha256 */
            proposal_sha256: string;
            /** Proposed By */
            proposed_by: string;
            /** Review Path */
            review_path: string;
            /**
             * Status
             * @default proposed
             * @constant
             */
            status: "proposed";
        };
        /**
         * HypothesisBriefHandoffContract
         * @description Digest-pinned canonical handoff for the three registered downstream roles.
         */
        HypothesisBriefHandoffContract: {
            /** Brief Id */
            brief_id: string;
            brief_ref: components["schemas"]["NextDecisionArtifactReference"];
            /** Decision Rules */
            decision_rules: {
                [key: string]: string;
            };
            /** Revision */
            revision: number;
            /** Target Roles */
            target_roles: ("Data Agent" | "Strategy Engineering Agent" | "Evaluation Agent")[];
        };
        /**
         * HypothesisBriefListResponse
         * @description Bounded latest revisions belonging to the authenticated scope owner.
         */
        HypothesisBriefListResponse: {
            /** Items */
            items: components["schemas"]["HypothesisBriefResponse"][];
            page: components["schemas"]["PageInfo"];
        };
        /**
         * HypothesisBriefRecord
         * @description Canonical revision with immutable identity and authenticated attribution.
         */
        HypothesisBriefRecord: {
            /** Actor */
            actor: string;
            /** Artifact Id */
            artifact_id: string;
            /**
             * Artifact Type
             * @constant
             */
            artifact_type: "hypothesis_card";
            /** Assumptions */
            assumptions: string[];
            /** Brief Id */
            brief_id: string;
            /** Data Requirements */
            data_requirements: components["schemas"]["HypothesisDataRequirementContract"][];
            /** Decision Rules */
            decision_rules: {
                [key: string]: string;
            };
            /** Expected Evidence */
            expected_evidence: string[];
            /** Falsifier */
            falsifier: string;
            /** Mechanism */
            mechanism: string;
            /** Question */
            question: string;
            /** Requested By */
            requested_by: string;
            /** Revision */
            revision: number;
            /** Risk Intent */
            risk_intent: string;
            scope: components["schemas"]["HypothesisScopeContract"];
            /**
             * Status
             * @enum {string}
             */
            status: "draft" | "proposed" | "accepted";
            /** Strategy Intent */
            strategy_intent: string;
            /** Supersedes Id */
            supersedes_id?: string | null;
        };
        /**
         * HypothesisBriefRequest
         * @description One explicit immutable revision; the server supplies human attribution.
         *
         *     A stable client-generated brief ID and revision identify retries. Acceptance
         *     requires the explicit accepted status and never authorizes an experiment.
         */
        HypothesisBriefRequest: {
            /** Assumptions */
            assumptions: string[];
            /** Brief Id */
            brief_id: string;
            /** Data Requirements */
            data_requirements: components["schemas"]["HypothesisDataRequirementContract"][];
            /** Decision Rules */
            decision_rules: {
                [key: string]: string;
            };
            /** Expected Evidence */
            expected_evidence: string[];
            /** Falsifier */
            falsifier: string;
            /** Mechanism */
            mechanism: string;
            /** Question */
            question: string;
            /** Revision */
            revision: number;
            /** Risk Intent */
            risk_intent: string;
            scope: components["schemas"]["HypothesisScopeContract"];
            /**
             * Status
             * @enum {string}
             */
            status: "draft" | "proposed" | "accepted";
            /** Strategy Intent */
            strategy_intent: string;
            /** Supersedes Id */
            supersedes_id?: string | null;
        };
        /**
         * HypothesisBriefResponse
         * @description Persisted revision and canonical handoff; no execution authority is implied.
         */
        HypothesisBriefResponse: {
            downstream_handoff: components["schemas"]["HypothesisBriefHandoffContract"];
            hypothesis_brief: components["schemas"]["HypothesisBriefRecord"];
            /**
             * Idempotent Replay
             * @default false
             */
            idempotent_replay: boolean;
        };
        /**
         * HypothesisDataRequirementContract
         * @description Bounded requirement for downstream Data, without claiming Data evidence.
         */
        HypothesisDataRequirementContract: {
            /** Asset Class */
            asset_class: string;
            /** End */
            end: string;
            /** Source */
            source?: string | null;
            /** Start */
            start: string;
            /** Symbols */
            symbols: string[];
            /** Timeframe */
            timeframe: string;
        };
        /**
         * HypothesisScopeContract
         * @description Transport projection of the Research-owned intended universe and window.
         */
        HypothesisScopeContract: {
            /** Asset Class */
            asset_class?: string | null;
            /** End */
            end: string;
            /**
             * Excluded Symbols
             * @default []
             */
            excluded_symbols: string[];
            /** Source Policy */
            source_policy?: string | null;
            /** Start */
            start: string;
            /**
             * Symbols
             * @default []
             */
            symbols: string[];
            /** Timeframe */
            timeframe: string;
            /** Universe */
            universe: string;
        };
        /**
         * ImplementationAdmissionRequest
         * @description Explicitly validate exactly the installed version the human inspected.
         */
        ImplementationAdmissionRequest: {
            /** Catalogue Version */
            catalogue_version: string;
            /** Expected Implementation Version Id */
            expected_implementation_version_id: string;
            /** Expected Source Hash */
            expected_source_hash: string;
            /** Idempotency Key */
            idempotency_key: string;
        };
        /**
         * ImplementationAdmissionResponse
         * @description Immutable owner-bound command receipt, with revalidated actual findings.
         */
        ImplementationAdmissionResponse: {
            /**
             * Admission Id
             * Format: uuid
             */
            admission_id: string;
            /**
             * Idempotent Replay
             * @default false
             */
            idempotent_replay: boolean;
            profile: components["schemas"]["MaintainedImplementationProfile"];
            /** Requested By */
            requested_by: string;
            /**
             * Status
             * @enum {string}
             */
            status: "admitted" | "blocked";
        };
        /**
         * ImplementationLineage
         * @description Exact admitted implementation and specification lineage for authoring.
         */
        ImplementationLineage: {
            /**
             * Decision
             * @enum {string}
             */
            decision: "exact_reuse" | "adaptation" | "new_authorship";
            /**
             * Implementation Kind
             * @enum {string}
             */
            implementation_kind: "strategy" | "risk_manager";
            /** Implementation Name */
            implementation_name: string;
            /** Implementation Validation Id */
            implementation_validation_id: string;
            /** Implementation Version */
            implementation_version: string;
            /** Implementation Version Id */
            implementation_version_id: string;
            /** Profile Id */
            profile_id: string;
            /** Source Hash */
            source_hash: string;
            /** Specification Id */
            specification_id?: string | null;
            validation_report: components["schemas"]["ImplementationValidationReport"];
        };
        /**
         * ImplementationValidationReport
         * @description Immutable admission evidence for one executable implementation.
         */
        ImplementationValidationReport: {
            /**
             * Blockers
             * @default []
             */
            blockers: string[];
            /**
             * Implementation Kind
             * @enum {string}
             */
            implementation_kind: "strategy" | "risk_manager";
            /** Implementation Version Id */
            implementation_version_id: string;
            /** Source Hash */
            source_hash: string;
            /**
             * Status
             * @enum {string}
             */
            status: "passed" | "blocked";
            /** Valid */
            valid: boolean;
            /** Validation Id */
            validation_id: string;
            /**
             * Warnings
             * @default []
             */
            warnings: string[];
        };
        /**
         * IndicatorSeriesPoint
         * @description One persisted indicator observation with producer-owned display semantics.
         */
        IndicatorSeriesPoint: {
            /**
             * Bar Ts
             * Format: date-time
             */
            bar_ts: string;
            /** Cycle Id */
            cycle_id?: string | null;
            /** Data Scope Id */
            data_scope_id?: string | null;
            /** Indicator Name */
            indicator_name: string;
            /** Pane */
            pane: string;
            /** Parameters Fingerprint */
            parameters_fingerprint?: string | null;
            /** Run Id */
            run_id: string;
            /** Scale Group */
            scale_group: string;
            /** Series Id */
            series_id: string;
            /** Series Kind */
            series_kind: string;
            /** Series Label */
            series_label: string;
            /** Session Id */
            session_id?: string | null;
            /** Signal Event Id */
            signal_event_id?: string | null;
            /** Signal Name */
            signal_name?: string | null;
            /** Strategy Id */
            strategy_id?: string | null;
            /** Strategy Version */
            strategy_version?: string | null;
            /** Symbol */
            symbol: string;
            /** Unit */
            unit: string;
            /** Value */
            value?: number | null;
            /** Variant Fingerprint */
            variant_fingerprint?: string | null;
        };
        /**
         * InitialPositionInput
         * @description Optional initial position included in a typed backtest definition.
         */
        InitialPositionInput: {
            /** Avg Price */
            avg_price?: number | null;
            /** Qty */
            qty: number;
            /** Symbol */
            symbol: string;
        };
        JsonValue: unknown;
        /**
         * LivenessResponse
         * @description Process-liveness response that makes no database or trading claim.
         */
        LivenessResponse: {
            /**
             * Service
             * @default trader-console-api
             * @constant
             */
            service: "trader-console-api";
            /**
             * Status
             * @default alive
             * @constant
             */
            status: "alive";
        };
        /**
         * MaintainedImplementationProfile
         * @description Current installed identity and actual retained admission findings.
         *
         *     A lineage is present only after canonical passed admission. The complete
         *     validator report contains its real fixture results, blockers and warnings;
         *     source bodies and installed filesystem locations never leave the server.
         */
        MaintainedImplementationProfile: {
            /**
             * Blockers
             * @default []
             */
            blockers: string[];
            /** Catalogue Version */
            catalogue_version: string;
            /**
             * Implementation Kind
             * @enum {string}
             */
            implementation_kind: "strategy" | "risk_manager";
            /** Implementation Version */
            implementation_version: string;
            /** Implementation Version Id */
            implementation_version_id: string;
            lineage?: components["schemas"]["ImplementationLineage"] | null;
            /** Name */
            name: string;
            /** Profile Id */
            profile_id: string;
            /** Source Hash */
            source_hash: string;
            /** Source Manifest Sha256 */
            source_manifest_sha256: string;
            /**
             * Status
             * @enum {string}
             */
            status: "unadmitted" | "admitted" | "blocked";
            /** Validation Report */
            validation_report?: {
                [key: string]: unknown;
            } | null;
        };
        /**
         * MaintainedImplementationsResponse
         * @description Finite server-maintained choices; discovery has no registration effects.
         */
        MaintainedImplementationsResponse: {
            /** Items */
            items: components["schemas"]["MaintainedImplementationProfile"][];
        };
        /**
         * MarketDataDiscovery
         * @description Explicit catalogue and provider-load capability for the dataset view.
         *
         *     A Console read model can prove which stored slices are visible, but that
         *     evidence is separate from a provider catalogue and from permission to run a
         *     bounded load. Keeping the states together in a typed object prevents the UI
         *     from treating one visible symbol as a complete provider universe.
         */
        MarketDataDiscovery: {
            /** Can Discover */
            can_discover: boolean;
            /** Can Load */
            can_load: boolean;
            /**
             * Catalogue Completeness
             * @enum {string}
             */
            catalogue_completeness: "complete" | "partial" | "stale" | "unavailable";
            /**
             * Catalogue Freshness
             * @enum {string}
             */
            catalogue_freshness: "fresh" | "stale" | "unknown";
            /**
             * Load Capability
             * @enum {string}
             */
            load_capability: "load_capable" | "discover_only" | "unavailable";
            /** Provider */
            provider: string;
            /** Reason */
            reason?: string | null;
        };
        /**
         * MarketDataEvidenceResponse
         * @description Qualified Data manifest and quality evidence for one exact scope.
         */
        MarketDataEvidenceResponse: {
            /** Coverage */
            coverage?: {
                [key: string]: unknown;
            };
            /** Evidence Reason */
            evidence_reason: string;
            /**
             * Findings
             * @default []
             */
            findings: string[];
            manifest?: components["schemas"]["DataEvidenceArtifact"] | null;
            /**
             * Provenance
             * @default []
             */
            provenance: string[];
            /** Provider */
            provider?: string | null;
            quality?: components["schemas"]["DataEvidenceArtifact"] | null;
            scope: components["schemas"]["DataEvidenceScope"];
            /** Source Policy */
            source_policy?: string | null;
            /**
             * State
             * @enum {string}
             */
            state: "complete" | "partial" | "stale" | "warning" | "unavailable" | "empty";
            /**
             * Warnings
             * @default []
             */
            warnings: string[];
        };
        /**
         * MarketDataset
         * @description One available symbol/timeframe/source data slice.
         */
        MarketDataset: {
            /**
             * Asset Class
             * @constant
             */
            asset_class: "stock";
            /** Bar Count */
            bar_count: number;
            /** First Ts */
            first_ts?: string | null;
            /** Last Ts */
            last_ts?: string | null;
            /** Source */
            source?: string | null;
            /** Symbol */
            symbol: string;
            /** Timeframe */
            timeframe: string;
        };
        /**
         * MarketDatasetsResponse
         * @description Available market-data slices with bounded pagination.
         */
        MarketDatasetsResponse: {
            discovery?: components["schemas"]["MarketDataDiscovery"];
            /** Items */
            items: components["schemas"]["MarketDataset"][];
            page: components["schemas"]["PageInfo"];
        };
        /**
         * NamedExperiment
         * @description Scoped, authenticated owner metadata independent of each run's data scope.
         */
        NamedExperiment: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Experiment Id
             * Format: uuid
             */
            experiment_id: string;
            /** Idempotency Key */
            idempotency_key: string;
            /** Name */
            name: string;
            /** Owner */
            owner: string;
            /** Question */
            question?: string | null;
            /** Revision */
            revision: number;
            /** Scope Id */
            scope_id: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * NamedExperimentCreate
         * @description Create one generated experiment identity or replay an exact creation request.
         */
        NamedExperimentCreate: {
            /** Idempotency Key */
            idempotency_key: string;
            /** Name */
            name: string;
            /** Question */
            question?: string | null;
        };
        /**
         * NamedExperimentEdit
         * @description Replace editable metadata only if the supplied revision remains current.
         */
        NamedExperimentEdit: {
            /** Expected Revision */
            expected_revision: number;
            /** Name */
            name: string;
            /** Question */
            question?: string | null;
        };
        /**
         * NamedExperimentsResponse
         * @description Bounded owner-filtered page of named experiments.
         */
        NamedExperimentsResponse: {
            /** Items */
            items: components["schemas"]["NamedExperiment"][];
            page: components["schemas"]["PageInfo"];
        };
        /**
         * NextDecisionArtifactReference
         * @description Exact canonical artifact identity cited by a human next decision.
         */
        NextDecisionArtifactReference: {
            /** Artifact Id */
            artifact_id: string;
            /** Artifact Type */
            artifact_type: string;
            /** Domain Owner */
            domain_owner: string;
            /** Metadata */
            metadata?: {
                [key: string]: unknown;
            };
            /** Uri */
            uri: string;
        };
        /**
         * NextResearchDecisionRecord
         * @description Stored human next-decision revision returned by Console.
         */
        NextResearchDecisionRecord: {
            /** Artifact Id */
            artifact_id: string;
            /**
             * Artifact Type
             * @constant
             */
            artifact_type: "research_next_decision";
            /** Assumptions */
            assumptions: {
                [key: string]: unknown;
            };
            blocked_evidence?: components["schemas"]["BlockedEvidenceBasisContract"] | null;
            data_ref: components["schemas"]["NextDecisionArtifactReference"];
            /**
             * Decided At
             * Format: date-time
             */
            decided_at: string;
            /** Decision Digest */
            decision_digest: string;
            /** Decision Id */
            decision_id: string;
            /** Implementation Refs */
            implementation_refs: components["schemas"]["NextDecisionArtifactReference"][];
            /** Limitations */
            limitations: string[];
            next_experiment?: components["schemas"]["BoundedNextExperimentContract"] | null;
            /** Operator */
            operator: string;
            /**
             * Outcome
             * @enum {string}
             */
            outcome: "reject" | "refine" | "continue";
            /** Rationale */
            rationale: string;
            /** Review Refs */
            review_refs: components["schemas"]["NextDecisionArtifactReference"][];
            /** Revision */
            revision: number;
            session_review?: components["schemas"]["SessionReviewLinkContract"] | null;
            source_run_ref: components["schemas"]["NextDecisionArtifactReference"];
            /** Supersedes Artifact Id */
            supersedes_artifact_id?: string | null;
        };
        /**
         * NextResearchDecisionRequest
         * @description Human command for recording one immutable next-decision revision.
         */
        NextResearchDecisionRequest: {
            /** Assumptions */
            assumptions?: {
                [key: string]: unknown;
            };
            blocked_evidence?: components["schemas"]["BlockedEvidenceBasisContract"] | null;
            data_ref: components["schemas"]["NextDecisionArtifactReference"];
            /** Decision Id */
            decision_id: string;
            /** Implementation Refs */
            implementation_refs: components["schemas"]["NextDecisionArtifactReference"][];
            /** Limitations */
            limitations: string[];
            next_experiment?: components["schemas"]["BoundedNextExperimentContract"] | null;
            /**
             * Outcome
             * @enum {string}
             */
            outcome: "reject" | "refine" | "continue";
            /** Rationale */
            rationale: string;
            /** Review Refs */
            review_refs: components["schemas"]["NextDecisionArtifactReference"][];
            /**
             * Revision
             * @default 1
             */
            revision: number;
            session_review?: components["schemas"]["SessionReviewLinkContract"] | null;
            source_run_ref: components["schemas"]["NextDecisionArtifactReference"];
            /** Supersedes Artifact Id */
            supersedes_artifact_id?: string | null;
        };
        /**
         * NextResearchDecisionsResponse
         * @description Bounded next-decision history for one reviewed run.
         */
        NextResearchDecisionsResponse: {
            /** Items */
            items: components["schemas"]["NextResearchDecisionRecord"][];
            page: components["schemas"]["PageInfo"];
        };
        /**
         * NumericalExampleResult
         * @description One worked meaning example calculated from a named proposal variant.
         */
        NumericalExampleResult: {
            /** Inputs */
            inputs: {
                [key: string]: string | null;
            };
            /** Name */
            name: string;
            /** Raw */
            raw: string | null;
            /** Score */
            score: string | null;
            /**
             * Status
             * @enum {string}
             */
            status: "available" | "unavailable";
        };
        /**
         * ObservedAgentActivity
         * @description Latest public event for one runtime role in this exact active session.
         */
        ObservedAgentActivity: {
            /**
             * Observed At
             * Format: date-time
             */
            observed_at: string;
            /** Role */
            role: string;
            /**
             * Stage
             * @enum {string}
             */
            stage: "working" | "model_failed" | "tool_started" | "tool_completed" | "tool_failed" | "returned";
            /** Tool Name */
            tool_name?: string | null;
        };
        /**
         * PageInfo
         * @description Bounded pagination evidence returned with collection resources.
         */
        PageInfo: {
            /** Has More */
            has_more: boolean;
            /** Limit */
            limit: number;
            /** Offset */
            offset: number;
            /** Total */
            total: number;
        };
        /**
         * PaperDataFreshness
         * @description Aggregate market-data freshness with explicit missing/stale states.
         */
        PaperDataFreshness: {
            /**
             * Checked At
             * Format: date-time
             */
            checked_at: string;
            evidence: components["schemas"]["RuntimeEvidence"];
            /**
             * Items
             * @default []
             */
            items: components["schemas"]["PaperFreshnessItem"][];
            /**
             * Missing Count
             * @default 0
             */
            missing_count: number;
            /**
             * Stale Count
             * @default 0
             */
            stale_count: number;
            /**
             * Status
             * @enum {string}
             */
            status: "available" | "partial" | "stale" | "unavailable" | "out_of_scope";
        };
        /**
         * PaperFill
         * @description One persisted fill evidence row.
         */
        PaperFill: {
            /** Client Order Id */
            client_order_id?: string | null;
            /** Fee Amount */
            fee_amount?: number | null;
            /** Fill Price */
            fill_price?: number | null;
            /** Fill Qty */
            fill_qty?: number | null;
            /** Fill Ts */
            fill_ts?: string | null;
            /** Slippage Amount */
            slippage_amount?: number | null;
        };
        /**
         * PaperFills
         * @description Bounded fills projection with partial-history qualification.
         */
        PaperFills: {
            evidence: components["schemas"]["RuntimeEvidence"];
            /**
             * Items
             * @default []
             */
            items: components["schemas"]["PaperFill"][];
        };
        /**
         * PaperFreshnessItem
         * @description Freshness evidence for one observed market-data stream.
         */
        PaperFreshnessItem: {
            /** Age Seconds */
            age_seconds?: number | null;
            /**
             * Asset Class
             * @constant
             */
            asset_class: "stock";
            /** Latest Ts */
            latest_ts?: string | null;
            /** Stale */
            stale: boolean;
            /** Symbol */
            symbol: string;
            /** Timeframe */
            timeframe: string;
        };
        /**
         * PaperHaltState
         * @description Operator halt state, or an explicit unavailable qualification.
         */
        PaperHaltState: {
            evidence: components["schemas"]["RuntimeEvidence"];
            /** Halted */
            halted?: boolean | null;
            /** Reason */
            reason?: string | null;
            /** Updated At */
            updated_at?: string | null;
        };
        /**
         * PaperIncident
         * @description Actionable issue derived from published runtime evidence.
         */
        PaperIncident: {
            /** Code */
            code: string;
            /** Message */
            message: string;
            /** Observed At */
            observed_at?: string | null;
            /**
             * Severity
             * @enum {string}
             */
            severity: "warning" | "error";
        };
        /**
         * PaperOpenOrder
         * @description One latest non-terminal local order lifecycle state.
         */
        PaperOpenOrder: {
            /** Broker Order Id */
            broker_order_id?: string | null;
            /** Client Order Id */
            client_order_id: string;
            /** Created At */
            created_at?: string | null;
            /** Order Type */
            order_type?: string | null;
            /** Qty */
            qty?: number | null;
            /** Rejection Reason */
            rejection_reason?: string | null;
            /** Side */
            side?: string | null;
            /** Status */
            status: string;
            /** Symbol */
            symbol?: string | null;
        };
        /**
         * PaperOperatorCommandRecord
         * @description Durable audit receipt for one authorized paper-runtime command.
         */
        PaperOperatorCommandRecord: {
            /** Accepted At */
            accepted_at?: string | null;
            /** Admission Id */
            admission_id: string;
            /**
             * Command
             * @enum {string}
             */
            command: "start" | "pause" | "stop" | "set_halt" | "clear_halt" | "reconcile";
            /** Command Id */
            command_id: string;
            /** Completed At */
            completed_at?: string | null;
            /** Idempotency Key */
            idempotency_key: string;
            /** Outcome Code */
            outcome_code?: string | null;
            /** Outcome Message */
            outcome_message?: string | null;
            /** Reason */
            reason?: string | null;
            /**
             * Requested At
             * Format: date-time
             */
            requested_at: string;
            /** Requested By */
            requested_by: string;
            /** Scope Id */
            scope_id: string;
            /**
             * Status
             * @enum {string}
             */
            status: "requested" | "accepted" | "completed" | "rejected" | "ambiguous" | "failed";
        };
        /**
         * PaperOperatorCommandRequest
         * @description Human-requested paper-runtime command.
         *
         *     The admission identity is always supplied by the caller and checked against
         *     the server-owned paper scope before a command is persisted. Scope identity,
         *     broker configuration, and command outcome remain server-owned.
         */
        PaperOperatorCommandRequest: {
            /** Admission Id */
            admission_id: string;
            /**
             * Command
             * @enum {string}
             */
            command: "start" | "pause" | "stop" | "set_halt" | "clear_halt" | "reconcile";
            /** Idempotency Key */
            idempotency_key: string;
            /** Reason */
            reason?: string | null;
        };
        /**
         * PaperOperatorCommandsResponse
         * @description Bounded command-audit history for one paper scope.
         */
        PaperOperatorCommandsResponse: {
            /** Items */
            items: components["schemas"]["PaperOperatorCommandRecord"][];
            page: components["schemas"]["PageInfo"];
        };
        /**
         * PaperOrders
         * @description Bounded open-order evidence and its freshness qualifier.
         */
        PaperOrders: {
            evidence: components["schemas"]["RuntimeEvidence"];
            /**
             * Items
             * @default []
             */
            items: components["schemas"]["PaperOpenOrder"][];
            /**
             * Stale Count
             * @default 0
             */
            stale_count: number;
        };
        /**
         * PaperPortfolio
         * @description Cash and position snapshot read from published runtime evidence.
         */
        PaperPortfolio: {
            /** Asof Ts */
            asof_ts?: string | null;
            /** Cash */
            cash?: number | null;
            evidence: components["schemas"]["RuntimeEvidence"];
            /**
             * Positions
             * @default []
             */
            positions: components["schemas"]["PaperPosition"][];
        };
        /**
         * PaperPosition
         * @description One broker-backed position snapshot.
         */
        PaperPosition: {
            /** Asof Ts */
            asof_ts?: string | null;
            /** Avg Price */
            avg_price?: number | null;
            /** Qty */
            qty: number;
            /** Symbol */
            symbol: string;
        };
        /**
         * PaperReconciliation
         * @description Broker reconciliation state without inventing an attempt record.
         */
        PaperReconciliation: {
            /**
             * Attempts
             * @default []
             */
            attempts: components["schemas"]["PaperReconciliationAttempt"][];
            evidence: components["schemas"]["RuntimeEvidence"];
            /** Last Attempt At */
            last_attempt_at?: string | null;
            /** Message */
            message?: string | null;
            /**
             * Status
             * @enum {string}
             */
            status: "reconciled" | "required" | "failed" | "unavailable";
        };
        /**
         * PaperReconciliationAttempt
         * @description One bounded reconciliation attempt when a producer publishes it.
         */
        PaperReconciliationAttempt: {
            /** Attempt Id */
            attempt_id: string;
            /** Attempted At */
            attempted_at?: string | null;
            /** Message */
            message?: string | null;
            /** Status */
            status: string;
        };
        /**
         * PaperRiskOutcomes
         * @description Risk outcome counts for the latest paper runtime.
         */
        PaperRiskOutcomes: {
            /**
             * Approved Count
             * @default 0
             */
            approved_count: number;
            /**
             * Blocked Count
             * @default 0
             */
            blocked_count: number;
            /**
             * Evaluated Count
             * @default 0
             */
            evaluated_count: number;
            evidence: components["schemas"]["RuntimeEvidence"];
            /**
             * Rejected Count
             * @default 0
             */
            rejected_count: number;
            /**
             * Transformed Count
             * @default 0
             */
            transformed_count: number;
        };
        /**
         * PaperRuntimeHealth
         * @description Derived health classification with reasons and evidence freshness.
         */
        PaperRuntimeHealth: {
            /**
             * Checked At
             * Format: date-time
             */
            checked_at: string;
            evidence: components["schemas"]["RuntimeEvidence"];
            /**
             * Reasons
             * @default []
             */
            reasons: string[];
            /**
             * Status
             * @enum {string}
             */
            status: "healthy" | "degraded" | "unhealthy" | "unavailable";
        };
        /**
         * PaperRuntimeOperations
         * @description Read-only paper operations projection for the Console workspace.
         */
        PaperRuntimeOperations: {
            broker_account_binding: components["schemas"]["BrokerAccountBinding"];
            /** Broker Account Display Label */
            broker_account_display_label?: string | null;
            /**
             * Broker Identity Verified
             * @default false
             */
            broker_identity_verified: boolean;
            data_freshness: components["schemas"]["PaperDataFreshness"];
            fills: components["schemas"]["PaperFills"];
            /**
             * Generated At
             * Format: date-time
             */
            generated_at: string;
            halt: components["schemas"]["PaperHaltState"];
            health: components["schemas"]["PaperRuntimeHealth"];
            /**
             * Incidents
             * @default []
             */
            incidents: components["schemas"]["PaperIncident"][];
            open_orders: components["schemas"]["PaperOrders"];
            portfolio: components["schemas"]["PaperPortfolio"];
            reconciliation: components["schemas"]["PaperReconciliation"];
            risk: components["schemas"]["PaperRiskOutcomes"];
            /** Scope Id */
            scope_id: string;
            session: components["schemas"]["PaperRuntimeSession"];
        };
        /**
         * PaperRuntimeSession
         * @description Latest paper session identity and lifecycle evidence.
         */
        PaperRuntimeSession: {
            /** Error Message */
            error_message?: string | null;
            evidence: components["schemas"]["RuntimeEvidence"];
            /** Finished At */
            finished_at?: string | null;
            /** Mode */
            mode?: string | null;
            /** Session Id */
            session_id?: string | null;
            /** Started At */
            started_at?: string | null;
            /** Status */
            status?: string | null;
            /** Strategy Id */
            strategy_id?: string | null;
            /**
             * Symbols
             * @default []
             */
            symbols: string[];
            /** Timeframe */
            timeframe?: string | null;
        };
        /**
         * PreflightIssue
         * @description Actionable field-level preflight failure or warning.
         */
        PreflightIssue: {
            /** Code */
            code: string;
            /** Message */
            message: string;
            /** Path */
            path: string;
            /**
             * Severity
             * @enum {string}
             */
            severity: "error" | "warning";
        };
        /**
         * ProtocolDecisionReceipt
         * @description Durable decision on exactly one proposal without execution authority.
         */
        ProtocolDecisionReceipt: {
            /**
             * Decided At
             * Format: date-time
             */
            decided_at: string;
            /**
             * Decision
             * @enum {string}
             */
            decision: "approve" | "deny" | "revise";
            /** Decision Id */
            decision_id: string;
            /** Operator Id */
            operator_id: string;
            pins: components["schemas"]["ProtocolReviewPins"];
            /** Proposal Id */
            proposal_id: string;
            /** Protocol Id */
            protocol_id: string | null;
            /** Protocol Sha256 */
            protocol_sha256: string | null;
            /** Rationale */
            rationale: string;
        };
        /**
         * ProtocolDecisionRequest
         * @description An explicit owner decision; revision requests never carry replacement design.
         */
        ProtocolDecisionRequest: {
            /**
             * Decision
             * @enum {string}
             */
            decision: "approve" | "deny" | "revise";
            /** Design Digest */
            design_digest: string;
            /** Idempotency Key */
            idempotency_key: string;
            /** Proposal Sha256 */
            proposal_sha256: string;
            /** Rationale */
            rationale: string;
            /** Session Digest */
            session_digest?: string | null;
            /** Session Id */
            session_id?: string | null;
        };
        /**
         * ProtocolReviewPins
         * @description Exact proposal and optional canonical session identity seen by the human.
         */
        ProtocolReviewPins: {
            /** Design Digest */
            design_digest: string;
            /** Proposal Sha256 */
            proposal_sha256: string;
            /** Session Digest */
            session_digest?: string | null;
            /** Session Id */
            session_id?: string | null;
        };
        /**
         * ProtocolReviewResponse
         * @description Prospective design and immutable decision; referenced artifact bodies stay sealed.
         */
        ProtocolReviewResponse: {
            decision?: components["schemas"]["ProtocolDecisionReceipt"] | null;
            /** Design */
            design: {
                [key: string]: components["schemas"]["JsonValue"];
            };
            /**
             * Limitations
             * @default [
             *       "Approval does not execute an experiment or establish scientific validity.",
             *       "A revision request requires a new proposal and a separate human approval."
             *     ]
             */
            limitations: string[];
            /** Objective Id */
            objective_id: string;
            /** Owner Id */
            owner_id: string;
            /**
             * Permitted Decisions
             * @default []
             */
            permitted_decisions: ("approve" | "deny" | "revise")[];
            pins: components["schemas"]["ProtocolReviewPins"];
            /** Proposal Id */
            proposal_id: string;
            /** Protocol Id */
            protocol_id: string;
        };
        /**
         * PublicIntent
         * @description Explicit human intent; it is never inferred from a phrase matcher.
         * @enum {string}
         */
        PublicIntent: "explain" | "propose" | "authorize" | "execute" | "check_retained" | "answer" | "revise" | "stop" | "explore" | "defer" | "decline";
        /**
         * PublicSnapshot
         * @description Bounded explanation basis, labelled with the revision actually observed.
         */
        PublicSnapshot: {
            /** Active Attempt Id */
            active_attempt_id: string | null;
            attempt_status: components["schemas"]["AttemptStatus"] | null;
            /** Last Turn Sequence */
            last_turn_sequence: number;
            /** Revision */
            revision: number;
            selected: components["schemas"]["ConversationContext-Output"];
        };
        /**
         * PublicTurn
         * @description Immutable public history, including genuine role and attempt attribution.
         */
        PublicTurn: {
            /** Actor */
            actor: string;
            /** Attempt Id */
            attempt_id?: string | null;
            /** Book Links */
            book_links?: components["schemas"]["BookLink"][];
            context: components["schemas"]["ConversationContext-Output"];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Delegation Id */
            delegation_id?: string | null;
            /** In Reply To Turn Id */
            in_reply_to_turn_id?: string | null;
            intent: components["schemas"]["PublicIntent"] | null;
            /** Operation Key */
            operation_key: string;
            question?: components["schemas"]["QuestionReference"] | null;
            /** Revision */
            revision: number;
            /** Role */
            role: string;
            /** Sequence */
            sequence: number;
            snapshot?: components["schemas"]["PublicSnapshot"] | null;
            /** Text */
            text: string;
            /** Turn Id */
            turn_id: string;
        };
        /**
         * QuestionReference
         * @description Identity of an actual specialist question, not authority to answer it.
         *
         *     Attributes:
         *         asked_against_revision: Conversation revision observed by its specialist.
         *         owner_role: Actual delegated role, kept separate from the Coordinator.
         */
        QuestionReference: {
            /**
             * Alternatives
             * @default []
             */
            alternatives: string[];
            /** Asked Against Revision */
            asked_against_revision: number;
            /** Delegation Id */
            delegation_id: string;
            /** Owner Role */
            owner_role: string;
            /** Question Id */
            question_id: string;
            /** Unresolved Field */
            unresolved_field: string;
        };
        /**
         * ReadinessResponse
         * @description Database readiness without trading-health or IAM claims.
         */
        ReadinessResponse: {
            /** Contract Version */
            contract_version?: number | null;
            /**
             * Issues
             * @default []
             */
            issues: string[];
            /** Scope Id */
            scope_id: string;
            /**
             * Status
             * @enum {string}
             */
            status: "ready" | "unavailable";
        };
        /**
         * ResourceRecord
         * @description Typed identity plus producer fields for a run-detail projection.
         */
        ResourceRecord: {
            /** Experiment Id */
            experiment_id?: string | null;
            /** Experiment Run Id */
            experiment_run_id?: string | null;
            /** Run Id */
            run_id?: string | null;
        } & {
            [key: string]: unknown;
        };
        /**
         * ReviewEvidence
         * @description One producer-owned review artifact or an explicit missing-state receipt.
         *
         *     The Console presents producer claims and limitations; it never calculates a
         *     statistical verdict or promotes optimisation output to independent evidence.
         */
        ReviewEvidence: {
            /** Artifact Id */
            artifact_id?: string | null;
            /** Artifact Type */
            artifact_type?: string | null;
            /**
             * Blockers
             * @default []
             */
            blockers: string[];
            /** Branch Id */
            branch_id?: string | null;
            /** Claim Scope */
            claim_scope?: {
                [key: string]: unknown;
            };
            /**
             * Data Roles
             * @default []
             */
            data_roles: ({
                [key: string]: unknown;
            } | string)[];
            /** Domain Owner */
            domain_owner?: string | null;
            /**
             * Evidence Kind
             * @enum {string}
             */
            evidence_kind: "evaluation" | "multiple_testing" | "adversarial";
            /** Graph Digest */
            graph_digest?: string | null;
            /**
             * Independent Confirmation
             * @default false
             */
            independent_confirmation: boolean;
            /**
             * Limitations
             * @default []
             */
            limitations: string[];
            /** Node Key */
            node_key?: string | null;
            /** Origin Kind */
            origin_kind?: ("independent_review" | "optimization" | "diagnostic") | null;
            /** Producer Tool */
            producer_tool?: string | null;
            /** Reason */
            reason: string;
            /** Revision */
            revision?: number | null;
            /** Schema Version */
            schema_version?: string | null;
            /** Session Digest */
            session_digest?: string | null;
            /** Session Id */
            session_id?: string | null;
            /** Source Hash */
            source_hash?: string | null;
            /**
             * Status
             * @enum {string}
             */
            status: "complete" | "partial" | "negative" | "missing" | "incompatible" | "stale" | "blocked";
        };
        /**
         * RiskCompositionEntry
         * @description One ordered manager in the producer-published risk composition.
         */
        RiskCompositionEntry: {
            /** Catalogue Version */
            catalogue_version: string;
            /** Composition Fingerprint */
            composition_fingerprint: string;
            /** Manager Id */
            manager_id: string;
            /** Manager Position */
            manager_position: number;
            /** Manager Type */
            manager_type: string;
            /** Parameters */
            parameters?: {
                [key: string]: unknown;
            };
            /** Run Id */
            run_id: string;
            /** Session Id */
            session_id?: string | null;
        };
        /**
         * RiskDecision
         * @description One ordered per-manager risk decision with transformation evidence.
         */
        RiskDecision: {
            /** After Order */
            after_order?: {
                [key: string]: unknown;
            } | null;
            /** After Qty */
            after_qty?: number | null;
            /** Before Order */
            before_order?: {
                [key: string]: unknown;
            };
            /** Before Qty */
            before_qty?: number | null;
            /** Client Order Id */
            client_order_id?: string | null;
            /** Composition Fingerprint */
            composition_fingerprint: string;
            /** Cycle Id */
            cycle_id: string;
            /**
             * Decision Ts
             * Format: date-time
             */
            decision_ts: string;
            /** Manager Id */
            manager_id: string;
            /** Manager Position */
            manager_position: number;
            /** Manager Type */
            manager_type: string;
            /**
             * Outcome
             * @enum {string}
             */
            outcome: "approved" | "transformed" | "rejected";
            /** Reason Code */
            reason_code: string;
            /** Risk Decision Id */
            risk_decision_id: string;
            /** Run Id */
            run_id: string;
            /** Session Id */
            session_id?: string | null;
        };
        /**
         * RiskDecisionsResponse
         * @description A bounded, filterable page of manager decisions for one run.
         */
        RiskDecisionsResponse: {
            /** Items */
            items: components["schemas"]["RiskDecision"][];
            page: components["schemas"]["PageInfo"];
        };
        /**
         * RiskSummary
         * @description Bounded risk evidence counts for one run.
         */
        RiskSummary: {
            /** Approved Count */
            approved_count: number;
            /** Blocked Count */
            blocked_count: number;
            /** Composition Fingerprint */
            composition_fingerprint?: string | null;
            /** Evaluated Count */
            evaluated_count: number;
            /** Rejected Count */
            rejected_count: number;
            /**
             * Risk Evidence Status
             * @enum {string}
             */
            risk_evidence_status: "recorded" | "unavailable";
            /** Run Id */
            run_id: string;
            /** Transformed Count */
            transformed_count: number;
        };
        /**
         * RunChartBoundary
         * @description An actual producer observation at an ordered domain boundary.
         */
        RunChartBoundary: {
            /** Point Index */
            point_index: number;
            /** Ts */
            ts: string | null;
        };
        /**
         * RunChartCoverage
         * @description Full-domain and selected-range coverage for deterministic chart reduction.
         */
        RunChartCoverage: {
            full_end: components["schemas"]["RunChartBoundary"] | null;
            full_start: components["schemas"]["RunChartBoundary"] | null;
            /** Max Points */
            max_points: number;
            range_end: components["schemas"]["RunChartBoundary"] | null;
            range_start: components["schemas"]["RunChartBoundary"] | null;
            /**
             * Reduction
             * @default bucket_first_last_extrema
             * @constant
             */
            reduction: "bucket_first_last_extrema";
            /** Returned Count */
            returned_count: number;
            /** Series Extrema */
            series_extrema: {
                [key: string]: components["schemas"]["RunChartExtrema"];
            };
            /** Source Count */
            source_count: number;
            /** Source Total */
            source_total: number;
        };
        /**
         * RunChartExtrema
         * @description Exact extrema of a displayed series over the requested source range.
         */
        RunChartExtrema: {
            /** Max */
            max: number | null;
            /** Min */
            min: number | null;
        };
        /**
         * RunChartPoint
         * @description An unmodified source observation selected for bounded chart display.
         *
         *     Segment counters increase at null values or missing timestamps before reduction.
         *     A renderer must break a series when its counter changes, including when the
         *     missing observations themselves are absent from the reduced response.
         */
        RunChartPoint: {
            /** Benchmark Drawdown */
            benchmark_drawdown: number | null;
            /** Benchmark Equity */
            benchmark_equity: number | null;
            /** Benchmark Normalized */
            benchmark_normalized: number | null;
            /** Point Index */
            point_index: number;
            /** Run Id */
            run_id: string;
            /** Segments */
            segments: {
                [key: string]: number;
            };
            /** Strategy Drawdown */
            strategy_drawdown: number | null;
            /** Strategy Equity */
            strategy_equity: number | null;
            /** Strategy Normalized */
            strategy_normalized: number | null;
            /** Ts */
            ts: string | null;
        };
        /**
         * RunChartResponse
         * @description Bounded synchronized equity, growth and drawdown observations for one run.
         */
        RunChartResponse: {
            coverage: components["schemas"]["RunChartCoverage"];
            /** Points */
            points: components["schemas"]["RunChartPoint"][];
            /** Run Id */
            run_id: string;
        };
        /**
         * RunDetail
         * @description Published evidence for one backtest run, grouped by projection.
         */
        RunDetail: {
            assumptions?: components["schemas"]["ResourceRecord"] | null;
            /**
             * Comparison Curves
             * @default []
             */
            comparison_curves: components["schemas"]["ResourceRecord"][];
            comparison_summary?: components["schemas"]["ResourceRecord"] | null;
            /**
             * Equity Curve
             * @default []
             */
            equity_curve: components["schemas"]["ResourceRecord"][];
            evidence_coverage?: components["schemas"]["ResourceRecord"] | null;
            exposure?: components["schemas"]["ResourceRecord"] | null;
            /**
             * Fills
             * @default []
             */
            fills: {
                [key: string]: unknown;
            }[];
            /**
             * Indicator Series
             * @default []
             */
            indicator_series: components["schemas"]["IndicatorSeriesPoint"][];
            /**
             * Orders
             * @default []
             */
            orders: {
                [key: string]: unknown;
            }[];
            performance?: components["schemas"]["ResourceRecord"] | null;
            /**
             * Positions
             * @default []
             */
            positions: components["schemas"]["ResourceRecord"][];
            /**
             * Provenance
             * @default []
             */
            provenance: components["schemas"]["ResourceRecord"][];
            /**
             * Review Evidence
             * @default []
             */
            review_evidence: components["schemas"]["ReviewEvidence"][];
            /**
             * Risk Composition
             * @default []
             */
            risk_composition: components["schemas"]["RiskCompositionEntry"][];
            /**
             * Risk Decisions
             * @default []
             */
            risk_decisions: components["schemas"]["RiskDecision"][];
            risk_summary?: components["schemas"]["RiskSummary"] | null;
            run: components["schemas"]["ExperimentRunSummary"];
            scope?: components["schemas"]["ResourceRecord"] | null;
            /** Section Coverage */
            section_coverage?: {
                [key: string]: components["schemas"]["RunSectionCoverage"];
            };
            /**
             * Signal Markers
             * @default []
             */
            signal_markers: components["schemas"]["SignalMarker"][];
            /**
             * Signals
             * @default []
             */
            signals: {
                [key: string]: unknown;
            }[];
            /**
             * Trades
             * @default []
             */
            trades: components["schemas"]["ResourceRecord"][];
            /**
             * Warnings
             * @default []
             */
            warnings: components["schemas"]["ResourceRecord"][];
        };
        /**
         * RunObservation
         * @description One immutable owner observation with the execution's actual run identity at write.
         */
        RunObservation: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Execution Id
             * Format: uuid
             */
            execution_id: string;
            /**
             * Experiment Id
             * Format: uuid
             */
            experiment_id: string;
            /** Idempotency Key */
            idempotency_key: string;
            /** Next Action */
            next_action: string | null;
            /** Observation */
            observation: string;
            /**
             * Observation Id
             * Format: uuid
             */
            observation_id: string;
            /** Owner */
            owner: string;
            /** Run Id */
            run_id: string | null;
            /** Scope Id */
            scope_id: string;
        };
        /**
         * RunObservationCreate
         * @description Append human prose only if the displayed execution/run identity still matches.
         */
        RunObservationCreate: {
            /** Expected Run Id */
            expected_run_id: string | null;
            /** Idempotency Key */
            idempotency_key: string;
            /** Next Action */
            next_action?: string | null;
            /** Observation */
            observation: string;
        };
        /**
         * RunObservationsResponse
         * @description Bounded notes and current command identity, including failures without published runs.
         */
        RunObservationsResponse: {
            execution: components["schemas"]["BacktestExecutionRecord"];
            /** Items */
            items: components["schemas"]["RunObservation"][];
            page: components["schemas"]["PageInfo"];
        };
        /**
         * RunSectionCoverage
         * @description Coverage of an ancillary prefix; unknown totals remain explicitly null.
         */
        RunSectionCoverage: {
            /** Has More */
            has_more: boolean;
            /** Limit */
            limit: number;
            /** Returned Count */
            returned_count: number;
            /** Source Total */
            source_total?: number | null;
        };
        /**
         * RunTradesResponse
         * @description An exact ordered fill page with its complete source count.
         */
        RunTradesResponse: {
            /** Items */
            items: components["schemas"]["ResourceRecord"][];
            page: components["schemas"]["PageInfo"];
            /** Run Id */
            run_id: string;
        };
        /**
         * RuntimeEvidence
         * @description Evidence qualifier attached to every paper-runtime read model.
         */
        RuntimeEvidence: {
            /** Observed At */
            observed_at?: string | null;
            /** Reason */
            reason?: string | null;
            /** Source */
            source: string;
            /**
             * Status
             * @enum {string}
             */
            status: "available" | "partial" | "stale" | "unavailable" | "out_of_scope";
        };
        /**
         * SavedComparisonView
         * @description Durable definition with server-owned identity and revision.
         */
        SavedComparisonView: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            definition: components["schemas"]["ComparisonViewDefinition"];
            /**
             * Definition Version
             * @default 1
             * @constant
             */
            definition_version: 1;
            /** Experiment Id */
            experiment_id: string;
            /** Revision */
            revision: number;
            /** Scope Id */
            scope_id: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /**
             * View Id
             * Format: uuid
             */
            view_id: string;
        };
        /**
         * SavedDataScope
         * @description Immutable scope identity plus revalidated evidence state.
         */
        SavedDataScope: {
            /**
             * Asset Class
             * @constant
             */
            asset_class: "stock";
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Created By */
            created_by: string;
            /**
             * End
             * Format: date-time
             */
            end: string;
            /** Evidence Reason */
            evidence_reason?: string | null;
            evidence_status: components["schemas"]["DataScopeEvidenceStatus"];
            /** Fingerprint */
            fingerprint: string;
            /** Idempotency Key */
            idempotency_key: string;
            /** Interval */
            interval: string;
            /** Manifest Artifact Id */
            manifest_artifact_id: string;
            /** Name */
            name: string;
            /** Qualification Id */
            qualification_id?: string | null;
            /** Quality Artifact Id */
            quality_artifact_id: string;
            /** Research Role */
            research_role: string;
            /**
             * Revision
             * @default 1
             * @constant
             */
            revision: 1;
            /**
             * Saved Scope Id
             * Format: uuid
             */
            saved_scope_id: string;
            /** Scope Id */
            scope_id: string;
            source_policy: components["schemas"]["DataScopeSourcePolicy"];
            /**
             * Start
             * Format: date-time
             */
            start: string;
            /** Symbols */
            symbols: string[];
            /** Timeframe */
            timeframe: string;
            /** Universe */
            universe?: string | null;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * SavedDataScopeCreate
         * @description Request to persist one exact Data evidence handoff.
         */
        SavedDataScopeCreate: {
            /**
             * Asset Class
             * @constant
             */
            asset_class: "stock";
            /** Created By */
            created_by: string;
            /**
             * End
             * Format: date-time
             */
            end: string;
            /** Evidence Reason */
            evidence_reason?: string | null;
            /** @default active */
            evidence_status: components["schemas"]["DataScopeEvidenceStatus"];
            /** Idempotency Key */
            idempotency_key: string;
            /** Interval */
            interval: string;
            /** Manifest Artifact Id */
            manifest_artifact_id: string;
            /** Name */
            name: string;
            /** Qualification Id */
            qualification_id?: string | null;
            /** Quality Artifact Id */
            quality_artifact_id: string;
            /** Research Role */
            research_role: string;
            source_policy: components["schemas"]["DataScopeSourcePolicy"];
            /**
             * Start
             * Format: date-time
             */
            start: string;
            /** Symbols */
            symbols: string[];
            /** Timeframe */
            timeframe: string;
            /** Universe */
            universe?: string | null;
        };
        /**
         * SavedDataScopesResponse
         * @description Bounded page of saved exact data scopes.
         */
        SavedDataScopesResponse: {
            /** Items */
            items: components["schemas"]["SavedDataScope"][];
            page: components["schemas"]["DataScopePageInfo"];
        };
        /**
         * SessionReviewLinkContract
         * @description Exact retained session graph and review-node revisions cited by a decision.
         */
        SessionReviewLinkContract: {
            /** Graph Digest */
            graph_digest: string;
            /** Review Node Keys */
            review_node_keys: string[];
            /** Session Digest */
            session_digest: string;
            /** Session Id */
            session_id: string;
        };
        /**
         * SignalCaller
         * @description Compare the accepted operation with the adopted or latest checked entry point.
         */
        SignalCaller: {
            /** Check */
            check: ("passed" | "blocked") | null;
            /** Recorded */
            recorded: string | null;
            /** Required */
            required: string;
        };
        /**
         * SignalDraftRequest
         * @description Operate on an owned editor draft without supplying paths, source or expected answers.
         */
        SignalDraftRequest: {
            /**
             * Action
             * @enum {string}
             */
            action: "open" | "preview" | "check" | "prepare";
            base_ref: components["schemas"]["ArtifactReference"];
            /** Fingerprint */
            fingerprint?: string | null;
            /** Working Id */
            working_id: string;
        };
        /**
         * SignalDraftView
         * @description Preview of exact saved files, separate from a retained review and admission.
         */
        SignalDraftView: {
            /** Changed */
            changed: boolean;
            /** Comparisons */
            comparisons?: components["schemas"]["DraftComparison"][] | null;
            /** Definition */
            definition: {
                [key: string]: unknown;
            };
            /** Edited Code */
            edited_code: boolean;
            /** Examples */
            examples: {
                [key: string]: unknown;
            }[];
            /** Fingerprint */
            fingerprint: string;
            /** Folder */
            folder: string;
            /** Source Sha256 */
            source_sha256: string;
        };
        /**
         * SignalMarker
         * @description One signal event bound to its decision-cycle timestamp.
         */
        SignalMarker: {
            /** Cycle Id */
            cycle_id?: string | null;
            /** Event Ts */
            event_ts?: string | null;
            /** Generated At */
            generated_at?: string | null;
            /** Mapper Id */
            mapper_id?: string | null;
            /** Run Id */
            run_id: string;
            /** Session Id */
            session_id?: string | null;
            /** Signal Event Id */
            signal_event_id: string;
            /** Signal Name */
            signal_name: string;
            /** Signal Value */
            signal_value?: number | null;
            /** Symbol */
            symbol: string;
            /** Target Qty */
            target_qty?: number | null;
        };
        /**
         * SourceAttachment
         * @description Transport status and canonical identity, with original paths kept private.
         */
        SourceAttachment: {
            /** Attachment Id */
            attachment_id: string;
            /** Content Sha256 */
            content_sha256: string;
            /** Failure Code */
            failure_code: string | null;
            /** Failure Message */
            failure_message: string | null;
            /** Is Current */
            is_current: boolean;
            /** Replaces Attachment Id */
            replaces_attachment_id: string | null;
            /** Source Id */
            source_id: string | null;
            /**
             * Status
             * @enum {string}
             */
            status: "queued" | "indexing" | "indexed" | "failed";
            /** Title */
            title: string;
        };
        /**
         * SourceAttachmentInspection
         * @description Exact receipt with physical PDF pages the retained extraction could not read.
         */
        SourceAttachmentInspection: {
            /** Attachment Id */
            attachment_id: string;
            /** Content Sha256 */
            content_sha256: string;
            /** Failure Code */
            failure_code: string | null;
            /** Failure Message */
            failure_message: string | null;
            /** Is Current */
            is_current: boolean;
            /** Pages Without Text */
            pages_without_text?: number[] | null;
            /** Replaces Attachment Id */
            replaces_attachment_id: string | null;
            /** Source Id */
            source_id: string | null;
            /**
             * Status
             * @enum {string}
             */
            status: "queued" | "indexing" | "indexed" | "failed";
            /** Title */
            title: string;
        };
        /**
         * SourceAttachments
         * @description One bounded page of attachments visible to the authenticated researcher.
         */
        SourceAttachments: {
            /** Items */
            items: components["schemas"]["SourceAttachment"][];
            /** Next Offset */
            next_offset: number | null;
        };
        /**
         * SourceCitation
         * @description Inspection status of a cited edition. Availability makes no claim about interpretation.
         */
        SourceCitation: {
            /** Citation Id */
            citation_id: string;
            /** Document Start */
            document_start?: number | null;
            /** Edition */
            edition: string | null;
            /** Location */
            location: string;
            /** Note Index */
            note_index?: number | null;
            /** Reason */
            reason: string | null;
            /**
             * Status
             * @enum {string}
             */
            status: "available" | "unavailable" | "unverified";
            /** Title */
            title: string;
        };
        /**
         * SourceImportReadiness
         * @description Local import configuration only. No external availability probe or secrets.
         */
        SourceImportReadiness: {
            /** Embeddings Configured */
            embeddings_configured: boolean;
            /** Originals Writable */
            originals_writable: boolean;
        };
        /**
         * SourcePassage
         * @description Plain passage text and, for a PDF, one page rendered to a PNG.
         */
        SourcePassage: {
            /** Citation Id */
            citation_id: string;
            /** Definition Id */
            definition_id: string;
            /**
             * Format
             * @enum {string}
             */
            format: "pdf" | "docx" | "text";
            /** Image Base64 */
            image_base64: string | null;
            /** Text */
            text: string;
        };
        /**
         * SourceRule
         * @description A material choice as recorded in the selected definition.
         */
        SourceRule: {
            /** Citations */
            citations: components["schemas"]["SourceCitation"][];
            /** Field */
            field: string;
            /**
             * Origin
             * @enum {string}
             */
            origin: "operator_specified" | "trader_proposed" | "source_supported" | "unknown";
            /** Reference */
            reference: string | null;
            /** Value */
            value: unknown;
        };
        /**
         * StrategyCandidateResponse
         * @description Verified candidate lineage without execution or promotion authority.
         */
        StrategyCandidateResponse: {
            /**
             * Blockers
             * @default []
             */
            blockers: string[];
            brief: components["schemas"]["CandidateArtifactEvidence"];
            candidate: components["schemas"]["CandidateArtifactEvidence"];
            /** Candidate Id */
            candidate_id: string;
            /** Catalogue Comparison */
            catalogue_comparison: {
                [key: string]: unknown;
            };
            /**
             * Construction Decision
             * @enum {string}
             */
            construction_decision: "exact_reuse" | "bounded_adaptation" | "new_authorship";
            /** Data Evidence */
            data_evidence: components["schemas"]["CandidateArtifactEvidence"][];
            /**
             * Execution Authorized
             * @default false
             * @constant
             */
            execution_authorized: false;
            /** Implementation Validations */
            implementation_validations: components["schemas"]["CandidateArtifactEvidence"][];
            /** Implementations */
            implementations: components["schemas"]["CandidateArtifactEvidence"][];
            /**
             * Limitations
             * @default [
             *       "Implementation admission is not experimental evidence or permission to execute",
             *       "Candidate creation, protocol approval and execution require separate commands"
             *     ]
             */
            limitations: string[];
            /** Next Decision */
            next_decision: string;
            risk_stack_specification: components["schemas"]["CandidateArtifactEvidence"];
            risk_validation: components["schemas"]["CandidateArtifactEvidence"];
            /**
             * Status
             * @constant
             */
            status: "admitted";
            strategy_specification: components["schemas"]["CandidateArtifactEvidence"];
            strategy_validation: components["schemas"]["CandidateArtifactEvidence"];
        };
        /**
         * TurnCommand
         * @description Authenticated human turn input, supplied by an application adapter.
         */
        TurnCommand: {
            context?: components["schemas"]["ConversationContext-Input"];
            /** Expected Revision */
            expected_revision: number;
            intent: components["schemas"]["PublicIntent"];
            /** Operation Key */
            operation_key: string;
            question?: components["schemas"]["QuestionReference"] | null;
            /** Text */
            text: string;
        };
        /**
         * TurnDispatch
         * @description Mutable execution projection which never alters an admitted public turn.
         */
        TurnDispatch: {
            /** Reason */
            reason?: string | null;
            status: components["schemas"]["DispatchStatus"];
            /** Turn Id */
            turn_id: string;
        };
        /**
         * TurnReceipt
         * @description Immutable acknowledgement returned for the exact retried operation.
         */
        TurnReceipt: {
            /** Disposition */
            disposition: string;
            /** Operation Key */
            operation_key: string;
            /** Request Sha256 */
            request_sha256: string;
            /** Revision */
            revision: number;
            /** Turn Id */
            turn_id: string;
        };
        /** ValidationError */
        ValidationError: {
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
        };
        /**
         * WorkflowCheck
         * @description An observed storage prerequisite or worker activity, with an operator remedy.
         */
        WorkflowCheck: {
            /** Detail */
            detail: string;
            /** Key */
            key: string;
            /** Label */
            label: string;
            /**
             * Status
             * @enum {string}
             */
            status: "available" | "unavailable" | "unknown";
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    get_agent_session_api_agent_sessions__session_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentSessionProjection"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    list_agent_session_commands_api_agent_sessions__session_id__commands_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentSessionCommandsResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    command_agent_session_api_agent_sessions__session_id__commands_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AgentSessionCommandRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentSessionCommandRecord"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_agent_session_command_api_agent_sessions__session_id__commands__command_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
                command_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentSessionCommandRecord"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_authentication_api_authentication_get: {
        parameters: {
            query?: {
                sign_in?: boolean;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AuthenticationStatus"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    backtest_catalogue_api_backtests_catalogue_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BacktestCatalogueResponse"];
                };
            };
        };
    };
    list_backtest_definitions_api_backtests_definitions_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BacktestDefinitionsResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    create_backtest_definition_api_backtests_definitions_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["BacktestPreflightRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BacktestDefinitionRevision"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BacktestPreflightResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_backtest_definition_api_backtests_definitions__definition_id__get: {
        parameters: {
            query?: {
                revision?: number | null;
            };
            header?: never;
            path: {
                definition_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BacktestDefinitionRevision"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    create_backtest_definition_revision_api_backtests_definitions__definition_id__revisions_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                definition_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["BacktestPreflightRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BacktestDefinitionRevision"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BacktestPreflightResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    list_backtest_executions_api_backtests_executions_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
                experiment_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BacktestExecutionsResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    submit_backtest_execution_api_backtests_executions_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["BacktestExecutionSubmit"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BacktestExecutionRecord"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_backtest_execution_api_backtests_executions__execution_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                execution_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BacktestExecutionRecord"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_implementation_admission_api_backtests_implementation_admissions__admission_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                admission_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ImplementationAdmissionResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    maintained_implementations_api_backtests_maintained_implementations_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MaintainedImplementationsResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    admit_maintained_implementation_api_backtests_maintained_implementations__kind___profile_id__admissions_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                kind: "strategy" | "risk_manager";
                profile_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ImplementationAdmissionRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ImplementationAdmissionResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    backtest_preflight_api_backtests_preflight_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["BacktestPreflightRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BacktestPreflightResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_context: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConsoleScope"];
                };
            };
        };
    };
    compare_data_scopes_api_data_scope_comparisons_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DataScopeComparisonRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DataScopeComparisonResponse"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    list_saved_data_scopes_api_data_scopes_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SavedDataScopesResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    create_saved_data_scope_api_data_scopes_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SavedDataScopeCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SavedDataScope"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_saved_data_scope_api_data_scopes__saved_scope_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                saved_scope_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SavedDataScope"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    revalidate_saved_data_scope_api_data_scopes__saved_scope_id__revalidate_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                saved_scope_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SavedDataScope"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    experiments_api_experiments_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ExperimentsResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    list_comparison_views_api_experiments__experiment_id__comparison_views_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                experiment_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComparisonViewsResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    create_comparison_view_api_experiments__experiment_id__comparison_views_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                experiment_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ComparisonViewDefinition"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComparisonViewDetail"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    preview_comparison_view_api_experiments__experiment_id__comparison_views_preview_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                experiment_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ComparisonViewDefinition"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComparisonEvaluation"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_comparison_view_api_experiments__experiment_id__comparison_views__view_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                experiment_id: string;
                view_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComparisonViewDetail"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    replace_comparison_view_api_experiments__experiment_id__comparison_views__view_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                experiment_id: string;
                view_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ComparisonViewUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComparisonViewDetail"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    experiment_runs_api_experiments__experiment_id__runs_get: {
        parameters: {
            query?: {
                compatible_with_run_id?: string | null;
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                experiment_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ExperimentRunsResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    list_hypothesis_briefs_api_hypothesis_briefs_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HypothesisBriefListResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    create_hypothesis_brief_api_hypothesis_briefs_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HypothesisBriefRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HypothesisBriefResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_hypothesis_brief_api_hypothesis_briefs__brief_id__get: {
        parameters: {
            query?: {
                revision?: number | null;
            };
            header?: never;
            path: {
                brief_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HypothesisBriefResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    list_components_api_library_components_get: {
        parameters: {
            query?: {
                search?: string;
                kind?: ("signal" | "composite" | "allocation") | null;
                formal?: ("unchecked" | "passed" | "blocked") | null;
                technical?: ("unchecked" | "passed" | "blocked") | null;
                human?: ("undecided" | "adopted" | "rejected") | null;
                sort?: "newest" | "name";
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComponentLibraryPage"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    formal_report_api_library_components_formal_reports__artifact_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                artifact_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComponentEvidencePage"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_component_api_library_components__definition_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                definition_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComponentLibraryDetail"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_adoption_api_library_components__definition_id__adoptions__receipt_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                definition_id: string;
                receipt_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComponentLibraryDetail"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    component_evidence_api_library_components__definition_id__evidence__artifact_id__get: {
        parameters: {
            query: {
                artifact_type: "component_formal_report" | "component_reference_cases" | "implementation_validation_report";
                offset?: number;
                limit?: number;
            };
            header?: never;
            path: {
                definition_id: string;
                artifact_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComponentEvidencePage"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    component_history_api_library_components__definition_id__history_get: {
        parameters: {
            query?: {
                search?: string;
                kind?: ("signal" | "composite" | "allocation") | null;
                formal?: ("unchecked" | "passed" | "blocked") | null;
                technical?: ("unchecked" | "passed" | "blocked") | null;
                human?: ("undecided" | "adopted" | "rejected") | null;
                sort?: "newest" | "name";
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path: {
                definition_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComponentLibraryPage"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    component_sources_api_library_components__definition_id__sources_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                definition_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComponentSourceCheck"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    component_passage_api_library_components__definition_id__sources__citation_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                definition_id: string;
                citation_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SourcePassage"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    component_document_api_library_components__definition_id__sources__citation_id__document_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                definition_id: string;
                citation_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/pdf": string;
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    market_data_bars_api_market_data_bars_get: {
        parameters: {
            query: {
                symbol: string;
                asset_class?: "stock";
                timeframe?: string;
                source?: string | null;
                start?: string | null;
                end?: string | null;
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BarsResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    market_datasets_api_market_data_datasets_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketDatasetsResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    market_data_evidence_api_market_data_evidence_get: {
        parameters: {
            query: {
                symbols: string;
                asset_class?: "stock";
                timeframe?: string;
                interval?: string | null;
                bar_type?: string;
                provider?: string | null;
                source_policy?: string | null;
                start?: string | null;
                end?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MarketDataEvidenceResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    list_data_qualification_jobs_api_market_data_qualifications_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DataQualificationJobsResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    qualify_existing_data_api_market_data_qualifications_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DataQualificationRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DataQualificationJob"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_data_qualification_api_market_data_qualifications__qualification_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                qualification_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DataQualificationResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_data_qualification_status_api_market_data_qualifications__qualification_id__status_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                qualification_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DataQualificationJob"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    list_frozen_equity_snapshots_api_market_data_snapshots_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FrozenEquitySnapshotsResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    list_named_experiments_api_named_experiments_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NamedExperimentsResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    create_named_experiment_api_named_experiments_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NamedExperimentCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NamedExperiment"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_named_experiment_api_named_experiments__experiment_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                experiment_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NamedExperiment"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    edit_named_experiment_api_named_experiments__experiment_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                experiment_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NamedExperimentEdit"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NamedExperiment"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    execution_observations_api_named_experiments__experiment_id__executions__execution_id__observations_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                experiment_id: string;
                execution_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunObservationsResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    create_execution_observation_api_named_experiments__experiment_id__executions__execution_id__observations_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                experiment_id: string;
                execution_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RunObservationCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunObservation"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    list_paper_operator_commands_api_paper_commands_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PaperOperatorCommandsResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    submit_paper_operator_command_api_paper_commands_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PaperOperatorCommandRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PaperOperatorCommandRecord"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_paper_operator_command_api_paper_commands__command_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                command_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PaperOperatorCommandRecord"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    paper_runtime_api_paper_runtime_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PaperRuntimeOperations"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_protocol_review_api_protocol_proposals__proposal_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                proposal_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProtocolReviewResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    decide_protocol_api_protocol_proposals__proposal_id__decisions_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                proposal_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProtocolDecisionRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProtocolDecisionReceipt"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    create_component_api_research_components_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ComponentCreateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComponentWorkingView"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    open_component_api_research_components_open_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ComponentOpenRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComponentWorkingView"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    read_component_api_research_components__working_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                working_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComponentWorkingView"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    component_attempts_api_research_components__working_id__attempts_get: {
        parameters: {
            query?: {
                after_revision?: number;
                limit?: number;
            };
            header?: never;
            path: {
                working_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComponentAttemptPage"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    decide_component_api_research_components__working_id__decisions_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                working_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ComponentDecisionCommand-Input"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComponentDecisionResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    check_component_api_research_components__working_id__formal_checks_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                working_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ComponentCheckRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComponentCheckResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    component_receipts_api_research_components__working_id__receipts_get: {
        parameters: {
            query?: {
                after_revision?: number;
                limit?: number;
            };
            header?: never;
            path: {
                working_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComponentReceiptPage"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    revise_component_api_research_components__working_id__revisions_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                working_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ComponentRevisionRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComponentDecisionResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    start_conversation_api_research_conversations_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TurnCommand"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConversationCommandResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    read_conversation_api_research_conversations__conversation_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                conversation_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConversationView"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    signal_draft_api_research_conversations__conversation_id__signal_draft_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                conversation_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SignalDraftRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SignalDraftView"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    conversation_history_api_research_conversations__conversation_id__turns_get: {
        parameters: {
            query?: {
                after_sequence?: number;
                limit?: number;
            };
            header?: never;
            path: {
                conversation_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConversationHistoryPage"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    submit_turn_api_research_conversations__conversation_id__turns_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                conversation_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TurnCommand"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConversationCommandResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    source_attachment_history_api_research_source_attachments_get: {
        parameters: {
            query?: {
                q?: string;
                source_id?: string | null;
                offset?: number;
                limit?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SourceAttachments"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Request Entity Too Large */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unsupported Media Type */
            415: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    submit_source_attachment_api_research_source_attachments_post: {
        parameters: {
            query: {
                operation_key: string;
                title: string;
                replaces_attachment_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/pdf": string;
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SourceAttachment"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Request Entity Too Large */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unsupported Media Type */
            415: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    source_import_readiness_api_research_source_attachments_readiness_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SourceImportReadiness"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Request Entity Too Large */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unsupported Media Type */
            415: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    source_attachment_status_api_research_source_attachments__attachment_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                attachment_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SourceAttachmentInspection"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Request Entity Too Large */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unsupported Media Type */
            415: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    source_attachment_document_api_research_source_attachments__attachment_id__document_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                attachment_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/pdf": string;
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Request Entity Too Large */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unsupported Media Type */
            415: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    retry_source_attachment_api_research_source_attachments__attachment_id__retry_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                attachment_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SourceAttachment"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Request Entity Too Large */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unsupported Media Type */
            415: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    run_detail_api_runs__run_id__get: {
        parameters: {
            query?: {
                section_limit?: number;
            };
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunDetail"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    run_chart_api_runs__run_id__chart_get: {
        parameters: {
            query?: {
                start?: string | null;
                end?: string | null;
                max_points?: number;
            };
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunChartResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    comparison_evidence_api_runs__run_id__comparison_evidence_get: {
        parameters: {
            query?: {
                section_limit?: number;
            };
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComparisonEvidence"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_decision_basis_api_runs__run_id__decision_basis_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DecisionBasisResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    list_next_research_decisions_api_runs__run_id__next_decisions_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NextResearchDecisionsResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    record_next_research_decision_api_runs__run_id__next_decisions_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NextResearchDecisionRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NextResearchDecisionRecord"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_next_research_decision_api_runs__run_id__next_decisions__decision_id__get: {
        parameters: {
            query?: {
                revision?: number | null;
            };
            header?: never;
            path: {
                run_id: string;
                decision_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NextResearchDecisionRecord"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    run_observations_api_runs__run_id__observations_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunObservationsResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    create_run_observation_api_runs__run_id__observations_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RunObservationCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunObservation"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    risk_decisions_api_runs__run_id__risk_decisions_get: {
        parameters: {
            query?: {
                manager_id?: string | null;
                outcome?: ("approved" | "transformed" | "rejected") | null;
                cycle_id?: string | null;
                client_order_id?: string | null;
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RiskDecisionsResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    run_trades_api_runs__run_id__trades_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunTradesResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    create_candidate_api_strategy_candidates_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CandidateCreateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CandidateCreateResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    compare_candidate_api_strategy_candidates_comparisons_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CandidateComparisonRequest-Input"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CandidateComparisonResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_candidate_comparison_api_strategy_candidates_comparisons__comparison_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                comparison_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CandidateComparisonResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_candidate_implementations_api_strategy_candidates_implementations_get: {
        parameters: {
            query?: {
                kind?: "strategy" | "risk_manager";
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CandidateImplementationsResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_strategy_candidate_api_strategy_candidates__candidate_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                candidate_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StrategyCandidateResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    submit_candidate_execution_api_strategy_candidates__candidate_id__executions_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                candidate_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CandidateExecutionRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CandidateExecutionResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    get_candidate_execution_api_strategy_candidates__candidate_id__executions__job_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                candidate_id: string;
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CandidateExecutionResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    create_human_protocol_proposal_api_strategy_candidates__candidate_id__protocol_proposals_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                candidate_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HumanProtocolProposalRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HumanProtocolProposalResponse"];
                };
            };
            /** @description Unauthorized */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Forbidden */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiError"];
                };
            };
        };
    };
    liveness_health_live_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LivenessResponse"];
                };
            };
        };
    };
    readiness_health_ready_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReadinessResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReadinessResponse"];
                };
            };
        };
    };
    workflows_health_workflows_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WorkflowCheck"][];
                };
            };
        };
    };
}
