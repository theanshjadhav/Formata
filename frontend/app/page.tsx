import Link from "next/link";
import {
  ArrowUpRight,
  ArrowRight,
  CirclePlay,
  Sparkles,
  Plus,
  FileUp,
  SlidersHorizontal,
  Download,
} from "lucide-react";
import Sample from "@/components/landing/Sample";
import Flow from "@/components/landing/Flow";
import s from "@/components/landing/landing.module.css";

export const metadata = {
  title: "Formata — AI-assisted CSV cleaning",
  description:
    "Find messy data, review suggested fixes and approve the exact CSV you download.",
};
const questions = [
  [
    "Do I need an AI key?",
    "No. Built-in rules suggest changes without a key. Hosted AI is optional and requires configuration on the server.",
  ],
  [
    "What happens to my original CSV?",
    "Formata keeps the uploaded file separate. You can review a preview before approving a cleaned copy, and delete the dataset from the workspace.",
  ],
  [
    "Which files can I upload?",
    "The cleaning workspace supports UTF-8 CSV files up to 25 MB, 100 columns and 100,000 records.",
  ],
  [
    "Can I reuse a cleaning plan?",
    "Yes. Export your steps as a recipe, then import it into another dataset with the same headers in the same order. Preview it again before approving.",
  ],
];
function Brand() {
  return (
    <Link className={s.brand} href="/" aria-label="Formata home">
      <svg
        width="33"
        height="34"
        viewBox="0 0 34 34"
        fill="currentColor"
        aria-hidden="true"
      >
        <path d="M2 3h32l-6 8H2zm0 11h24l-6 8H2zm0 11h12l-6 8H2z" />
      </svg>
      Formata
    </Link>
  );
}
export default function Home() {
  return (
    <main className={s.page}>
      <header className={s.nav}>
        <Brand />
        <nav>
          <a href="#workflow">How it works</a>
          <Link href="/benchmarks">Benchmarks</Link>
          <a href="#faq">FAQ</a>
        </nav>
        <Link className={s.open} href="/workspace">
          Open workspace
          <ArrowUpRight size={17} />
        </Link>
      </header>
      <div className={s.stage}>
        <Flow />
        <section className={s.intro}>
          <div className={s.tag}>
            <Sparkles size={15} />
            AI-assisted data cleaning
          </div>
          <h1>
            Messy CSVs in.
            <br />
            <em>Clean data out.</em>
          </h1>
          <p>
            Find errors, review suggested fixes, and download a clean CSV. You
            decide what changes.
          </p>
          <div className={s.actions}>
            <Link href="/workspace">
              Open workspace <ArrowRight size={19} />
            </Link>
            <a href="#demo">
              <CirclePlay size={19} /> Try live demo
            </a>
          </div>
        </section>
        <Sample />
      </div>
      <section id="workflow" className={s.section}>
        <h2>How it works</h2>
        <div className={s.steps}>
          {[
            {
              Icon: FileUp,
              title: "Inspect your CSV",
              copy: "Upload a CSV or start with the sample. See missing values, duplicate rows and inconsistent dates.",
            },
            {
              Icon: SlidersHorizontal,
              title: "Choose your fixes",
              copy: "Edit the suggested steps or ask the optional AI planner for help. Compare the preview with your original.",
            },
            {
              Icon: Download,
              title: "Approve and export",
              copy: "Confirm risky changes before downloading. Save the audit report and reuse your recipe on the next file.",
            },
          ].map(({ Icon, title, copy }) => (
            <article key={title}>
              <Icon />
              <h3>{title}</h3>
              <p>{copy}</p>
            </article>
          ))}
        </div>
        <Link href="/benchmarks">
          See how the rules performed <ArrowRight size={17} />
        </Link>
      </section>
      <section id="faq" className={s.section}>
        <h2>Frequently asked questions</h2>
        {questions.map(([q, a]) => (
          <details key={q}>
            <summary>
              {q}
              <Plus size={19} />
            </summary>
            <p>{a}</p>
          </details>
        ))}
      </section>
      <footer className={s.nav}>
        <Brand />
        <Link href="/convert">Convert files</Link>
        <Link href="/workspace">
          Open workspace <ArrowUpRight size={16} />
        </Link>
      </footer>
    </main>
  );
}
