import { useState } from "react";
import {
  money,
  paise,
  today,
  preview,
  categories,
  type Bill,
  type Summary,
} from "./api";
import { Field, Select, Form, people, Amount, type Save } from "./controls";
export function ExpenseForm({
  d,
  b,
  save,
}: {
  d: Summary;
  b?: Bill;
  save: Save;
}) {
  const active = people(d, true);
  const [payer, setP] = useState(b?.paid_by_member_id || d.me);
  const [ids, set] = useState(
    b ? Object.keys(b.shares) : active.map((x) => x[0]),
  );
  const [amount, setA] = useState(b ? String(b.amount_paise / 100) : "");
  const selected = [payer, ...ids.filter((id) => id !== payer)];
  const [exact, X] = useState(
    !!b &&
      preview(b.amount_paise, selected).some(
        (x) => x.amount !== b.shares[x.id],
      ),
  );
  const [values, V] = useState<Record<string, string>>(
    Object.fromEntries(
      Object.entries(b?.shares || {}).map(([k, n]) => [k, String(n / 100)]),
    ),
  );
  const custom = Object.fromEntries(
    selected.map((k) => [k, paise(values[k] || "0")]),
  );
  const remaining =
    paise(amount) - Object.values(custom).reduce((a, b) => a + b, 0);
  const invalid = selected.filter((id) => !active.some((x) => x[0] === id));
  const names = Object.fromEntries(people(d));
  return (
    <section className="editor">
      <h2>Bill details</h2>
      <Form
        title="Save expense"
        submit={(fields) =>
          save(
            b ? "expenses/" + b.expense_id : "expenses",
            b ? "PUT" : "POST",
            {
              ...fields,
              version: b?.updated_at,
              amount_paise: paise(amount),
              custom_shares: exact ? custom : undefined,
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
          <div className="row">
            <strong>Split preview</strong>
            <div>
              <button
                type="button"
                aria-pressed={!exact}
                onClick={() => X(false)}
              >
                Equal
              </button>
              <button
                type="button"
                aria-pressed={exact}
                onClick={() => X(true)}
              >
                Exact amounts
              </button>
            </div>
          </div>
          {exact ? (
            <>
              <div className="grid">
                {selected.map((k) => (
                  <Field
                    key={k}
                    label={names[k] + " (₹)"}
                    value={values[k] || ""}
                    required
                    pattern="[0-9]{1,9}([.][0-9]{1,2})?"
                    inputMode="decimal"
                    onChange={(e) => V({ ...values, [k]: e.target.value })}
                  />
                ))}
              </div>
              <p aria-live="polite">
                {money(Math.abs(remaining))}{" "}
                {remaining < 0 ? "over total" : "remaining"}
              </p>
            </>
          ) : (
            <>
              {preview(paise(amount), selected).map((x) => (
                <div className="row" key={x.id}>
                  {names[x.id]}
                  <b>{money(x.amount)}</b>
                </div>
              ))}
            </>
          )}
        </div>
        {payer !== d.me && (
          <p className="hint">
            The payer will need to approve this bill before balances change.
          </p>
        )}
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
