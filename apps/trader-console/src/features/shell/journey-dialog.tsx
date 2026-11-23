"use client";

import { useEffect, useId, useRef, type ReactNode } from "react";
import styles from "./journey-dialog.module.css";

type Props = {
  open: boolean;
  title: string;
  description?: string;
  onClose: () => void;
  children: ReactNode;
};

/**
 * Accessible modal surface for work that belongs to a parent journey.
 *
 * The native dialog supplies modal semantics and focus blocking. The wrapper
 * owns open/close state so a route can deep-link into a modal without moving
 * the user away from the page that provides context.
 */
export function JourneyDialog({ open, title, description, onClose, children }: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const returnFocusRef = useRef<HTMLElement | null>(null);
  const titleId = useId();

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      returnFocusRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      dialog.showModal();
      const focusTarget = dialog.querySelector<HTMLElement>("button, input, select, textarea, [href]");
      focusTarget?.focus();
    } else if (!open && dialog.open) {
      dialog.close();
      returnFocusRef.current?.focus();
    }
  }, [open]);

  function close() {
    if (dialogRef.current?.open) {
      dialogRef.current.close();
    }
    onClose();
    returnFocusRef.current?.focus();
  }

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault();
        close();
      }}
    >
      <div className={styles.surface}>
        <header className={styles.header}>
          <div>
            <h2 id={titleId}>{title}</h2>
            {description && <p className={styles.description}>{description}</p>}
          </div>
          <button className={styles.close} type="button" onClick={close} aria-label={`Close ${title}`}>
            <span aria-hidden="true">×</span>
          </button>
        </header>
        <div className={styles.body}>{children}</div>
      </div>
    </dialog>
  );
}
