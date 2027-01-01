"use client";

import { useEffect, useState } from "react";
import {
  FileSpreadsheet,
  SlidersHorizontal,
  Upload,
  ArrowRight,
  ShieldCheck,
  Plus,
  X,
} from "lucide-react";
import { readRecipe, type Plan, type Recipe, type Step } from "./recipe";
import { RecipeMapping } from "./RecipeMapping";
import Account from "./Account";
import "./studio.css";

const api = "/api/v1/";
const choices: Record<string, string[]> = {
  trim_whitespace: [],
  normalize_case: ["lower", "upper", "title"],
  normalize_date: ["flag", "dmy", "mdy"],
  convert_numeric: [],
  flag_missing: [],
  impute_missing: ["median", "mean", "mode", "value"],
  remove_exact_duplicates: [],
  flag_outliers: [],
  flag_invalid: [],
  rename_column: [],
  map_categories: [],
};
const risky = ["remove_exact_duplicates", "impute_missing", "map_categories"];
type Outcome = "accept" | "reject" | "edit";
type Review = { index: number; original: Step; outcome?: Outcome };
type Draft = {
  feedback: Record<Outcome, number>;
  reviews?: Review[];
  id: string;
  revision: number;
  plan: Plan;
  questions: string[];
  trace: { mode: string; tokens: number };
};
type Dataset = { id: string; name: string; analyzed: boolean };
type Info = {
  rows: number;
  score: number;
  protected: number[];
  columns: { name: string; kind: string }[];
  issues: {
    id: string;
    column: number;
    kind: string;
    count: number;
    action: string;
  }[];
};
type Preview = {
  id: string;
  sha: string;
  published?: boolean;
  changes: (string | number)[][];
  report: {
    before: number;
    after: number;
    rows: number;
    removed: number;
    changes: number;
    counts: number[];
  };
};
const sample = `customer_id,name,joined_date,email,salary,country
00123, Alice ,2025/01/14,alice@example.org,55000,India
00124,Sam,03/04/2025,sam@example.org,,india
00124,Sam,03/04/2025,sam@example.org,,india
00125,Lina,2025-03-14,invalid,57000,India
00126,Matt ,2025-04-11,matt@example.org,65000,USA
00127,Asha,2025-05-12,asha@example.org,67000,USA`;
const label = (value: string) => value.replaceAll("_", " ");
async function request<T>(
  path: string,
  body?: unknown,
  method = body === undefined ? "GET" : "POST",
): Promise<T> {
  const form = body instanceof FormData;
  const res = await fetch(api + path, {
    method,
    headers: form ? {} : { "Content-Type": "application/json" },
    body: form ? body : JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Check your cleaning steps and try again.",
    );
  return data;
}
async function run(path: string, body: unknown = {}) {
  const { job_id } = await request<{ job_id: string }>(path, body);
  for (let attempt = 0; attempt < 600; attempt++) {
    const job = await request<{
      status: string;
      result: string;
      error: string;
    }>("jobs/" + job_id);
    if (job.status === "completed") return job.result;
    if (["failed", "cancelled"].includes(job.status))
      throw Error(job.error || "Job cancelled");
    await new Promise((resolve) => setTimeout(resolve, 750));
  }
  throw Error("Job is still running. Reopen this dataset later.");
}
function save(data: unknown, name: string) {
  const anchor = document.createElement("a");
  anchor.href = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  anchor.download = name + ".json";
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(anchor.href), 1000);
}
function recommendations(draft: Draft): Draft {
  return {
    ...draft,
    reviews: draft.plan.operations.map((original, index) => ({
      original,
      index,
    })),
  };
}

function FeedbackSummary({ counts }: { counts: Record<Outcome, number> }) {
  if (!counts) return null;
  const total = counts.accept + counts.reject + counts.edit;
  if (!total) return null;
  const rate = (n: number) => Math.round((100 * n) / total);
  return (
    <p role="status">
      This dataset · {total} {total === 1 ? "decision" : "decisions"} ·{" "}
      {rate(counts.accept)}% accepted · {rate(counts.reject)}% rejected ·{" "}
      {rate(counts.edit)}% edited
    </p>
  );
}

