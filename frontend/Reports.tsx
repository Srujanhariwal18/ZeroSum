import { useState } from "react";
import { csv, money, type Summary } from "./api";
import { Select } from "./controls";
export function Reports({ d }: { d: Summary }) {
  const [period, P] = useState<"daily" | "weekly" | "monthly" | "category">(
    "monthly",
  );
  const rows = Object.entries(d[period]).sort(([a], [b]) =>
    period === "category" ? d.category[b] - d.category[a] : b.localeCompare(a),
  );
  const max = rows.reduce((n, x) => Math.max(n, x[1]), 1);
  return (
    <>
      <section>
        <small>Total group spending</small>
        <h2 className="reportTotal">{money(d.total)}</h2>
        {!rows.length && (
          <p>Record an expense to see your spending breakdown.</p>
        )}
        <Select
          label="Breakdown"
          options={["daily", "weekly", "monthly", "category"].map((k) => [
            k,
            k[0].toUpperCase() + k.slice(1),
          ])}
          value={period}
          onChange={(e) => P(e.target.value as typeof period)}
        />
        {rows.map(([k, v]) => (
          <article key={k}>
            <div className="row">
              {period === "monthly" || period === "daily"
                ? new Date(
                    k + (period === "monthly" ? "-01" : "") + "T00:00:00",
                  ).toLocaleDateString("en-IN", {
                    day: period === "daily" ? "numeric" : undefined,
                    month: "short",
                    year: "numeric",
                  })
                : k}
              <b>{money(v)}</b>
            </div>
            <progress aria-label={k} value={v} max={max} />
          </article>
        ))}
        <button onClick={() => csv([[period, "Paise"], ...rows], period)}>
          Export spending CSV
        </button>
      </section>
      <section>
        <h2>Who paid what</h2>
        {d.members.map((x) => (
          <article key={x.member_id}>
            <b>{x.member_name}</b>
            <p>
              Paid {money(x.paid)} (
              {d.total ? ((100 * x.paid) / d.total).toFixed(1) : 0}%) · Share{" "}
              {money(x.share)}
            </p>
          </article>
        ))}
        <button
          onClick={() =>
            csv(
              [
                [
                  "Name",
                  "Paid paise",
                  "Share paise",
                  "Net paise",
                  "Expenses",
                  "Sent paise",
                  "Received paise",
                ],
                ...d.members.map((x) => [
                  x.member_name,
                  x.paid,
                  x.share,
                  x.net,
                  x.visits,
                  x.sent,
                  x.received,
                ]),
              ],
              "members",
            )
          }
        >
          Export members CSV
        </button>
      </section>
    </>
  );
}
