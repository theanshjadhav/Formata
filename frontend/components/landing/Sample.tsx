"use client";

import { useState } from "react";
import {
  FileSpreadsheet,
  ListFilter,
  Check,
  CalendarDays,
  Hash,
  Type,
  Sparkles,
} from "lucide-react";
import styles from "./landing.module.css";

const source = [
  ["00123", "  Alice Chen", "2025/01/14", "$248.00"],
  ["00124", "Marcus Lee", "2025-01-15", "$129.00"],
  ["00124", "Marcus Lee", "2025-01-15", "$129.00"],
  ["00125", "Sofia Patel  ", "2025/01/16", "$385.00"],
  ["00126", "Noah Brooks", "2025-01-17", "$170.00"],
  ["00127", "Isla Rivera", "2025/01/18", "$425.00"],
];
const labels = ["Trim whitespace", "Standardize dates", "Remove duplicates"];

export default function Sample() {
  const [after, setAfter] = useState(true);
  const [enabled, setEnabled] = useState(labels.map(() => true));
  const seen = new Set<string>();
  const rows = source.filter((row) => {
    const key = JSON.stringify(row);
    if (after && enabled[2] && seen.has(key)) return false;
    seen.add(key);
    return true;
  });
  return (
    <section
      id="demo"
      aria-label="Interactive cleaning example"
      className={styles.frame}
    >
      <div className={styles.panel}>
        <div className={styles.toolbar}>
          <strong>
            <FileSpreadsheet color="#13865d" size={21} /> orders.csv{" "}
            <small>Sample</small>
          </strong>
          <div className={styles.switcher}>
            {["Before", "After"].map((label, i) => (
              <button
                key={label}
                aria-pressed={after === Boolean(i)}
                onClick={() => setAfter(Boolean(i))}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        <div className={styles.body}>
          <aside>
            <strong>
              <Sparkles size={17} color="#315bf4" />
              Cleaning plan
            </strong>
            {labels.map((label, i) => (
              <label key={label}>
                <input
                  type="checkbox"
                  checked={enabled[i]}
                  onChange={() => {
                    setEnabled(enabled.map((v, j) => (i === j ? !v : v)));
                    setAfter(true);
                  }}
                />
                <Check size={15} />
                {label}
              </label>
            ))}
          </aside>
          <div
            className={styles.grid}
            tabIndex={0}
            role="region"
            aria-label="Order data"
          >
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  {["Order ID", "Customer", "Order date", "Amount"].map(
                    (name, i) => {
                      const Icon = [Hash, Type, CalendarDays, Hash][i];
                      return (
                        <th key={name}>
                          <Icon size={14} />
                          {name}
                        </th>
                      );
                    },
                  )}
                </tr>
              </thead>
              <tbody>
                {rows.map((row, i) => (
                  <tr key={i}>
                    <td>{i + 1}</td>
                    {row.map((raw, j) => {
                      const clean =
                        j === 1
                          ? raw.trim()
                          : j === 2
                            ? raw.replaceAll("/", "-")
                            : raw;
                      const changed = after && enabled[j - 1] && raw !== clean;
                      return (
                        <td
                          key={j}
                          className={changed ? styles.changed : undefined}
                        >
                          {changed ? clean : raw}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
        <div className={styles.status} aria-live="polite">
          <ListFilter size={15} />
          {rows.length} rows · 4 columns{" "}
          <span>
            {after
              ? enabled.filter(Boolean).length + " steps applied"
              : "Original data"}
          </span>
        </div>
      </div>
    </section>
  );
}