export default function Workspace() {
  const [files, setFiles] = useState<Dataset[]>([]);
  const [file, setFile] = useState<Dataset>();
  const [history, setHistory] = useState<
    { id: string; created: number; rows: number }[]
  >([]);
  const [info, setInfo] = useState<Info>();
  const [rows, setRows] = useState<string[][]>([]);
  const [draft, setDraft] = useState<Draft>();
  const [pendingRecipe, setPendingRecipe] = useState<Recipe>();
  const [preview, setPreview] = useState<Preview>();
  const [confirmed, setConfirmed] = useState<number[]>([]);
  const [offset, setOffset] = useState(0);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [instruction, setInstruction] = useState("");
  const [hosted, setHosted] = useState(false);
  const [add, setAdd] = useState("trim_whitespace");
  const [column, setColumn] = useState(0);
  const steps = draft?.plan.operations || [];
  // The editor only appends new steps. Removals shift visible positions,
  // but decisions always refer to the unchanged server revision.
  const reviews = draft?.reviews ?? [];
  const visible = reviews.filter((r) => r.outcome !== "reject");
  const names = info?.columns.map((c) => c.name) || [];
  const report = preview?.report;
  useEffect(() => {
    if (new URLSearchParams(location.search).has("code")) return;
    request<Dataset[]>("datasets")
      .then(setFiles)
      .catch((e) => setError(e.message));
  }, []);
  async function perform(title: string, fn: () => Promise<void>) {
    setBusy(title);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Request failed");
    } finally {
      setBusy("");
    }
  }
  async function load(item: Dataset) {
    setPendingRecipe(undefined);
    setFile(item);
    setPreview(undefined);
    setDraft(undefined);
    setInfo(undefined);
    setOffset(0);
    setColumn(0);
    setInstruction("");
    setRows([]);
    const path = "datasets/" + item.id;
    if (!item.analyzed) await run(path + "/analyze");
    setHistory(await request("datasets/" + item.id + "/history"));
    const details = await request<Info>(path + "/profile");
    const table = await request<{ rows: string[][] }>(path + "/rows");
    const id = await run(path + "/plans");
    setDraft(recommendations(await request<Draft>("plans/" + id)));
    setInfo(details);
    setRows(table.rows);
  }
  function upload(input: File) {
    perform("Analyzing file", async () => {
      const form = new FormData();
      form.set("file", input);
      const item = await request<Dataset>("datasets", form);
      setFiles(await request<Dataset[]>("datasets"));
      await load(item);
    });
  }
  function edit(plan: Plan, nextReviews = reviews) {
    if (!draft) return;
    setDraft({ ...draft, plan, reviews: nextReviews });
    setPreview(undefined);
    setConfirmed([]);
  }
  function decide(index: number, outcome?: Outcome) {
    return reviews.map((r) => (r === visible[index] ? { ...r, outcome } : r));
  }
  function update(index: number, patch: Partial<Step>) {
    if (!draft) return;
    const changed = { ...steps[index], ...patch };
    const reverted =
      JSON.stringify(changed) === JSON.stringify(visible[index]?.original);
    edit(
      {
        ...draft.plan,
        operations: steps.map((s, i) => (i === index ? changed : s)),
      },
      decide(index, reverted ? undefined : "edit"),
    );
  }
  async function persist(plan = draft?.plan) {
    if (!draft) throw Error("Load a dataset first");
    const saved = await request<Draft>(
      "plans/" + draft.id,
      {
        revision: draft.revision,
        plan,
        decisions: reviews.flatMap(({ index, outcome }) =>
          outcome ? [{ index, outcome }] : [],
        ),
      },
      "PATCH",
    );
    setDraft(saved);
    return saved;
  }
  async function applyRecipe(plan: Plan) {
    if (!draft) return;
    await persist({
      ...plan,
      protected: Array.from(new Set([...draft.plan.protected, ...plan.protected])),
    });
    setConfirmed([]);
    setPendingRecipe(undefined);
  }
  async function changePage(next: number) {
    if (preview)
      setPreview(
        await request<Preview>(
          "previews/" + preview.id + "/diff?offset=" + next,
        ),
      );
    else
      setRows(
        (
          await request<{ rows: string[][] }>(
            "datasets/" + file?.id + "/rows?offset=" + next,
          )
        ).rows,
      );
    setOffset(next);
  }
  const controls = (
    <div className="actions">
      <button onClick={() => upload(new File([sample], "customers.csv"))}>
        Try sample
      </button>
      <label className="primary">
        <Upload size={16} /> Upload file
        <input
          className="sr-only"
          type="file"
          accept=".csv,.xlsx,.json"
          onChange={(e) => {
            if (e.target.files?.[0]) upload(e.target.files[0]);
            e.target.value = "";
          }}
        />
      </label>
    </div>
  );
  return (
    <main className="studio" inert={!!busy}>
      <Account />
      <div className={info ? "bar" : "welcome"}>
        <div>
          <h1>
            Cleaning <em>workspace</em>
          </h1>
          <p>
            {info
              ? "Review each change before you download."
              : "Upload a CSV, XLSX or JSON file to find issues, review fixes and download a clean copy."}
          </p>
        </div>
        {info && controls}
      </div>
      {busy && <p role="status">{busy}…</p>}
      {error && <p role="alert">{error}</p>}
      <fieldset disabled={!!busy}>
        {!info && (
          <section
            className="empty"
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              if (e.dataTransfer.files[0]) upload(e.dataTransfer.files[0]);
            }}
          >
            <div className="file-art">
              <FileSpreadsheet size={34} strokeWidth={1.6} />
            </div>
            <h2>Drop a file here</h2>
            <p>UTF-8 CSV, one text worksheet (XLSX) or uniform JSON records · Up to 25 MB</p>
            {controls}
            <small>
              <ShieldCheck size={15} /> Private to your session or account for 24
              hours
            </small>
          </section>
        )}
        {!info &&
          files.map((item) => (
            <div key={item.id} className="bar entry">
              <button onClick={() => perform("Opening", () => load(item))}>
                {item.name}
              </button>
              <button
                onClick={() =>
                  perform("Deleting", async () => {
                    await request("datasets/" + item.id, undefined, "DELETE");
                    setFiles(files.filter((f) => f.id !== item.id));
                  })
                }
              >
                Delete
              </button>
            </div>
          ))}
        {info && draft && file && (
          <>
            <div className="bar summary">
              <div>
                <h2>{file.name}</h2>
                <p>
                  {info.rows} records · {names.length} columns ·{" "}
                  {info.issues.length} findings
                </p>
              </div>
              <strong>
                Quality {info.score}
                {report && " → " + report.after} / 100
              </strong>
              <button
                onClick={() => {
                  setInfo(undefined);
                  setDraft(undefined);
                  setPreview(undefined);
                }}
              >
                Datasets
              </button>
            </div>
            <div className="panels">
              <div className="left">
                <section>
                  <div className="bar">
                    <h2>{preview ? "Change review" : "Original records"}</h2>
                    <small>{preview ? report?.changes : info.rows} total</small>
                  </div>
                  <div className="tablewrap">
                    <table>
                      <thead>
                        <tr>
                          {(preview
                            ? ["Step", "Row", "Column", "Before", "After"]
                            : names
                          ).map((n, i) => (
                            <th key={i}>
                              {n}
                              {!preview && (
                                <small>{info.columns[i].kind}</small>
                              )}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {(preview ? preview.changes : rows).map((row, i) => (
                          <tr key={i}>
                            {row.map((v, j) => (
                              <td key={j}>
                                {preview && j === 0 ? (
                                  Number(v) + 1
                                ) : v === "" ? (
                                  <em>Empty</em>
                                ) : (
                                  v
                                )}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <div className="actions">
                    <button
                      disabled={!offset}
                      onClick={() =>
                        perform("Loading", () => changePage(offset - 50))
                      }
                    >
                      Previous
                    </button>
                    <span>Page {1 + offset / 50}</span>
                    <button
                      disabled={offset + 50 >= (report?.changes ?? info.rows)}
                      onClick={() =>
                        perform("Loading", () => changePage(offset + 50))
                      }
                    >
                      Next
                    </button>
                  </div>
                </section>
                {history.length > 0 && (
                  <section>
                    <h2>Approved versions</h2>
                    {history.map((item) => (
                      <div className="bar finding" key={item.id}>
                        <span>
                          {new Date(item.created * 1000).toLocaleString()} ·{" "}
                          {item.rows} rows
                        </span>
                        <a href={api + "executions/" + item.id + "/download"}>
                          Download version
                        </a>
                      </div>
                    ))}
                  </section>
                )}
                {!preview && (
                  <section>
                    <h2>Quality findings</h2>
                    {info.issues.map((item) => (
                      <div className="bar finding" key={item.id}>
                        <span>
                          {item.kind === "exact_duplicates"
                            ? "All columns"
                            : names[item.column]}{" "}
                          · {label(item.kind)}
                        </span>
                        <strong>
                          {item.count} {item.count === 1 ? "row" : "rows"}
                        </strong>
                      </div>
                    ))}
                    {!info.issues.length && (
                      <p>No supported issues detected.</p>
                    )}
                  </section>
                )}
                {preview && report && (
                  <section>
                    <h2>
                      {preview.published
                        ? "Approved output"
                        : "Review before publishing"}
                    </h2>
                    <p>
                      {report.rows} rows retained · {report.removed} removed ·{" "}
                      {report.changes} changes
                    </p>
                    {steps.map((step, i) => (
                      <div className="finding" key={i}>
                        {i + 1}. {label(step.type)} · {report.counts[i]} changes
                        {risky.includes(step.type) && !preview.published && (
                          <label>
                            <input
                              type="checkbox"
                              checked={confirmed.includes(i)}
                              onChange={(e) =>
                                setConfirmed(
                                  e.target.checked
                                    ? [...confirmed, i]
                                    : confirmed.filter((v) => v !== i),
                                )
                              }
                            />{" "}
                            Confirm this step
                          </label>
                        )}
                      </div>
                    ))}
                    {preview.published ? (
                      <div className="actions">
                        <a
                          className="primary"
                          href={api + "executions/" + preview.id + "/download"}
                        >
                          Download CSV
                        </a>
                        <button
                          onClick={() =>
                            perform("Preparing audit", async () =>
                              save(
                                await request(
                                  "executions/" + preview.id + "/report",
                                ),
                                "audit",
                              ),
                            )
                          }
                        >
                          Audit report
                        </button>
                        <button
                          onClick={() =>
                            save(
                              {
                                engine: "1.0",
                                columns: names,
                                plan: draft.plan,
                              },
                              "recipe",
                            )
                          }
                        >
                          Save recipe
                        </button>
                      </div>
                    ) : (
                      <button
                        className="primary"
                        disabled={steps.some(
                          (s, i) =>
                            risky.includes(s.type) && !confirmed.includes(i),
                        )}
                        onClick={() =>
                          perform("Approving", async () => {
                            await request(
                              "previews/" + preview.id + "/approve",
                              { confirmed },
                            );
                            setPreview({ ...preview, published: true });
                            setDraft({
                              ...draft,
                              revision: draft.revision + 1,
                            });
                            setHistory(
                              await request("datasets/" + file.id + "/history"),
                            );
                          })
                        }
                      >
                        Approve preview
                      </button>
                    )}
                    <small className="hash">SHA-256 {preview.sha}</small>
                  </section>
                )}
              </div>
              <section className="plan">
                <div className="bar">
                  <h2>
                    <SlidersHorizontal size={18} /> Cleaning plan
                  </h2>
                  <small>
                    {draft.trace.mode} · {draft.trace.tokens} tokens
                  </small>
                </div>
                <FeedbackSummary counts={draft.feedback} />
                {preview ? (
                  <button
                    onClick={() =>
                      perform("Loading source", async () => {
                        setPreview(undefined);
                        setConfirmed([]);
                        setOffset(0);
                        setRows(
                          (
                            await request<{ rows: string[][] }>(
                              "datasets/" + file.id + "/rows",
                            )
                          ).rows,
                        );
                      })
                    }
                  >
                    Return to editor
                  </button>
                ) : pendingRecipe ? (
                  <RecipeMapping
                    recipe={pendingRecipe}
                    names={names}
                    onCancel={() => {
                      setPendingRecipe(undefined);
                      setError("");
                    }}
                    onConfirm={(plan) => perform("Checking recipe", () => applyRecipe(plan))}
                  />
                ) : (
                  <>
                    <textarea
                      aria-label="Cleaning instructions"
                      placeholder="E.g. Flag missing salaries and preserve IDs"
                      value={instruction}
                      onChange={(e) => setInstruction(e.target.value)}
                      maxLength={1500}
                    />
                    <label>
                      <input
                        type="checkbox"
                        checked={hosted}
                        onChange={(e) => setHosted(e.target.checked)}
                      />{" "}
                      Allow hosted AI to use statistics and instructions
                    </label>
                    <button
                      disabled={!hosted && !instruction.trim()}
                      onClick={() =>
                        perform("Generating plan", async () => {
                          const saved = await persist();
                          const id = await run(
                            "plans/" + saved.id + "/refine",
                            { instruction, hosted },
                          );
                          const next = await request<Draft>("plans/" + id);
                          setDraft(
                            next.trace.mode === "ai"
                              ? recommendations(next)
                              : next,
                          );
                          if (["ai", "scoped"].includes(next.trace.mode)) setInstruction("");
                        })
                      }
                    >
                      {hosted ? "Suggest changes with AI" : "Apply local instruction"}
                    </button>
                    {instruction.trim() && <p>Try “Only trim whitespace” or “Keep duplicates” locally. Apply or clear your instruction before previewing.</p>}
                    {draft.questions.map((q, i) => (
                      <p className="note" key={i}>
                        {q}
                      </p>
                    ))}
                    <details>
                      <summary>
                        <ShieldCheck size={16} /> Protected columns
                      </summary>
                      {names.map((name, i) => (
                        <label key={i}>
                          <input
                            type="checkbox"
                            disabled={info.protected.includes(i)}
                            checked={
                              draft.plan.protected.includes(i) ||
                              info.protected.includes(i)
                            }
                            onChange={(e) =>
                              edit({
                                ...draft.plan,
                                protected: e.target.checked
                                  ? [...draft.plan.protected, i]
                                  : draft.plan.protected.filter((v) => v !== i),
                              })
                            }
                          />
                          {name}
                        </label>
                      ))}
                    </details>
                    {reviews.length > 0 && (
                      <p>
                        Accept, reject or edit suggestions. Preview or refine to
                        save decisions for this dataset. Untouched steps stay in
                        the plan without a vote.
                      </p>
                    )}
                    {steps.map((step, i) => (
                      <div
                        className="step"
                        key={visible[i]?.index ?? "manual-" + i}
                      >
                        <div className="bar">
                          <b>
                            {i + 1}. {label(step.type)}
                          </b>
                          {visible[i] &&
                            (visible[i].outcome === "edit" ? (
                              <small>Edited</small>
                            ) : (
                              <button
                                aria-pressed={visible[i].outcome === "accept"}
                                onClick={() =>
                                  edit(
                                    draft.plan,
                                    decide(
                                      i,
                                      visible[i].outcome ? undefined : "accept",
                                    ),
                                  )
                                }
                              >
                                {visible[i].outcome ? "Accepted" : "Accept"}
                              </button>
                            ))}
                          <button
                            aria-label={visible[i] ? "Reject" : "Remove step"}
                            onClick={() =>
                              edit(
                                {
                                  ...draft.plan,
                                  operations: steps.filter((_, j) => i !== j),
                                },
                                decide(i, "reject"),
                              )
                            }
                          >
                            {visible[i] ? "Reject" : <X size={15} />}
                          </button>
                        </div>
                        <small>
                          {step.type === "remove_exact_duplicates"
                            ? "Keep first original row"
                            : names[step.column]}{" "}
                          {risky.includes(step.type) &&
                            " · Confirmation required"}
                        </small>
                        {info.issues
                          .filter(
                            (issue) =>
                              issue.column === step.column &&
                              (issue.action === step.type ||
                                (step.type === "impute_missing" &&
                                  issue.kind === "missing")),
                          )
                          .map((issue) => (
                            <p key={issue.id}>
                              {issue.count} {issue.count === 1 ? "row" : "rows"}{" "}
                              · {label(issue.kind)}
                            </p>
                          ))}
                        {choices[step.type]?.length > 0 && (
                          <select
                            value={step.option}
                            onChange={(e) =>
                              update(i, { option: e.target.value })
                            }
                          >
                            {choices[step.type].map((o) => (
                              <option key={o} value={o}>
                                {o === "flag" ? "Keep ambiguous values" : o}
                              </option>
                            ))}
                          </select>
                        )}
                        {(step.type === "rename_column" ||
                          step.option === "value") && (
                          <input
                            placeholder="New value"
                            value={step.value}
                            onChange={(e) =>
                              update(i, { value: e.target.value })
                            }
                          />
                        )}
                        {step.type === "map_categories" && (
                          <input
                            placeholder='{"usa":"USA"}'
                            defaultValue={JSON.stringify(step.mapping)}
                            onBlur={(e) => {
                              try {
                                update(i, {
                                  mapping: JSON.parse(e.target.value),
                                });
                              } catch {
                                setError("Use a JSON object for the mapping");
                              }
                            }}
                          />
                        )}
                      </div>
                    ))}
                    <div className="actions">
                      <select
                        aria-label="Operation"
                        value={add}
                        onChange={(e) => setAdd(e.target.value)}
                      >
                        {Object.keys(choices).map((k) => (
                          <option key={k} value={k}>
                            {label(k)}
                          </option>
                        ))}
                      </select>
                      <select
                        aria-label="Column"
                        value={column}
                        onChange={(e) => setColumn(Number(e.target.value))}
                      >
                        {names.map((n, i) => (
                          <option key={i} value={i}>
                            {n}
                          </option>
                        ))}
                      </select>
                      <button
                        onClick={() =>
                          edit({
                            ...draft.plan,
                            operations: [
                              ...steps,
                              {
                                type: add,
                                column:
                                  add === "remove_exact_duplicates"
                                    ? 0
                                    : column,
                                option: choices[add][0] || "",
                                value: "",
                                mapping: {},
                              },
                            ],
                          })
                        }
                      >
                        <Plus size={14} /> Add
                      </button>
                    </div>
                    <label>
                      Import recipe{" "}
                      <input
                        type="file"
                        accept=".json"
                        onChange={(e) => {
                          const recipe = e.target.files?.[0];
                          e.target.value = "";
                          if (recipe)
                            perform("Checking recipe", async () => {
                              const data = readRecipe(JSON.parse(await recipe.text()));
                              if (JSON.stringify(data.columns) === JSON.stringify(names))
                                await applyRecipe(data.plan);
                              else setPendingRecipe(data);
                            });
                        }}
                      />
                    </label>
                    <button
                      className="primary"
                      disabled={!!instruction.trim()}
                      onClick={() =>
                        perform("Building preview", async () => {
                          const saved = await persist();
                          const id = await run(
                            "plans/" +
                              saved.id +
                              "/preview?revision=" +
                              saved.revision,
                          );
                          setPreview(
                            await request<Preview>("previews/" + id + "/diff"),
                          );
                          setOffset(0);
                          setConfirmed([]);
                        })
                      }
                    >
                      Preview changes <ArrowRight size={15} />
                    </button>
                  </>
                )}
              </section>
            </div>
          </>
        )}
      </fieldset>
    </main>
  );
}
