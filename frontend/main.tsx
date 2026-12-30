import { useState, useEffect, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import {
  api,
  money,
  paise,
  today,
  preview,
  categories,
  csv,
  type Summary,
  type Bill,
  type Transfer,
} from "./api";
import "./style.css";

type Save = (path: string, method: string, data?: object) => void;
function Field({
  label,
  ...props
}: { label: string } & React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label>
      {label}
      <input {...props} />
    </label>
  );
}
function Select({
  label,
  options,
  ...props
}: {
  label: string;
  options: string[][];
} & React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <label>
      {label}
      <select {...props}>
        {options.map(([id, name]) => (
          <option key={id} value={id}>
            {name}
          </option>
        ))}
      </select>
    </label>
  );
}
function Form({
  children,
  submit,
  title,
}: {
  children: ReactNode;
  submit: (data: Record<string, string>) => void;
  title: string;
}) {
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        submit(
          Object.fromEntries(new FormData(e.currentTarget)) as Record<
            string,
            string
          >,
        );
      }}
    >
      {children}
      <button className="primary">{title}</button>
    </form>
  );
}
function Login({ save }: { save: Save }) {
  const [first, set] = useState(false);
  const known = !!localStorage.member;
  return (
    <section>
      <h2>
        {known
          ? "Unlock this device"
          : first
            ? "Create your group"
            : "Join your friends"}
      </h2>
      <p>
        {known
          ? "Leave blank if you did not set a PIN."
          : "Use a private browser profile on your own device. Keep site data to retain access."}
      </p>
      <Form
        title={known ? "Unlock" : first ? "Create group" : "Join group"}
        submit={(b) =>
          save(
            known ? "unlock" : first ? "group/create" : "group/join",
            "POST",
            b,
          )
        }
      >
        {!known && (
          <>
            <Field label="Your name" name="name" required maxLength={70} />
            <Field
              label={
                first
                  ? "Owner setup key"
                  : "Invitation or personal activation code"
              }
              type="password"
              name="code"
              required
              autoComplete="off"
            />
          </>
        )}
        <Field
          label={known ? "PIN" : "Optional PIN (6–12 digits)"}
          type="password"
          name="pin"
          inputMode="numeric"
          pattern="[0-9]{6,12}"
          autoComplete="off"
        />
      </Form>
      {!known && (
        <button onClick={() => set(!first)}>
          {first ? "Join an existing group" : "Create the first group"}
        </button>
      )}
    </section>
  );
}
function people(d: Summary, active = false) {
  return d.members
    .filter((x) => !active || x.status === "active")
    .map((x) => [
      x.member_id,
      x.member_name + (x.status === "active" ? "" : " (inactive)"),
    ]);
}
function Amount({
  value,
  change,
}: {
  value: string;
  change: (s: string) => void;
}) {
  return (
    <Field
      label="Amount (₹)"
      inputMode="decimal"
      required
      pattern="[0-9]{1,9}([.][0-9]{1,2})?"
      value={value}
      onChange={(e) => change(e.target.value)}
    />
  );
}
function ExpenseForm({ d, b, save }: { d: Summary; b?: Bill; save: Save }) {
  const active = people(d, true);
  const [payer, setP] = useState(b?.paid_by_member_id || d.me);
  const [ids, set] = useState(
    b ? Object.keys(b.shares) : active.map((x) => x[0]),
  );
  const [amount, setA] = useState(b ? String(b.amount_paise / 100) : "");
  const selected = [payer, ...ids.filter((id) => id !== payer)];
  const invalid = selected.filter((id) => !active.some((x) => x[0] === id));
  const names = Object.fromEntries(people(d));
  return (
    <section>
      <h2>{b ? "Edit expense" : "Add expense"}</h2>
      <Form
        title="Save expense"
        submit={(fields) =>
          save(
            b ? "expenses/" + b.expense_id : "expenses",
            b ? "PUT" : "POST",
            {
              ...fields,
              amount_paise: paise(amount),
              participants: selected,
              paid_by_member_id: payer,
            },
          )
        }
      >
        <Field
          label="Description"
          name="description"
          maxLength={120}
          defaultValue={b?.description}
          required
        />
        <div className="grid">
          <Amount value={amount} change={setA} />
          <Select
            label="Category"
            name="category"
            options={categories.map((c) => [c, c])}
            defaultValue={b?.category}
          />
          <Select
            label="Paid by"
            options={active}
            value={payer}
            onChange={(e) => {
              setP(e.target.value);
              set([...new Set([...ids, e.target.value])]);
            }}
          />
          <Field
            label="Expense date"
            type="date"
            name="expense_date"
            required
            defaultValue={b?.expense_date || today()}
          />
        </div>
        <fieldset>
          <legend>
            Split with {selected.length}{" "}
            {selected.length === 1 ? "person" : "people"}
          </legend>
          <div className="row">
            <button type="button" onClick={() => set(active.map((x) => x[0]))}>
              All active
            </button>
            <button type="button" onClick={() => set([payer])}>
              Payer only
            </button>
          </div>
          {active.map(([id, name]) => (
            <label key={id} className="check">
              <input
                type="checkbox"
                checked={selected.includes(id)}
                disabled={id === payer}
                onChange={(e) =>
                  set(
                    e.target.checked
                      ? [...ids, id]
                      : ids.filter((i) => i !== id),
                  )
                }
              />
              {name}
              {id === payer ? " · payer" : ""}
            </label>
          ))}
          {invalid.length > 0 && (
            <p role="alert">
              Inactive participants must be removed. Choose an active payer and
              reset the split.
            </p>
          )}
        </fieldset>
        <div>
          <strong>Split preview</strong>
          {preview(paise(amount), selected).map((x) => (
            <div className="row" key={x.id}>
              {names[x.id]}
              <b>{money(x.amount)}</b>
            </div>
          ))}
        </div>
        <Field
          label="Notes (optional)"
          name="notes"
          defaultValue={b?.notes}
          maxLength={500}
        />
      </Form>
    </section>
  );
}
type Props = { d: Summary; save: Save };
function Settle({ d, save }: { d: Summary; save: Save }) {
  const names = Object.fromEntries(people(d));
  const admin = d.members.find((x) => x.member_id === d.me)?.role === "admin";
  const [from, F] = useState(d.me),
    [to, T] = useState(""),
    [amount, A] = useState("");
  function fill(s: Transfer) {
    F(s.from_member_id);
    T(s.to_member_id);
    A(String(s.amount_paise / 100));
    document.getElementById("payment")?.scrollIntoView();
  }
  return (
    <>
      <section>
        <h2>Suggested repayments</h2>
        {!d.suggestions.length && <p>Everyone is settled.</p>}
        {d.suggestions.map((s) => (
          <div className="row" key={s.from_member_id + s.to_member_id}>
            {names[s.from_member_id]} → {names[s.to_member_id]} ·{" "}
            {money(s.amount_paise)}
            {(admin || [s.from_member_id, s.to_member_id].includes(d.me)) && (
              <button onClick={() => fill(s)}>Use amount</button>
            )}
          </div>
        ))}
      </section>
      <section id="payment">
        <h2>Record repayment</h2>
        <Form
          title="Save repayment"
          submit={(b) =>
            save("settlements", "POST", {
              ...b,
              from_member_id: from,
              to_member_id: to,
              amount_paise: paise(amount),
            })
          }
        >
          <div className="grid">
            <Select
              label="Sender"
              value={from}
              options={people(d)}
              onChange={(e) => {
                F(e.target.value);
                if (e.target.value === to) T("");
              }}
            />
            <Select
              label="Receiver"
              required
              value={to}
              options={[
                ["", "Select receiver"],
                ...people(d).filter((x) => x[0] !== from),
              ]}
              onChange={(e) => T(e.target.value)}
            />
            <Amount value={amount} change={A} />
            <Field
              label="Payment date"
              name="settlement_date"
              type="date"
              defaultValue={today()}
              required
            />
          </div>
          <Select
            key={to}
            label="Status"
            name="status"
            options={
              admin || to === d.me
                ? [
                    ["pending", "Pending"],
                    ["confirmed", "Confirmed"],
                  ]
                : [["pending", "Pending"]]
            }
          />
          <small>
            Only the receiver or admin can confirm. Pending payments leave
            balances unchanged.
          </small>
          <Field label="Notes (optional)" name="notes" maxLength={500} />
        </Form>
      </section>
      <section>
        <h2>Payment history</h2>
        {!d.settlements.length && "No repayments recorded."}
        {d.settlements.map((s) => {
          const can = admin || s.to_member_id === d.me;
          return (
            <article key={s.settlement_id}>
              <strong>
                {names[s.from_member_id]} → {names[s.to_member_id]} ·{" "}
                {money(s.amount_paise)}
              </strong>
              <p>
                {s.settlement_date} · {s.status} {s.notes}
              </p>
              {s.status === "pending" && can && (
                <button
                  onClick={() =>
                    save("settlements/" + s.settlement_id + "/confirm", "PATCH")
                  }
                >
                  Confirm received
                </button>
              )}
              {s.status !== "cancelled" &&
                (can ||
                  (s.from_member_id === d.me && s.status === "pending")) && (
                  <button
                    onClick={() =>
                      confirm("Cancel this repayment?") &&
                      save(
                        "settlements/" + s.settlement_id + "/cancel",
                        "PATCH",
                      )
                    }
                  >
                    Cancel repayment
                  </button>
                )}
            </article>
          );
        })}
      </section>
    </>
  );
}
function Members({ d, save }: Props) {
  const admin = d.members.find((x) => x.member_id === d.me)?.role === "admin";
  return (
    <>
      {admin && (
        <section>
          <h2>Invite friends</h2>
          <button
            onClick={() =>
              confirm("Replace the shared invitation code?") &&
              save("group/invite", "POST")
            }
          >
            Generate new shared code
          </button>
          <Form title="Add member" submit={(b) => save("members", "POST", b)}>
            <Field
              label="Or add a friend by name"
              name="name"
              required
              maxLength={70}
            />
          </Form>
          <small>
            Give this friend their personal activation code to join with this
            name.
          </small>
        </section>
      )}
      {d.members.map((x) => (
        <section key={x.member_id}>
          <div className="row">
            <h3>
              {x.member_name} · {x.status}
            </h3>
            <strong>{money(x.net)}</strong>
          </div>
          <p>
            Paid {money(x.paid)} · Share {money(x.share)} · {x.visits} visits
          </p>
          <p>
            Sent {money(x.sent)} · Received {money(x.received)}
          </p>
          {(admin || x.member_id === d.me) && (
            <details>
              <summary>Manage member</summary>
              <Form
                title="Rename"
                submit={(b) => save("members/" + x.member_id, "PATCH", b)}
              >
                <Field
                  label="Name"
                  name="name"
                  required
                  defaultValue={x.member_name}
                />
              </Form>
              {admin && x.member_id !== d.me && x.status === "active" && (
                <button
                  onClick={() =>
                    confirm(
                      "Deactivate " +
                        x.member_name +
                        "? History and balances will remain.",
                    ) && save("members/" + x.member_id + "/deactivate", "PATCH")
                  }
                >
                  Deactivate
                </button>
              )}
            </details>
          )}
        </section>
      ))}
    </>
  );
}

