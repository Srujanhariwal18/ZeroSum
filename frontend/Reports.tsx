import { useState } from "react";
import { csv, money, type Summary } from "./api";
import { Select } from "./controls";
export function Reports({ d }: { d: Summary }) {
  const [period, P] = useState<"daily" | "weekly" | "monthly" | "category">(
    "monthly",
  );
  const rows = Object.entries(d[period]).sort(([a], [b]) => b.localeCompare(a));
  const max = rows.reduce((n, x) => Math.max(n, x[1]), 1);
  return (
    <>
      <section>
        <h2>Group spending</h2>
        <Select
          label="Breakdown"
          options={["daily", "weekly", "monthly", "category"].map((k) => [
            k,
            k,
          ])}
          value={period}
          onChange={(e) => P(e.target.value as typeof period)}
        />
        {rows.map(([k, v]) => (
          <article key={k}>
            <div className="row">
              {k}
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
        <h2>Individual contributions</h2>
        {d.members.map((x) => (
          <article key={x.member_id}>
            <b>{x.member_name}</b>
            <p>
              Paid {money(x.paid)} (
              {d.total ? ((100 * x.paid) / d.total).toFixed(1) : 0}%) · Spent{" "}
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
