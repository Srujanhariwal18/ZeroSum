import { useState } from "react";
import { categories, csv, money, type Bill } from "./api";
import { Field, Select, people, type Props } from "./controls";
export function History({
  d,
  save,
  edit,
  home,
}: { edit: (b: Bill) => void; home: boolean } & Props) {
  const [q, Q] = useState(""),
    [who, W] = useState(""),
    [category, C] = useState(""),
    [when, D] = useState(""),
    [mode, M] = useState("date");
  const names = Object.fromEntries(people(d));
  const [filter, filterBy] = useState("all"),
    [limit, more] = useState(20);
  const bills = d.expenses
    .filter(
      (e) =>
        (filter === "all" || filter === e.status) &&
        e.description.toLowerCase().includes(q.toLowerCase()) &&
        (!who || who in e.shares) &&
        (!category || category === e.category) &&
        e.expense_date.startsWith(when),
    )
    .sort((a, b) => b.expense_date.localeCompare(a.expense_date));
  return (
    <section>
      <h2>{home ? "Recent expenses" : "Expense history"}</h2>
      {!home && (
        <>
          <Field
            label="Find an expense"
            placeholder="Search descriptions…"
            value={q}
            onChange={(e) => Q(e.target.value)}
          />
          <details className="extra">
            <summary>
              Filters{" "}
              {filter !== "all" || who || category || when ? "· applied" : ""}
            </summary>
            <div className="grid">
              <Select
                label="Status"
                options={[
                  ["all", "All bills"],
                  ["active", "Approved"],
                  ["pending", "Pending"],
                  ["disputed", "Disputed"],
                ]}
                value={filter}
                onChange={(e) => filterBy(e.target.value)}
              />
              <Select
                label="Participant"
                options={[["", "Everyone"], ...people(d)]}
                value={who}
                onChange={(e) => W(e.target.value)}
              />
              <Select
                label="Category"
                options={[
                  ["", "All categories"],
                  ...categories.map((c) => [c, c]),
                ]}
                value={category}
                onChange={(e) => C(e.target.value)}
              />
              <Select
                label="View by"
                options={[
                  ["date", "Day"],
                  ["month", "Month"],
                ]}
                value={mode}
                onChange={(e) => {
                  M(e.target.value);
                  D("");
                }}
              />
              <Field
                label="Period"
                type={mode}
                value={when}
                onChange={(e) => D(e.target.value)}
              />
            </div>
            <button
              className="link"
              onClick={() => {
                filterBy("all");
                W("");
                C("");
                D("");
                M("date");
                Q("");
              }}
            >
              Clear all
            </button>
          </details>
          <p>
            {bills.length} {bills.length === 1 ? "expense" : "expenses"} ·
            Approved total{" "}
            {money(
              bills
                .filter((x) => x.status === "active")
                .reduce((n, b) => n + b.amount_paise, 0),
            )}
          </p>
          <button
            onClick={() =>
              csv(
                [
                  [
                    "Date",
                    "Description",
                    "Category",
                    "Payer",
                    "Total paise",
                    "Status",
                    "Notes",
                    "Participant shares in paise",
                  ],
                  ...bills.map((b) => [
                    b.expense_date,
                    b.description,
                    b.category,
                    names[b.paid_by_member_id],
                    b.amount_paise,
                    b.status,
                    b.notes,
                    JSON.stringify(
                      Object.entries(b.shares).map(([k, v]) => [names[k], v]),
                    ),
                  ]),
                ],
                "expenses",
              )
            }
          >
            Export filtered CSV
          </button>
        </>
      )}
      {!bills.length && <p>No matching bills.</p>}
      {bills.slice(0, limit).map((b) => (
        <Entry key={b.expense_id + b.updated_at} {...{ d, b, edit, save }} />
      ))}
      {bills.length > limit && (
        <button onClick={() => more(limit + 20)}>Show more</button>
      )}
    </section>
  );
}
import { Entry } from "./Activity";