function History({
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
  const bills = d.expenses
    .filter(
      (e) =>
        e.status === "active" &&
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
          <div className="grid">
            <Field
              label="Search descriptions"
              value={q}
              onChange={(e) => Q(e.target.value)}
            />
            <Select
              label="Participant"
              options={[["", "Everyone"], ...people(d)]}
              onChange={(e) => W(e.target.value)}
            />
            <Select
              label="Category"
              options={[
                ["", "All categories"],
                ...categories.map((c) => [c, c]),
              ]}
              onChange={(e) => C(e.target.value)}
            />
            <Select
              label="View by"
              options={[
                ["date", "Day"],
                ["month", "Month"],
              ]}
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
          <p>
            {bills.length} visits ·{" "}
            {money(bills.reduce((n, b) => n + b.amount_paise, 0))}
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
                    "Notes",
                    "Participant shares in paise",
                  ],
                  ...bills.map((b) => [
                    b.expense_date,
                    b.description,
                    b.category,
                    names[b.paid_by_member_id],
                    b.amount_paise,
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
      {!bills.length && <p>No expenses yet for this view.</p>}
      {bills.slice(0, home ? 5 : undefined).map((b) => (
        <details key={b.expense_id}>
          <summary>
            {b.description} · {money(b.amount_paise)}
            <small>
              {b.expense_date} · {names[b.paid_by_member_id]} paid ·{" "}
              {b.category}
            </small>
          </summary>
          {Object.entries(b.shares).map(([k, v]) => (
            <div className="row" key={k}>
              {names[k]}
              <b>{money(v)}</b>
            </div>
          ))}
          <p>{b.notes}</p>
          {(b.created_by === d.me ||
            d.members.find((x) => x.member_id === d.me)?.role === "admin") && (
            <>
              <button onClick={() => edit(b)}>Edit</button>
              <button
                onClick={() =>
                  confirm("Remove expense and recalculate balances?") &&
                  save("expenses/" + b.expense_id, "DELETE")
                }
              >
                Delete
              </button>
            </>
          )}
        </details>
      ))}
    </section>
  );
}
function Reports({ d }: { d: Summary }) {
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
                  "Visits",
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
function App() {
  const [d, set] = useState<Summary>(),
    [page, go] = useState("Home"),
    [bill, edit] = useState<Bill>(),
    [busy, B] = useState(false),
    [error, E] = useState(""),
    [notice, N] = useState("");
  function navigate(p: string, b?: Bill) {
    edit(b);
    go(p);
    E("");
    window.scrollTo(0, 0);
  }
  async function sync(path = "", method = "GET", body?: object) {
    if (busy) return;
    B(true);
    E("");
    try {
      if (path) {
        const result = await api(path, method, body);
        const code = result.invite || result.activation;
        N(
          code
            ? (result.invite
                ? "Shared invitation code • "
                : "Personal activation code • ") + code
            : result.duplicate
              ? "Already saved."
              : "Saved.",
        );
        navigate(
          path.startsWith("members")
            ? "Friends"
            : path.startsWith("settlements")
              ? "Settle"
              : "Home",
        );
        set(undefined);
      }
      if (sessionStorage.token) set(await api("analytics/overview"));
    } catch (e) {
      if (!sessionStorage.token) set(undefined);
      E((e as Error).message);
      window.scrollTo(0, 0);
    } finally {
      B(false);
    }
  }
  useEffect(() => {
    if (sessionStorage.token) void sync();
  }, []);
  const me = d?.members.find((x) => x.member_id === d.me);
  const props = { d: d!, save: sync };
  return (
    <main>
      <header className="row">
        <h1>Friends Expense Tracker</h1>
        {localStorage.member && sessionStorage.token && (
          <div>
            <button onClick={() => sync()} disabled={busy}>
              Refresh
            </button>
            <button
              disabled={busy}
              onClick={() => {
                sessionStorage.clear();
                N("");
                set(undefined);
                navigate("Home");
              }}
            >
              Lock
            </button>
          </div>
        )}
      </header>
      {d && (
        <nav>
          {[
            "Home",
            "History",
            "Settle",
            "Friends",
            "Reports",
            "Add expense",
          ].map((p) => (
            <button
              key={p}
              disabled={busy}
              className={p === "Add expense" ? "primary" : ""}
              aria-current={page === p ? "page" : undefined}
              onClick={() => navigate(p)}
            >
              {p}
            </button>
          ))}
        </nav>
      )}
      {error && <p role="alert">{error}</p>}
      {notice && (
        <aside role="status">
          {notice} <button onClick={() => N("")}>Dismiss</button>
        </aside>
      )}
      {busy && <p role="status">Updating…</p>}
      <fieldset className="content" disabled={busy}>
        {!d || !me ? (
          !sessionStorage.token && <Login save={sync} />
        ) : (
          <>
            {page === "Home" && (
              <section>
                <h2>
                  {me.member_name},{" "}
                  {me.net > 0
                    ? "you get back " + money(me.net)
                    : me.net < 0
                      ? "you owe " + money(-me.net)
                      : "you’re settled"}
                </h2>
                <div className="grid">
                  {[
                    ["Group spending", money(d.total)],
                    ["My contribution", money(me.paid)],
                    ["My share", money(me.share)],
                    ["Group outstanding", money(d.outstanding)],
                    ["Total visits", d.visits],
                  ].map(([label, value]) => (
                    <div key={label}>
                      <small>{label}</small>
                      <strong>{value}</strong>
                    </div>
                  ))}
                </div>
              </section>
            )}
            {["Home", "History"].includes(page) && (
              <History
                key={page}
                {...props}
                home={page === "Home"}
                edit={(b) => navigate("Add expense", b)}
              />
            )}
            {page === "Home" && (
              <section>
                <h2>Member balances</h2>
                <small>
                  Positive balances are receivable. Negative balances are
                  payable.
                </small>
                {d.members.map((x) => (
                  <div className="row" key={x.member_id}>
                    {x.member_name}
                    <b>{money(x.net)}</b>
                  </div>
                ))}
              </section>
            )}
            {page === "Friends" && <Members {...props} />}
            {page === "Add expense" && <ExpenseForm {...props} b={bill} />}
            {page === "Settle" && <Settle {...props} />}
            {page === "Reports" && <Reports d={d} />}
          </>
        )}
      </fieldset>
    </main>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
if (import.meta.env.PROD && "serviceWorker" in navigator)
  navigator.serviceWorker.register("/sw.js");
