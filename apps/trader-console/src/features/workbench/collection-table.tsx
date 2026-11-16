"use client";

import { useId, type ReactNode } from "react";
import { WorkbenchButton } from "./workbench";
import styles from "./workbench.module.css";

export type CollectionColumn = { key: string; label: string; numeric?: boolean; sortable?: boolean };
export type CollectionSort = { key: string; direction: "ascending" | "descending" };

type Props = {
  label: string;
  columns: readonly CollectionColumn[];
  /** Supply semantic tbody groups; row keys and record identity remain with the caller. */
  children: ReactNode;
  rowCount: number;
  empty: ReactNode;
  loading?: boolean;
  error?: string;
  filters?: ReactNode;
  sort?: CollectionSort;
  onSort?: (sort: CollectionSort) => void;
  pagination?: {
    offset: number;
    total: number;
    hasMore: boolean;
    onPrevious: () => void;
    onNext: () => void;
    previousLabel?: string;
    nextLabel?: string;
  };
};

/** Controlled collection surface: queries, ordering and pages belong to the owning service/caller. */
export function CollectionTable({ label, columns, children, rowCount, empty, loading = false, error, filters, sort, onSort, pagination }: Props) {
  const headingId = useId();
  const start = pagination && rowCount ? pagination.offset + 1 : 0;
  const end = pagination && rowCount ? Math.min(pagination.offset + rowCount, pagination.total) : rowCount;
  return <section className={styles.collection} aria-label={label} aria-busy={loading}>
    {filters && <div className={styles.filters}>{filters}</div>}
    {error && <p className={styles.error} role="alert">{error}</p>}
    <div className={styles.tableScroll} role="region" aria-label={`${label} rows`} tabIndex={0}>
      <table className={styles.table} aria-labelledby={headingId}>
        <caption id={headingId} className={styles.srOnly}>{label}</caption>
        <thead><tr>{columns.map((column) => <th key={column.key} scope="col" data-numeric={column.numeric || undefined} aria-sort={column.sortable ? (sort?.key === column.key ? sort.direction : "none") : undefined}>
          {column.sortable && onSort ? <button type="button" className={styles.sort} onClick={() => onSort({ key: column.key, direction: sort?.key === column.key && sort.direction === "ascending" ? "descending" : "ascending" })}>
            {column.label}<span aria-hidden="true">{sort?.key === column.key ? (sort.direction === "ascending" ? "↑" : "↓") : "↕"}</span>
          </button> : column.label}
        </th>)}</tr></thead>
        {children}
      </table>
      {!rowCount && <div className={styles.empty} role="status">{loading ? "Loading…" : error ? "The collection could not be loaded." : empty}</div>}
    </div>
    {pagination && <footer className={styles.pagination}>
      <span role="status">{loading ? "Loading…" : `${start.toLocaleString("en-US")}–${end.toLocaleString("en-US")} of ${pagination.total.toLocaleString("en-US")}`}</span>
      <div className={styles.actions}>
        <WorkbenchButton disabled={loading || Boolean(error) || pagination.offset === 0} onClick={pagination.onPrevious}>{pagination.previousLabel ?? "Previous"}</WorkbenchButton>
        <WorkbenchButton disabled={loading || Boolean(error) || !pagination.hasMore} onClick={pagination.onNext}>{pagination.nextLabel ?? "Next"}</WorkbenchButton>
      </div>
    </footer>}
  </section>;
}
