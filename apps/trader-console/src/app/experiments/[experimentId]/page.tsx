import { ExperimentWorkspace } from "../../../features/experiments/experiment-workspace";

export default async function ExperimentPage({ params }: { params: Promise<{ experimentId: string }> }) {
  const { experimentId } = await params;
  return <ExperimentWorkspace experimentId={experimentId} />;
}
