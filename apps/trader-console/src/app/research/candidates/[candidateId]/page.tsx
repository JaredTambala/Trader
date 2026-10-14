import { CandidateWorkspace } from "../../../../features/candidates/candidate-workspace";
export default async function CandidatePage({ params }: { params: Promise<{ candidateId: string }> }) {
  const { candidateId } = await params;
  return <CandidateWorkspace key={candidateId} candidateId={candidateId} />;
}
