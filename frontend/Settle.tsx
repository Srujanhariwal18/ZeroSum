import { useState } from "react";
import { money, paise, today, type Summary, type Transfer } from "./api";
import { Field, Select, Form, people, Amount, type Save } from "./controls";
export function Settle({ d, save }: { d: Summary; save: Save }) {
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
        <p>
          {d.members.filter((m) => m.net).length > 16
            ? "Largest balances matched first"
            : "Minimum transfers for current balances"}
        </p>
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
