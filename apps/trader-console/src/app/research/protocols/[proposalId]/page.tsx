import { ProtocolReviewWorkspace } from "../../../../features/protocol-review/protocol-review-workspace";

export default async function ProtocolReviewPage({ params, searchParams }: { params: Promise<{ proposalId: string }>; searchParams: Promise<{ candidate_id?: string | string[] }> }) {
  const { proposalId } = await params;
  const query = await searchParams;
  return <ProtocolReviewWorkspace key={proposalId} proposalId={proposalId} returnCandidateId={typeof query.candidate_id === "string" ? query.candidate_id : undefined} />;
}
