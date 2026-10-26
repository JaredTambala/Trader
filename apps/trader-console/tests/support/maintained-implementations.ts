/** Contract-shaped producer doubles for component behavior, not real admission evidence. */
export const maintainedProfiles = ["strategy", "risk_manager"].map((kind) => {
  const profileId = kind === "strategy" ? "bollinger_band" : "max_orders_per_run";
  return {
    profile_id: profileId, implementation_kind: kind, catalogue_version: "standard-1", name: kind === "strategy" ? "Maintained Bollinger" : "Maximum orders", implementation_version_id: `${profileId}-v1`, implementation_version: "standard-1", source_hash: "b".repeat(64), source_manifest_sha256: "c".repeat(64), status: "unadmitted", lineage: null, validation_report: null, blockers: [],
  };
});
export function admittedProfile(profile = maintainedProfiles[0]!) {
  const validation = { validation_id: `${profile.profile_id}-validation`, implementation_kind: profile.implementation_kind, implementation_version_id: profile.implementation_version_id, source_hash: profile.source_hash, status: "passed", valid: true, blockers: [], warnings: [] };
  return { ...profile, status: "admitted", lineage: { profile_id: profile.profile_id, implementation_kind: profile.implementation_kind, implementation_name: profile.name, implementation_version: profile.implementation_version, implementation_version_id: profile.implementation_version_id, implementation_validation_id: validation.validation_id, source_hash: profile.source_hash, decision: "exact_reuse", validation_report: validation }, validation_report: { ...validation, fixture: { status: "passed" } } };
}
