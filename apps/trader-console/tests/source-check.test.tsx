/** Exact revision and citation boundaries in the read-only Source check window. */
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { client } from "../src/features/connection/client";
import { DefinitionEvidence } from "../src/features/component-definition/definition-evidence";
import type { DefinitionDetail, Schema } from "../src/features/research-authoring/client";

const id = "component_example";
const item = { name: "EMA distance", definition_id: id } as DefinitionDetail["item"];
const book: Schema["SourceCitation"] = {
  title: "Research notes", location: "Page 2", edition: "2026 edition", citation_id: "page",
  status: "available", reason: null,
};
const rules: Schema["SourceRule"][] = [
  { field: "parameters.selected", value: "20%", origin: "operator_specified", reference: "Use 20%", citations: [] },
  { field: "output_contract", value: { score: "distance" }, origin: "trader_proposed", reference: "Measure distance", citations: [] },
];
const reply = (data: Schema["ComponentSourceCheck"] | Schema["SourcePassage"]) => ({ data, response: new Response() });

function open() {
  render(<DefinitionEvidence item={item} />);
  const button = screen.getByRole("button", { name: "Source check" });
  button.focus();
  fireEvent.click(button);
  return button;
}

it("distinguishes the researcher's choice from a proposed rule without requiring a document", async () => {
  vi.spyOn(client, "GET").mockResolvedValueOnce(reply({ definition_id: id, notes: [], rules, context: [] }));
  const button = open();
  expect(await screen.findByText("Trader proposal")).toBeVisible();
  expect(screen.getByText("Researcher choice")).toBeVisible();
  expect(screen.getByText("Use 20%")).toBeVisible();
  expect(screen.getByText(/No external document/)).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Close Source check" }));
  expect(button).toHaveFocus();
});

it("reads one page at a time and distinguishes context from missing field support", async () => {
  const get = vi.spyOn(client, "GET")
    .mockResolvedValueOnce(reply({ definition_id: id, notes: ["Background reading"], context: [{...book, note_index: 0}],
      rules: [...rules, { field: "operation", value: "EMA", reference: null, origin: "source_supported", citations: [
        {...book, citation_id: "missing", status: "unavailable", reason: "File missing."},
        {...book, citation_id: "unknown", status: "unverified", reason: "No binding."},
      ] }] }))
    .mockResolvedValueOnce(reply({ definition_id: id, citation_id: "page", format: "pdf", text: "Example", image_base64: "MTIz" }));
  open();
  const button = await screen.findByRole("button", {name: "Open Research notes, Page 2"});
  expect(screen.getByText(/Original unavailable/)).toBeVisible();
  expect(screen.getByText(/Unverified citation/)).toBeVisible();
  fireEvent.click(button);
  expect(await screen.findByRole("img")).toHaveAttribute("src", "data:image/png;base64,MTIz");
  fireEvent.click(screen.getByRole("button", { name: "Back to sources" }));
  expect(button).toHaveFocus();
  expect(get).toHaveBeenCalledTimes(2);
});

it("refuses a passage from a different saved revision", async () => {
  vi.spyOn(client, "GET").mockResolvedValueOnce(reply({ definition_id: id, rules, context: [book], notes: [] }))
    .mockResolvedValueOnce(reply({ definition_id: "other", citation_id: "page", format: "docx", image_base64: null, text: "Wrong passage" }));
  open();
  fireEvent.click(await screen.findByRole("button", { name: /^Open Research notes/ }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/does not match/);
  expect(screen.queryByText("Wrong passage")).toBeNull();
});

it("reports access refusal without implying the agent invented a rule", async () => {
  vi.spyOn(client, "GET").mockResolvedValueOnce({response: new Response(null, {status: 403}), error: {message: "Access denied"}});
  open();
  expect(await screen.findByRole("alert")).toHaveTextContent("Access denied");
  expect(screen.queryByText("Trader proposal")).toBeNull();
});

it("opens at a citation, turns the page and returns to the same bookmark", async () => {
  const page = (n: number) => reply({definition_id: id, citation_id: "page", format: "pdf",
    page_number: n, page_count: 3, text: "", image_base64: "MTIz"});
  vi.spyOn(client, "GET")
    .mockResolvedValueOnce(reply({definition_id: id, rules, notes: [], context: [{...book, document_start: 2}]}))
    .mockResolvedValueOnce(page(2)).mockResolvedValueOnce(page(3)).mockResolvedValueOnce(page(2));
  open();
  fireEvent.click(await screen.findByText("Open document"));
  expect(await screen.findByAltText("PDF page 2")).toBeVisible();
  fireEvent.click(screen.getByText("Next"));
  expect(await screen.findByAltText("PDF page 3")).toBeVisible();
  expect(screen.getByText("Next")).toBeDisabled();
  fireEvent.click(screen.getByText("Cited page"));
  expect(await screen.findByAltText("PDF page 2")).toBeVisible();
});
