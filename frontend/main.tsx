import { useState, useRef, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  LayoutDashboard,
  ReceiptText,
  ArrowLeftRight,
  Users,
  ChartPie,
  LockKeyhole,
  RefreshCw,
  Plus,
  X,
  ArrowLeft,
  Copy,
  ShieldCheck,
} from "lucide-react";
import { api, type Summary, type Bill } from "./api";
import { Dashboard, Avatar } from "./Dashboard";
import { ExpenseForm } from "./ExpenseForm";
import { History } from "./History";
import { Settle } from "./Settle";
import { Members } from "./Members";
import { Reports } from "./Reports";
import { Login } from "./Login";
import "@fontsource-variable/dm-sans/index.css";
import "@fontsource-variable/manrope/index.css";
import "./style.css";
const pages = [
  ["Home", "Overview", LayoutDashboard],
  ["History", "Expenses", ReceiptText],
  ["Settle", "Payments", ArrowLeftRight],
  ["Friends", "Friends", Users],
  ["Reports", "Reports", ChartPie],
] as const;
function Brand() {
  return (
    <div className="brand">
      <img src="/icon.svg" alt="" />
      ZeroSum
    </div>
  );
}
function App() {
  const [d, set] = useState<Summary>(),
    [page, P] = useState("Home"),
    [bill, B] = useState<Bill>(),
    [busy, wait] = useState(false),
    [error, E] = useState(""),
    [code, C] = useState(""),
    [message, M] = useState(""),
    [copied, K] = useState(false);
  const seq = useRef(0),
    writing = useRef(false);
  function go(p: string, b?: Bill) {
    seq.current++;
    P(p);
    B(b);
    E("");
    window.scrollTo(0, 0);
  }
  function lock() {
    seq.current++;
    sessionStorage.removeItem("token");
    set(undefined);
    C("");
    M("");
    go("Home");
  }
  async function refresh(target = page, quiet = false) {
    const task = ++seq.current;
    try {
      if (quiet && d && (await api("revision")).revision === d.revision) {
        if (task === seq.current)
          E((prev) => (prev.startsWith("Sync paused") ? "" : prev));
        return;
      }
      const next: Summary = await api("analytics/overview");
      if (target === "History" && next.history_count > next.expenses.length)
        next.expenses = await api("expenses");
      if (target === "Settle" && next.payment_count > next.settlements.length)
        next.settlements = await api("settlements");
      if (task === seq.current) {
        set(next);
        if (!quiet || error.startsWith("Sync paused")) E("");
      }
    } catch (e) {
      if (task !== seq.current) return;
      if (!sessionStorage.token) lock();
      E((quiet ? "Sync paused. " : "") + (e as Error).message);
    }
  }
  function navigate(p: string) {
    go(p);
    if (d) void refresh(p);
  }
  async function save(path: string, method: string, data?: object) {
    if (writing.current) return;
    writing.current = true;
    wait(true);
    seq.current++;
    E("");
    M("");
    C("");
    try {
      const result = await api(path, method, data);
      C("");
      if (result.activation && path.endsWith("recover")) {
        K(false);
        C(result.activation);
        M("Private recovery code · 15 minutes");
      } else
        M(
          result.duplicate
            ? "Already recorded"
            : result.status === "pending"
              ? "Sent for payer approval"
              : path === "unlock" || path === "device/recover"
                ? "Welcome to ZeroSum"
                : "Changes saved",
        );
      const target = path.startsWith("members")
        ? "Friends"
        : path.startsWith("settlements")
          ? "Settle"
          : page === "History"
            ? "History"
            : "Home";
      go(target);
      await refresh(target);
    } catch (e) {
      if (!sessionStorage.token && d) lock();
      E((e as Error).message);
      window.scrollTo(0, 0);
    } finally {
      writing.current = false;
      wait(false);
    }
  }
  useEffect(() => {
    if (sessionStorage.token) void refresh();
  }, []);
  useEffect(() => {
    if (!d) return;
    const tick = () => {
      if (!writing.current && !document.hidden) void refresh(page, true);
    };
    const timer = setInterval(tick, 12000);
    document.addEventListener("visibilitychange", tick);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", tick);
    };
  }, [d, page]);
  useEffect(() => {
    if (message && !code) {
      const t = setTimeout(() => M(""), 3500);
      return () => clearTimeout(t);
    }
  }, [message, code]);
  const me = d?.members.find((x) => x.member_id === d.me);
  const props = { d: d!, save },
    edit = (b: Bill) => go("Add expense", b);
  const alert = error && (
    <div role="alert">
      {error}{" "}
      <button onClick={() => E("")} aria-label="Dismiss error">
        <X size={16} />
      </button>
    </div>
  );
  if (!d || !me)
    return (
      <div className="gate">
        <div className="poster">
          <Brand />
          <div>
            <h1>
              Shared costs.
              <br />
              <em>Clear balances.</em>
            </h1>
            <p>
              Split rent, plan a trip or share everyday costs. See who paid and
              what everyone owes.
            </p>
          </div>
          <img src="/wallet.svg" alt="" />
          <span>Shared expenses · Indian rupees</span>
        </div>
        <div className="access">
          <Brand />
          <fieldset className="content" disabled={busy}>
            {alert}
            {sessionStorage.token ? (
              <button onClick={() => refresh()}>Load group</button>
            ) : (
              <Login save={save} />
            )}
          </fieldset>
          <small>
            <ShieldCheck size={15} /> Secured with a key on this device
          </small>
        </div>
      </div>
    );
  return (
    <fieldset className="content" disabled={busy}>
      <header>
        <div className="bar">
          <Brand />
          <nav>
            {pages.map(([id, title, Icon]) => (
              <button
                key={id}
                aria-label={id}
                aria-current={id === page ? "page" : undefined}
                onClick={() => navigate(id)}
              >
                <Icon size={18} />
                {title}
              </button>
            ))}
          </nav>
          <div className="tools">
            <button
              title="Refresh"
              aria-label="Refresh"
              onClick={() => refresh()}
            >
              <RefreshCw size={17} />
            </button>
            <button title="Lock" aria-label="Lock" onClick={lock}>
              <LockKeyhole size={17} />
            </button>
            <Avatar name={me.member_name} />
          </div>
        </div>
      </header>
      <main>
        {alert}
        {message && (
          <aside role="status" className={code ? "code" : "toast"}>
            <div>
              {message}
              {code && <code>{code}</code>}
            </div>
            {code && (
              <button
                onClick={async () => {
                  try {
                    await navigator.clipboard.writeText(code);
                    K(true);
                  } catch {
                    E("Select the code to copy it manually.");
                  }
                }}
              >
                <Copy size={15} />
                {copied ? "Copied" : "Copy"}
              </button>
            )}
            <button
              aria-label="Dismiss"
              onClick={() => {
                M("");
                C("");
              }}
            >
              <X size={17} />
            </button>
          </aside>
        )}
        <div className="heading">
          <div>
            <small>
              {page === "Home"
                ? "Group overview"
                : "ZeroSum / " + me.member_name}
            </small>
            <h1>
              {page === "Home"
                ? "Hello, " + me.member_name
                : page === "Add expense"
                  ? bill
                    ? "Edit expense"
                    : "Add expense"
                  : pages.find((x) => x[0] === page)?.[1]}
            </h1>
          </div>
          {page === "Add expense" ? (
            <button onClick={() => go("Home")}>
              <ArrowLeft size={17} />
              Cancel
            </button>
          ) : (
            <button className="primary add" onClick={() => go("Add expense")}>
              <Plus size={19} />
              Add expense
            </button>
          )}
        </div>
        {page === "Home" ? (
          <Dashboard {...props} go={navigate} edit={edit} />
        ) : (
          <div className={"stack page " + page}>
            {page === "Add expense" && <ExpenseForm {...props} b={bill} />}
            {page === "History" && (
              <History {...props} edit={edit} home={false} />
            )}
            {page === "Settle" && <Settle {...props} />}
            {page === "Friends" && <Members {...props} />}
            {page === "Reports" && <Reports {...props} />}
          </div>
        )}
      </main>
    </fieldset>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
if (import.meta.env.PROD && "serviceWorker" in navigator)
  navigator.serviceWorker.register("/sw.js");
