"use client";

import { cloneElement, isValidElement, useId, type ButtonHTMLAttributes, type ReactNode } from "react";
import styles from "./workbench.module.css";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "default" | "primary" | "subtle";
};

/** One control vocabulary for actions; its parent owns permissions and command state. */
export function WorkbenchButton({ variant = "default", className = "", type = "button", ...props }: ButtonProps) {
  return <button {...props} type={type} className={`${styles.button} ${styles[variant]} ${className}`} />;
}

/** A structural workspace with an independently scrolling body and optional inspector. */
export function WorkbenchPane({ title, actions, children, inspector, footer }: {
  title: string;
  actions?: ReactNode;
  children: ReactNode;
  inspector?: ReactNode;
  footer?: ReactNode;
}) {
  const titleId = useId();
  return <section className={styles.pane} aria-labelledby={titleId}>
    <header className={styles.paneHeader}><h2 id={titleId}>{title}</h2><div className={styles.actions}>{actions}</div></header>
    <div className={inspector ? styles.split : styles.body}>
      {inspector ? <><div className={styles.body}>{children}</div><aside className={styles.inspector} aria-label={`${title} details`}>{inspector}</aside></> : children}
    </div>
    {footer && <footer className={styles.paneFooter}>{footer}</footer>}
  </section>;
}

/** A plain action/filter row; avoids nesting another card around a working surface. */
export function WorkbenchToolbar({ children, label }: { children: ReactNode; label: string }) {
  return <div className={styles.toolbar} role="group" aria-label={label}>{children}</div>;
}

/** Always renders a textual state; colour reinforces rather than supplies its meaning. */
export function WorkbenchStatus({ children, tone = "neutral" }: {
  children: ReactNode;
  tone?: "neutral" | "success" | "warning" | "danger";
}) {
  return <span className={styles.status} data-tone={tone}>{children}</span>;
}

/** Accessible label and control slot for the workbench's editable fields. */
export function WorkbenchField({ label, children }: { label: string; children: ReactNode }) {
  const generatedId = useId();
  if (!isValidElement<{ id?: string }>(children)) throw new Error("WorkbenchField requires one control element.");
  const id = children.props.id ?? generatedId;
  return <div className={styles.field}><label htmlFor={id}>{label}</label>{cloneElement(children, { id })}</div>;
}
