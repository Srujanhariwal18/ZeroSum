import { useState } from "react";
import { api, money, type Bill, type Summary } from "./api";
import { type Props, people } from "./controls";
import {
  ShoppingBasket,
  House,
  Lightbulb,
  Plane,
  Bus,
  ShoppingBag,
  Gamepad2,
  HeartPulse,
  BookOpen,
  Gift,
  Calendar,
  Armchair,
  CupSoda,
  Coffee,
  Cookie,
  Sunrise,
  Utensils,
  Moon,
  ReceiptText,
  ChevronDown,
  History,
} from "lucide-react";

type Log = {
  log_id: string;
  member_id: string;
  created_at: string;
  action: string;
  details: {
    reason?: string;
    before?: Record<string, unknown>;
    after?: Record<string, unknown>;
  };
};
function Snapshot({ value }: { value?: Record<string, unknown> }) {
  if (!value) return null;
  return (
    <div>
      {String(value.description || value.member_name || "Payment")}{" "}
      {value.amount_paise ? money(Number(value.amount_paise)) : ""} ·{" "}
      {String(value.status || "")}
    </div>
  );
}
export function Audit({ d, id }: { d: Summary; id?: string }) {
  const [logs, set] = useState<Log[]>([]),
    [error, E] = useState(""),
    [done, D] = useState(false);
  const names = Object.fromEntries(people(d));
  async function load(offset: number) {
    try {
      const batch: Log[] = await api(
        id ? "expenses/" + id + "/activity" : "audit?offset=" + offset,
      );
      set(offset ? [...logs, ...batch] : batch);
      E("");
      D(!!id || batch.length < 30);
    } catch (e) {
      E(String(e));
    }
  }
  return (
    <details
      className="audit"
      onToggle={(e) => {
        if (e.currentTarget.open) load(0);
      }}
    >
      <summary>
        <History size={16} /> {id ? "Change history" : "Admin activity log"}
      </summary>
      {error && <p role="alert">{error}</p>}
      {logs.map((log) => (
        <article key={log.log_id}>
          <b>
            {names[log.member_id]} ·{" "}
            {log.action
              .replace(/\/api\/|[a-f0-9-]{36}\/?/g, "")
              .replaceAll("/", " ")}
          </b>
          <small>{new Date(log.created_at).toLocaleString("en-IN")}</small>
          {log.details.reason && <p>{log.details.reason}</p>}
          <Snapshot value={log.details.before} />
          <Snapshot value={log.details.after} />
          {log.details.after && (
            <details>
              <summary>Record details</summary>
              <pre>{JSON.stringify(log.details, null, 2)}</pre>
            </details>
          )}
        </article>
      ))}
      {!done && logs.length > 0 && (
        <button onClick={() => load(logs.length)}>Load older events</button>
      )}
    </details>
  );
}
const icons: Record<string, typeof Coffee> = {
  Groceries: ShoppingBasket,
  Rent: House,
  Utilities: Lightbulb,
  Travel: Plane,
  Transport: Bus,
  Shopping: ShoppingBag,
  Dining: Utensils,
  Entertainment: Gamepad2,
  Health: HeartPulse,
  Education: BookOpen,
  Subscriptions: Calendar,
  Gifts: Gift,
  Household: Armchair,
  Tea: CupSoda,
  Coffee,
  Snacks: Cookie,
  Breakfast: Sunrise,
  Lunch: Utensils,
  Dinner: Moon,
};
export function Entry({
  d,
  b,
  edit,
  save,
}: Props & { b: Bill; edit: (b: Bill) => void }) {
  const names = Object.fromEntries(people(d)),
    owner = d.members.find((x) => x.member_id === d.me)?.role === "admin";
  const mine = b.paid_by_member_id === d.me;
  const path = "expenses/" + b.expense_id;
  const Icon = icons[b.category] || ReceiptText;
  function act(action: string) {
    const reason =
      action === "approve"
        ? ""
        : prompt(
            action === "dispute"
              ? "What needs correcting? This pauses the bill."
              : "Record why you are " +
                  (action === "reject"
                    ? "removing this bill"
                    : "returning this bill for approval"),
          );
    if (reason === null || (!reason.trim() && action !== "approve")) return;
    save(path + "/" + action, "PATCH", { version: b.updated_at, reason });
  }
  return (
    <details className="entry">
      <summary>
        <span className={"badge " + b.category}>
          <Icon size={21} />
        </span>
        <span className="grow">
          <strong>{b.description}</strong>
          <small>
            {mine ? "You" : names[b.paid_by_member_id]} paid ·{" "}
            {Object.keys(b.shares).length} in split
          </small>
        </span>
        <span className="right">
          <b>{money(b.amount_paise)}</b>
          <small>
            {b.status === "active"
              ? new Date(b.expense_date + "T12:00:00").toLocaleDateString(
                  "en-IN",
                  { day: "numeric", month: "short", year: "2-digit" },
                )
              : b.status}
          </small>
        </span>
        <ChevronDown size={16} />
      </summary>
      <div className="inside">
        <small>
          {b.category} · {b.expense_date} · Recorded by {names[b.created_by]}
        </small>
        {Object.entries(b.shares).map(([k, n]) => (
          <div className="row" key={k}>
            {names[k]}
            <b>{money(n)}</b>
          </div>
        ))}
        {b.notes && <p>{b.notes}</p>}
        {b.status !== "active" && <p>Excluded from balances until approved.</p>}
        <div className="buttons">
          {b.status === "pending" && mine && (
            <button className="primary" onClick={() => act("approve")}>
              Approve bill
            </button>
          )}
          {b.status === "disputed" && owner && (
            <>
              <button onClick={() => act("resolve")}>
                Return for approval
              </button>
              <button onClick={() => act("reject")}>Reject bill</button>
            </>
          )}
          {b.status !== "disputed" && (owner || d.me in b.shares) && (
            <button onClick={() => act("dispute")}>Dispute</button>
          )}
          {(owner || b.created_by === d.me) && (
            <>
              {b.status !== "disputed" && (
                <button onClick={() => edit(b)}>Edit</button>
              )}
              <button
                className="danger"
                onClick={() =>
                  confirm("Delete expense and recalculate balances?") &&
                  save(path, "DELETE", { version: b.updated_at })
                }
              >
                Delete
              </button>
            </>
          )}
        </div>
        <Audit d={d} id={b.expense_id} />
      </div>
    </details>
  );
}
