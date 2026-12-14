import Link from "next/link"
import { ArrowRight, ArrowUpRight, Braces, Check, Database, FileSpreadsheet, FileText, ShieldCheck } from "lucide-react"

const transformations = [
  { field: "company", raw: "acme ltd.", clean: "Acme Ltd.", kind: "TEXT" },
  { field: "region", raw: "NORTH-EAST", clean: "North East", kind: "TEXT" },
  { field: "created_at", raw: "2024/03/12", clean: "2024-03-12", kind: "DATE" },
  { field: "spend", raw: "$1,200.00", clean: "1200.00", kind: "NUMBER" },
]

const capabilities = [
  {
    number: "01",
    title: "Know what came in",
    description: "Preview your file before processing. See its columns, values, and shape before you make a change.",
    icon: FileSpreadsheet,
    detail: "CSV · XLSX · JSON · MD",
  },
  {
    number: "02",
    title: "Make every field consistent",
    description: "Normalize types and values, remove duplicates, handle missing data, and apply the rules your workflow needs.",
    icon: Braces,
    detail: "NORMALIZE · FILTER · VALIDATE",
  },
  {
    number: "03",
    title: "Keep the quality visible",
    description: "Review processing status and validation issues, then take a structured result into your next tool.",
    icon: ShieldCheck,
    detail: "RESULTS · ERRORS · REPORTS",
  },
]

const steps = [
  { number: "01", title: "Bring a file", description: "Start with CSV, Excel, JSON, or Markdown." },
  { number: "02", title: "Shape the data", description: "Preview, normalize, filter, and validate." },
  { number: "03", title: "Move forward", description: "Download a cleaner dataset for the work ahead." },
]

