import { ArrowUpRight, ArrowRight, Wallet, Scale } from "lucide-react";
import { money, type Bill } from "./api";
import { type Props } from "./controls";
import { Entry } from "./Activity";
export function Avatar({ name }: { name: string }) {
  return (
    <span
      aria-hidden="true"
      className={"avatar tone" + (name.charCodeAt(0) % 5)}
    >
      {name
        .split(/\s+/)
        .slice(0, 2)
        .map((s) => s[0])
        .join("")
        .toUpperCase()}
    </span>
  );
}
export function Dashboard({
  d,
  save,
  go,
  edit,
}: Props & { go: (page: string) => void; edit: (b: Bill) => void }) {
  const me = d.members.find((x) => x.member_id === d.me)!;
  const stats = [
    [Wallet, "Group spending", money(d.total)],
    [Scale, "Outstanding", money(d.outstanding)],
  ] as const;
  const active = d.expenses.filter((x) => x.status === "active");
  const palette = [
    "#19644d",
    "#edb456",
    "#df7b54",
    "#9295d3",
    "#67b3a8",
    "#c187a2",
    "#9fa976",
  ];
  const categories = Object.entries(d.category).sort((a, b) => b[1] - a[1]);
  let start = 0;
  const slices = categories.map(([_, amount], i) => {
    const before = start;
    start += (amount / d.total) * 100;
    return palette[i % palette.length] + " " + before + "% " + start + "%";
  });
  return (
    <div className="dashboard">
      <div className="stack">
        <div className="hero">
          <div>
            <span>
              {me.net > 0
                ? "You get back"
                : me.net < 0
                  ? "You owe"
                  : "Your balance"}
            </span>
            <h2>{money(Math.abs(me.net))}</h2>
            <button
              onClick={() =>
                go(
                  d.members.length === 1 && me.role === "admin"
                    ? "Friends"
                    : "Settle",
                )
              }
            >
              {d.members.length === 1 && me.role === "admin"
                ? "Add a friend"
                : me.net
                  ? "Settle up"
                  : "View payments"}{" "}
              <ArrowUpRight size={17} />
            </button>
          </div>
          <img alt="" src="/wallet.svg" />
          <div className="personal">
            <div>
              <small>You paid</small>
              <b>{money(me.paid)}</b>
            </div>
            <div>
              <small>Your share</small>
              <b>{money(me.share)}</b>
            </div>
          </div>
        </div>
        {d.settlements.some(
          (x) => x.status === "pending" && x.to_member_id === d.me,
        ) && (
          <aside className="requests">
            Did you receive a payment?
            <button onClick={() => go("Settle")}>Review</button>
          </aside>
        )}
        <section className="stats">
          {stats.map(([Icon, title, value]) => (
            <div key={title}>
              <Icon size={19} />
              <small>{title}</small>
              <strong>{value}</strong>
            </div>
          ))}
        </section>
        {d.reviews.length > 0 && (
          <section className="reviews">
            <h2>Needs review · {d.reviews.length}</h2>
            {d.reviews.map((b) => (
              <Entry
                key={b.expense_id + b.updated_at}
                {...{ d, save, edit, b }}
              />
            ))}
          </section>
        )}
        <section>
          <div className="row">
            <h2>Recent expenses</h2>
            <button className="link" onClick={() => go("History")}>
              View all <ArrowRight size={15} />
            </button>
          </div>
          {active.length === 0 && (
            <div className="empty">
              <Wallet />
              Tap Add expense to record your first bill.
            </div>
          )}
          {active.slice(0, 5).map((b) => (
            <Entry
              key={b.expense_id + b.updated_at}
              {...{ d, save, edit, b }}
            />
          ))}
        </section>
      </div>
      <div className="stack">
        <section>
          <div className="row">
            <h2>Group balances</h2>
            <button className="link" onClick={() => go("Friends")}>
              Friends <ArrowRight size={15} />
            </button>
          </div>
          {d.members.slice(0, 6).map((x) => (
            <div className="person" key={x.member_id}>
              <Avatar name={x.member_name} />
              <div className="grow">
                <strong>
                  {x.member_name}
                  {x.member_id === d.me ? " (you)" : ""}
                </strong>
                <small>
                  {x.visits} {x.visits === 1 ? "expense" : "expenses"}
                </small>
              </div>
              <b
                className={
                  x.net < 0 ? "debit" : x.net > 0 ? "credit" : "neutral"
                }
              >
                {x.net > 0 ? "+" : ""}
                {x.net ? money(x.net) : "Settled"}
              </b>
            </div>
          ))}
          {d.members.length === 1 && me.role === "admin" && (
            <p>
              Add friends to start splitting expenses. You can also track your
              own spending here.
            </p>
          )}
        </section>
        {d.total > 0 && (
          <section>
            <div className="row">
              <h2>Spending mix</h2>
              <button className="link" onClick={() => go("Reports")}>
                Reports <ArrowRight size={15} />
              </button>
            </div>
            <div
              className="ring"
              style={{
                background: slices.length
                  ? "conic-gradient(" + slices.join(",") + ")"
                  : "#e7eee9",
              }}
            >
              <div>
                <small>All time</small>
                <strong>{money(d.total)}</strong>
              </div>
            </div>
            {categories.length ? (
              categories.map(([k, v], i) => (
                <div key={k} className="row">
                  <span>
                    <i style={{ background: palette[i % palette.length] }} />
                    {k}
                  </span>
                  <b>{money(v)}</b>
                </div>
              ))
            ) : (
              <small className="center">
                Add a bill to see spending by category.
              </small>
            )}
          </section>
        )}
      </div>
    </div>
  );
}
