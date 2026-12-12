/** Authenticated source attachment presentation through the normal dialog and real request encoding.
 * Controlled client responses exercise delayed work, ambiguous uploads and a change of access.
 * The signed-in browser test exercises the real HTTP API and indexed storage.
 */
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { SourceAttachments } from "../src/features/research-authoring/source-attachments";
import * as api from "../src/features/research-authoring/source-attachments-client";

const indexed: api.SourceAttachment = { attachment_id: "a1", title: "Volume", status: "indexed", source_id: "book1",
  content_sha256: "a".repeat(64), replaces_attachment_id: null, is_current: true, failure_code: null, failure_message: null };
const pdf = new File(["%PDF-1.7\n"], "Volume.pdf", { type: "application/pdf" });
afterEach(() => vi.unstubAllGlobals());

function submitUpload(name: string) {
  const button = screen.getByRole("button", { name }) as HTMLButtonElement;
  expect(button).toBeEnabled();
  // jsdom cannot validate the native file selection installed by user-event.
  fireEvent.submit(button.form!);
}

async function open() {
  const user = userEvent.setup();
  render(<SourceAttachments />);
  const trigger = screen.getByRole("button", { name: "Source attachments" });
  trigger.focus();
  await user.keyboard("{Enter}");
  expect(screen.getByRole("dialog", { name: "Source attachments" })).toBeVisible();
  return { user, trigger };
}

it("keeps the upload operation after a lost response, sends raw bytes and follows the actual indexing receipt", async () => {
  vi.spyOn(api, "listAttachments").mockResolvedValue({ items: [], next_offset: null });
  vi.spyOn(api, "readAttachment").mockResolvedValueOnce({ ...indexed, status: "indexing", source_id: null })
    .mockResolvedValue(indexed);
  const send = vi.fn().mockRejectedValueOnce(new TypeError("Connection interrupted"))
    .mockResolvedValueOnce(Response.json({ ...indexed, status: "queued" }, { status: 202 }));
  vi.stubGlobal("fetch", send);
  const { user, trigger } = await open();
  await user.click(await screen.findByRole("button", { name: "Attach a PDF" }));
  await user.upload(screen.getByLabelText(/PDF file/), pdf);
  expect(screen.getByLabelText("Source title")).toHaveValue("Volume");
  submitUpload("Upload PDF");
  expect(await screen.findByRole("alert")).toHaveTextContent("Connection interrupted");
  submitUpload("Upload PDF");
  const [url, init] = send.mock.calls[1]!;
  expect(url).toBe(send.mock.calls[0]![0]);
  expect(new URL(String(url), "http://localhost").searchParams.get("operation_key")).toMatch(/^[\da-f-]{36}$/);
  expect(init).toMatchObject({ body: pdf, method: "POST", headers: { "Content-Type": "application/pdf" }, credentials: "same-origin" });
  expect(await screen.findByText("Indexing", { exact: true })).toBeVisible();
  expect(await screen.findByText("Indexed", { exact: true }, { timeout: 4000 })).toBeVisible();
  expect(screen.getByText("book1")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Close Source attachments" }));
  expect(trigger).toHaveFocus();
});

it("retries a failed receipt and targets the exact current edition when a replacement is submitted", async () => {
  const failed = { ...indexed, status: "failed" as const, source_id: null, failure_message: "No extractable text." };
  vi.spyOn(api, "listAttachments").mockResolvedValue({ items: [failed], next_offset: null });
  vi.spyOn(api, "readAttachment").mockResolvedValueOnce(failed).mockImplementation(async id => ({ ...indexed, attachment_id: id }));
  const retry = vi.spyOn(api, "retryAttachment").mockResolvedValue({ ...indexed, status: "queued" });
  const attach = vi.spyOn(api, "attachPdf").mockResolvedValue({ ...indexed, attachment_id: "a2" });
  const { user } = await open();
  await user.click(await screen.findByRole("button", { name: "Volume" }));
  expect(await screen.findByText("No extractable text.")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Retry indexing" }));
  expect(retry).toHaveBeenCalledWith("a1");
  await user.click(await screen.findByRole("button", { name: "Replace edition" }));
  await user.upload(screen.getByLabelText(/PDF file/), pdf);
  submitUpload("Submit replacement");
  expect(attach).toHaveBeenCalledWith(pdf, "Volume", expect.any(String), "a1");
});

it("uses scoped server search and pagination, and clears a title on a denied exact read", async () => {
  const list = vi.spyOn(api, "listAttachments").mockImplementation(async (query, offset) => ({
    items: query === "missing" ? [] : [indexed], next_offset: query || offset ? null : 10,
  }));
  vi.spyOn(api, "readAttachment").mockRejectedValue(new Error("Source unavailable in this scope."));
  const { user } = await open();
  await user.click(await screen.findByRole("button", { name: "Next sources" }));
  await waitFor(() => expect(list).toHaveBeenCalledWith("", 10, expect.any(AbortSignal)));
  await user.type(screen.getByLabelText("Search by title"), "missing{Enter}");
  expect(await screen.findByText("No sources match this title.")).toBeVisible();
  await user.clear(screen.getByLabelText("Search by title"));
  await user.type(screen.getByLabelText("Search by title"), "Vol{Enter}");
  await user.click(await screen.findByRole("button", { name: "Volume" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Source unavailable in this scope.");
  expect(screen.queryByText("Volume", { exact: true })).toBeNull();
  expect(screen.queryByText(indexed.content_sha256)).toBeNull();
});

it("rejects an empty PDF before sending it", async () => {
  vi.spyOn(api, "listAttachments").mockResolvedValue({ items: [], next_offset: null });
  const upload = vi.spyOn(api, "attachPdf");
  const { user } = await open();
  await user.click(await screen.findByRole("button", { name: "Attach a PDF" }));
  fireEvent.change(screen.getByLabelText(/PDF file/), { target: { files: [new File([], "empty.pdf", { type: "application/pdf" })] } });
  submitUpload("Upload PDF");
  expect(await screen.findByRole("alert")).toHaveTextContent("up to 32 MiB");
  expect(upload).not.toHaveBeenCalled();
});


it("shows a recovery action when polling a pending receipt fails while its original is open", async () => {
  const pending = { ...indexed, status: "indexing" as const, source_id: null };
  vi.spyOn(api, "listAttachments").mockResolvedValue({ items: [pending], next_offset: null });
  vi.spyOn(api, "readAttachment").mockResolvedValueOnce(pending)
    .mockRejectedValueOnce(new Error("Indexing receipt unavailable.")).mockResolvedValue(indexed);
  const { user } = await open();
  await user.click(await screen.findByRole("button", { name: "Volume" }));
  await user.click(await screen.findByRole("button", { name: "Open original PDF" }));
  expect(screen.getByRole("button", { name: "Back to sources" })).toBeVisible();
  const refresh = await screen.findByRole("button", { name: "Refresh source" }, { timeout: 4000 });
  expect(screen.getByRole("alert")).toHaveTextContent("Indexing receipt unavailable.");
  expect(screen.getByRole("alert")).toHaveFocus();
  await user.click(refresh);
  expect(await screen.findByRole("button", { name: "Open original PDF" })).toBeVisible();
});