export default function LandingPage() {
  return (
    <main className="marketing-page">
      <section className="marketing-hero" aria-labelledby="hero-title">
        <div className="marketing-hero__copy">
          <p className="marketing-eyebrow hero-reveal hero-reveal--one">
            <span className="status-dot" aria-hidden="true" />
            Data preparation, made visible
          </p>
          <h1 id="hero-title" className="marketing-hero__title hero-reveal hero-reveal--two">
            A cleaner start
            <br />
            for <span>better data.</span>
          </h1>
          <p className="marketing-hero__lede hero-reveal hero-reveal--three">
            Turn inconsistent files into structured, validated datasets. Formata helps you see what needs work, make it consistent, and move on with confidence.
          </p>
          <div className="marketing-hero__actions hero-reveal hero-reveal--four">
            <Link className="action-link action-link--dark" href="/register">
              Start with a file <ArrowUpRight aria-hidden="true" size={17} />
            </Link>
            <Link className="text-link" href="#workflow">
              See how it works <ArrowRight aria-hidden="true" size={15} />
            </Link>
          </div>
          <div className="format-note hero-reveal hero-reveal--four">
            <span>WORKS WITH</span>
            <div className="format-note__icons" role="img" aria-label="CSV, Excel, JSON, and Markdown files">
              <FileSpreadsheet aria-hidden="true" />
              <Braces aria-hidden="true" />
              <FileText aria-hidden="true" />
              <Database aria-hidden="true" />
            </div>
            <span>CSV · XLSX · JSON · MD</span>
          </div>
        </div>

        <section className="transformation" aria-label="Example of a dataset before and after normalization">
          <div className="transformation__topline">
            <span className="transformation__index">FORMATA / WORKSPACE</span>
            <span className="transformation__run"><span /> EXAMPLE TRANSFORM</span>
          </div>
          <div className="transformation__filebar">
            <div className="transformation__file-icon"><FileSpreadsheet aria-hidden="true" size={17} /></div>
            <div>
              <strong>customer_export.csv</strong>
              <span>Source file · 4 fields shown</span>
            </div>
            <span className="transformation__file-tag">CSV</span>
          </div>
          <div className="transformation__legend">
            <span>FIELD</span>
            <span>INCOMING</span>
            <span>FORMATA OUTPUT</span>
          </div>
          <div className="transformation__rows">
            {transformations.map((row) => (
              <div className="transformation__row" key={row.field}>
                <div className="transformation__field">
                  <span className="transformation__check"><Check aria-hidden="true" size={11} /></span>
                  <strong>{row.field}</strong>
                  <small>{row.kind}</small>
                </div>
                <span className="transformation__raw">{row.raw}</span>
                <span className="transformation__clean">{row.clean}</span>
              </div>
            ))}
          </div>
          <div className="transformation__footer">
            <span><span className="status-dot status-dot--green" /> Values normalized</span>
            <span>Preview transformation <ArrowRight aria-hidden="true" size={14} /></span>
          </div>
          <div className="transformation__caption">A clearer view of what changed, before you export.</div>
        </section>
      </section>

      <section className="format-ribbon" aria-label="Supported file formats">
        <span>FROM RAW FILE</span>
        <span className="format-ribbon__rule" aria-hidden="true" />
        <span>TO RELIABLE STRUCTURE</span>
        <span className="format-ribbon__spacer" />
        <span>CSV</span><i aria-hidden="true" />
        <span>XLSX</span><i aria-hidden="true" />
        <span>JSON</span><i aria-hidden="true" />
        <span>MARKDOWN</span>
      </section>

      <section id="product" className="capabilities" aria-labelledby="capabilities-title">
        <div className="capabilities__intro">
          <p className="section-kicker">THE WORK BEFORE THE WORK</p>
          <h2 id="capabilities-title">Make data<br />make sense.</h2>
          <p>Reliable analysis starts with reliable inputs. Formata gives you a clear, repeatable way to prepare the files you already have.</p>
          <Link className="text-link" href="/convert">Convert a file instead <ArrowRight aria-hidden="true" size={15} /></Link>
        </div>
        <div className="capabilities__list">
          {capabilities.map((item) => {
            const Icon = item.icon
            return (
              <article className="capability" key={item.number}>
                <div className="capability__number">{item.number}</div>
                <div className="capability__body">
                  <div className="capability__heading">
                    <h3>{item.title}</h3>
                    <Icon aria-hidden="true" size={19} strokeWidth={1.7} />
                  </div>
                  <p>{item.description}</p>
                  <span className="capability__detail">{item.detail}</span>
                </div>
                <ArrowUpRight className="capability__arrow" aria-hidden="true" size={18} />
              </article>
            )
          })}
        </div>
      </section>

      <section id="workflow" className="workflow" aria-labelledby="workflow-title">
        <div className="workflow__heading">
          <div>
            <p className="section-kicker">A SIMPLE, VISIBLE PROCESS</p>
            <h2 id="workflow-title">From file to forward motion.</h2>
          </div>
          <p>No hidden pipeline to decipher. Start with your source, shape what needs attention, and keep the result.</p>
        </div>
        <div className="workflow__steps">
          {steps.map((step, index) => (
            <article className="workflow-step" key={step.number}>
              <div className="workflow-step__top">
                <span>{step.number}</span>
                {index < steps.length - 1 && <span className="workflow-step__line" aria-hidden="true" />}
              </div>
              <h3>{step.title}</h3>
              <p>{step.description}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="closing" aria-labelledby="closing-title">
        <div className="closing__mark" aria-hidden="true"><span /><span /><span /><span /></div>
        <p className="section-kicker">MAKE THE NEXT STEP THE EASY ONE</p>
        <h2 id="closing-title">Start with the data<br />you have.</h2>
        <p className="closing__lede">Bring a file into Formata and give it a more reliable next step.</p>
        <Link className="action-link action-link--light" href="/register">
          Get started <ArrowUpRight aria-hidden="true" size={17} />
        </Link>
      </section>

      <footer className="marketing-footer">
        <Link href="/" className="marketing-footer__brand"><span className="brand-mark" aria-hidden="true"><i /><i /><i /><i /></span> FORMATA</Link>
        <span>Make data ready for what comes next.</span>
        <div>
          <Link href="/convert">Convert</Link>
          <Link href="/login">Log in</Link>
          <span>© 2026 Formata</span>
        </div>
      </footer>
    </main>
  )
}
