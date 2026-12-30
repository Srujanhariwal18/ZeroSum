export type Member = {
  member_id: string;
  member_name: string;
  status: string;
  role: string;
  paid: number;
  share: number;
  net: number;
  visits: number;
  sent: number;
  received: number;
};
export type Bill = {
  updated_at: string;
  expense_id: string;
  description: string;
  amount_paise: number;
  paid_by_member_id: string;
  expense_date: string;
  category: string;
  notes: string;
  created_by: string;
  status: string;
  shares: Record<string, number>;
};
export type Transfer = {
  from_member_id: string;
  to_member_id: string;
  amount_paise: number;
};
export type Payment = Transfer & {
  settlement_id: string;
  status: string;
  notes: string;
  settlement_date: string;
};
export type Summary = {
  requests: {
    id: string;
    name: string;
    created_at: string;
    link: string | null;
  }[];
  revision: string;
  reviews: Bill[];
  history_count: number;
  payment_count: number;
  me: string;
  members: Member[];
  expenses: Bill[];
  settlements: Payment[];
  suggestions: Transfer[];
  total: number;
  outstanding: number;
  visits: number;
} & Record<"daily" | "weekly" | "monthly" | "category", Record<string, number>>;
const base =
  import.meta.env.VITE_API_URL ||
  (import.meta.env.DEV ? "http://localhost:8000" : "");
const b64 = (a: ArrayBuffer) => btoa(String.fromCharCode(...new Uint8Array(a)));
async function device(recover = false) {
  const db = await new Promise<IDBDatabase>((resolve, reject) => {
    const q = indexedDB.open("friends", 1);
    q.onupgradeneeded = () => q.result.createObjectStore("keys");
    q.onsuccess = () => resolve(q.result);
    q.onerror = () => reject(q.error);
  });
  const old = await new Promise<CryptoKeyPair>((resolve, reject) => {
    const q = db.transaction("keys").objectStore("keys").get("device");
    q.onsuccess = () => resolve(q.result);
    q.onerror = () => reject(q.error);
  });
  if (old) return old;
  if ((localStorage.member || localStorage.requestId) && !recover) {
    localStorage.removeItem("token");
    localStorage.removeItem("requestId");
    throw Error(
      "This browser lost its device key. Use Recover access or contact your group admin.",
    );
  }
  const key = await crypto.subtle.generateKey(
    { name: "ECDSA", namedCurve: "P-256" },
    false,
    ["sign", "verify"],
  );
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction("keys", "readwrite");
    tx.objectStore("keys").add(key, "device");
    tx.oncomplete = () => resolve();
    tx.onabort = () =>
      reject(Error("Could not register device. Reload this page."));
  });
  return key;
}
export async function api(path: string, method = "GET", data?: object) {
  const key = await device(path === "device/recover");
  const joining = path === "group/join";
  const checking = path === "group/join/status";
  const guest = joining || path === "group/create" || path === "device/recover";
  if (guest)
    data = {
      ...data,
      key: b64(await crypto.subtle.exportKey("raw", key.publicKey)),
    };
  const body = data ? JSON.stringify(data) : "";
  const url = "/api/" + path;
  const id = (checking ? localStorage.requestId : localStorage.member) || "";
  const ts = String(Math.floor(Date.now() / 1000));
  const hash = b64(
    await crypto.subtle.digest(
      "SHA-256",
      new TextEncoder().encode(id + method + url + body),
    ),
  );
  const op = sessionStorage[hash] || crypto.randomUUID();
  if (method !== "GET") sessionStorage[hash] = op;
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    "Idempotency-Key": op,
  };
  if (!guest) {
    const msg = [id, ts, op, method, url.split("?")[0], body].join("\n");
    const sig = await crypto.subtle.sign(
      { name: "ECDSA", hash: "SHA-256" },
      key.privateKey,
      new TextEncoder().encode(msg),
    );
    Object.assign(headers, {
      "X-Member": id,
      "X-Time": ts,
      "X-Session": localStorage.token || "",
      "X-Signature": b64(sig),
    });
  }
  const res = await fetch(base + url, {
    method,
    headers,
    body: body || undefined,
  });
  const out = await res.json();
  if (res.status < 500) sessionStorage.removeItem(hash);
  if (res.status === 401) localStorage.removeItem("token");
  if (checking && [401, 404].includes(res.status))
    localStorage.removeItem("requestId");
  if (!res.ok) throw Error(out.detail || "Request failed");
  if (joining) localStorage.requestId = out.id;
  else if (guest || (checking && out.status === "approved")) {
    localStorage.member = out.member_id || out.id;
    localStorage.removeItem("requestId");
  }
  if (out.session) localStorage.token = out.session;
  return out;
}
export const categories = [
  "Other",
  "Groceries",
  "Rent",
  "Utilities",
  "Travel",
  "Transport",
  "Shopping",
  "Dining",
  "Entertainment",
  "Health",
  "Education",
  "Subscriptions",
  "Gifts",
  "Household",
  "Tea",
  "Coffee",
  "Snacks",
  "Breakfast",
  "Lunch",
  "Dinner",
];
export const today = () =>
  new Date(Date.now() + 19800000).toISOString().slice(0, 10);
export const money = (n: number) =>
  new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(
    n / 100,
  );
export function paise(text: string) {
  if (!/^\d{1,9}(\.\d{1,2})?$/.test(text)) return 0;
  const [a, b = ""] = text.split(".");
  return Number(a) * 100 + Number(b.padEnd(2, "0"));
}
export function preview(n: number, ids: string[]) {
  return ids.map((id, i) => ({
    id,
    amount: Math.floor(n / ids.length) + Number(i < n % ids.length),
  }));
}
export function csv(rows: (string | number)[][], name: string) {
  const data = rows
    .map((row) =>
      row
        .map(
          (x) =>
            '"' +
            (typeof x === "string" && /^\s*[=+@-]/.test(x) ? "'" : "") +
            String(x).replaceAll('"', '""') +
            '"',
        )
        .join(","),
    )
    .join("\r\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob(["\ufeff", data], { type: "text/csv;charset=utf-8" }),
  );
  a.download = name + ".csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
