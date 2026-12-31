import { useState } from "react";
import { money, paise, today, type Summary, type Transfer } from "./api";
import { Field, Select, Form, people, Amount, type Save } from "./controls";
export function Settle({ d, save }: { d: Summary; save: Save }) {
  const names = Object.fromEntries(people(d));
  const admin = d.members.find((x) => x.member_id === d.me)?.role === "admin";
  const [from, F] = useState(d.me),
    [to, T] = useState(""),
    [amount, A] = useState("");
  const [open, show] = useState(false);
  function reveal() {
    show(true);
    requestAnimationFrame(() =>
      document.getElementById("payment")?.scrollIntoView({ block: "center" }),
    );
  }
  function fill(s: Transfer) {
    F(s.from_member_id);
    T(s.to_member_id);
    A(String(s.amount_paise / 100));
    reveal();
  }
  return (
    <>
      <section>
        <h2>Who pays whom</h2>
        {d.suggestions.length > 0 && (
          <p>Pay outside ZeroSum, then record it here.</p>
        )}
        {!d.suggestions.length && <p>Everyone is settled.</p>}
        {d.suggestions.map((s) => (
          <div className="row" key={s.from_member_id + s.to_member_id}>
            <strong>
              {s.from_member_id === d.me
                ? "You owe"
                : names[s.from_member_id] + " owes"}{" "}
              {s.to_member_id === d.me ? "you" : names[s.to_member_id]}{" "}
              {money(s.amount_paise)}
            </strong>
            {d.settlements.some(
              (p) =>
                p.status === "pending" &&
                p.from_member_id === s.from_member_id &&
                p.to_member_id === s.to_member_id,
            ) ? (
              <small>Awaiting confirmation · See below</small>
            ) : (
              (admin || [s.from_member_id, s.to_member_id].includes(d.me)) && (
                <button className="primary" onClick={() => fill(s)}>
                  Use amount
                </button>
              )
            )}
          </div>
        ))}
        {!open && (
          <button
            className="link"
            onClick={() => {
              F(d.me);
              T("");
              A("");
              reveal();
            }}
          >
            Record a payment
          </button>
        )}
      </section>
      {open && (
        <section id="payment">
          <div className="row">
            <h2>Record repayment</h2>
            <button className="link" onClick={() => show(false)}>
              Cancel
            </button>
          </div>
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
            </div>
            {admin || to === d.me ? (
              <Select
                key={to}
                label="Status"
                name="status"
                options={[
                  ["pending", "Wait for confirmation"],
                  ["confirmed", "Payment received"],
                ]}
              />
            ) : (
              <input name="status" type="hidden" value="pending" />
            )}
            <small>
              Balances change when the receiver or admin confirms payment.
            </small>
            <details className="extra">
              <summary>Date &amp; notes</summary>
              <Field
                label="Payment date"
                name="settlement_date"
                type="date"
                defaultValue={today()}
                required
              />
              <Field label="Notes (optional)" name="notes" maxLength={500} />
            </details>
          </Form>
        </section>
      )}
      <section>
        <h2>Payment history</h2>
        {!d.settlements.length && "No repayments recorded."}
        {[...d.settlements]
          .sort(
            (a, b) =>
              Number(b.status === "pending") - Number(a.status === "pending"),
          )
          .map((s) => {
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
                    className="primary"
                    onClick={() =>
                      save(
                        "settlements/" + s.settlement_id + "/confirm",
                        "PATCH",
                      )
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
