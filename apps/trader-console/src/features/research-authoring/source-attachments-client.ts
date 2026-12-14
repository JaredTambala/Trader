import { client } from "../connection/client";
import { ResearchRequestError, result, verifiedPdf, type Schema } from "./client";

export type SourceAttachment = Schema["SourceAttachment"];

export async function importReadiness(signal: AbortSignal) {
  return result(await client.GET("/api/research/source-attachments/readiness", { signal }));
}

export async function listAttachments(q: string, offset: number, signal: AbortSignal) {
  return result(await client.GET("/api/research/source-attachments", {
    params: { query: { q: q || undefined, offset, limit: 10 } }, signal,
  }));
}

export async function readAttachment(id: string, signal: AbortSignal) {
  const item = result(await client.GET("/api/research/source-attachments/{attachment_id}", {
    params: { path: { attachment_id: id } }, signal,
  }));
  if (item.attachment_id !== id) throw new Error("The returned attachment does not match the requested source.");
  return item;
}

export async function loadAttachmentDocument(id: string, edition: string, signal: AbortSignal) {
  const data = result(await client.GET("/api/research/source-attachments/{attachment_id}/document", {
    params: { path: { attachment_id: id } }, parseAs: "arrayBuffer", signal,
  }));
  return verifiedPdf(data, edition);
}

export async function retryAttachment(id: string) {
  return result(await client.POST("/api/research/source-attachments/{attachment_id}/retry", {
    params: { path: { attachment_id: id } },
  }));
}

/** Send the original PDF bytes; the JSON client's serializer would change the file. */
export async function attachPdf(file: File, title: string, key: string, replaces?: string): Promise<SourceAttachment> {
  const query = new URLSearchParams({ title, operation_key: key });
  if (replaces) query.set("replaces_attachment_id", replaces);
  const response = await fetch(`/api/research/source-attachments?${query}`, {
    method: "POST", headers: { "Content-Type": "application/pdf" }, body: file,
    credentials: "same-origin", cache: "no-store",
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ResearchRequestError(payload?.message ?? `The PDF request failed (HTTP ${response.status}).`, response.status);
  }
  if (typeof payload?.attachment_id !== "string") throw new Error("The server did not confirm the attachment.");
  return payload;
}

/** Resolve an exact saved revision, including an edition since replaced in the Library. */
export async function findEdition(pin: Schema["DocumentEdition"], signal: AbortSignal) {
  const page = result(await client.GET("/api/research/source-attachments", {
    params: { query: { source_id: pin.source_id } }, signal,
  }));
  const item = page.items.find(row => row.status === "indexed" && row.source_id === pin.source_id
    && row.content_sha256 === pin.content_sha256);
  if (!item) throw new Error("This exact PDF edition is unavailable in your Library.");
  return item;
}
