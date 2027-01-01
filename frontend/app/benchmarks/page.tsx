import report from "./rules-test.json";
import "../workspace/studio.css";

function percent(value: number | null) {
  return value === null ? "—" : (value * 100).toFixed(1) + "%";
}
export default function Benchmarks() {
  return (
    <main className="studio benchmarks">
      <h1>
        Cleaning <em>benchmarks</em>
      </h1>
      <p>
        Rules-only baseline · {report.summary.cases} test requests across 20
        synthetic datasets
      </p>
      <dl className="metrics">
        {[
          ["Requests passed", percent(report.summary.instruction_pass)],
          ["Step precision", percent(report.summary.precision)],
          ["Step recall", percent(report.summary.recall)],
          ["Extra rows removed", report.summary.lost_rows],
        ].map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <section>
        <h2>Results by dataset</h2>
        <p>
          Each dataset gets two requests. One asks for general cleanup and one
          permits only trimming whitespace. Rules ignore free text, so default
          suggestions can exceed the requested scope. This simulation applies
          every suggestion to measure that risk. The workspace requires
          approval.
        </p>
        <div className="tablewrap">
          <table>
            <thead>
              <tr>
                <th>Dataset</th>
                <th>Step precision</th>
                <th>Step recall</th>
                <th>Request passed</th>
                <th>Extra removals</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries({
                ...report.domains,
                Overall: report.summary,
              }).map(([name, r]) => (
                <tr key={name}>
                  <td>{name}</td>
                  <td>{percent(r.precision)}</td>
                  <td>{percent(r.recall)}</td>
                  <td>
                    <span className="pass-rate">
                      <span aria-hidden="true">
                        <i style={{ width: percent(r.instruction_pass) }} />
                      </span>
                      {percent(r.instruction_pass)}
                    </span>
                  </td>
                  <td>{r.lost_rows}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p>
          Precision and recall compare action and column pairs. A request passes
          when actions, retained row count and source-column values match
          expectations. Dashes indicate no eligible actions. AI results require
          a separate live run.
        </p>
      </section>
    </main>
  );
}
