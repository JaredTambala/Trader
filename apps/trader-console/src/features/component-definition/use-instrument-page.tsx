"use client";

import { useState } from "react";
import { WorkbenchField } from "../workbench/workbench";

/** Page a complete bounded case outcome; this never fetches an unbounded catalogue. */
export function useInstrumentPage<T>(rows: T[], identity: (row: T) => string) {
  const [filter, setFilter] = useState("");
  const [requestedOffset, setOffset] = useState(0);
  const matching = rows.filter(row => identity(row).toLocaleLowerCase().includes(filter.trim().toLocaleLowerCase()));
  const offset = Math.min(requestedOffset, Math.max(0, Math.ceil(matching.length / 12) - 1) * 12);
  return {
    rows: matching.slice(offset, offset + 12),
    filters: <WorkbenchField label="Filter instruments"><input type="search" value={filter} onChange={event => { setFilter(event.target.value); setOffset(0); }} /></WorkbenchField>,
    pagination: { offset, total: matching.length, hasMore: offset + 12 < matching.length,
      onPrevious: () => setOffset(Math.max(0, offset - 12)), onNext: () => setOffset(offset + 12),
      previousLabel: "Previous instruments", nextLabel: "Next instruments" },
  };
}
