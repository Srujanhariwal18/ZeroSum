import { useState } from "react";
import { Clock3, RefreshCw } from "lucide-react";
import { Field, Form, type Save } from "./controls";

export function Login({
  save,
  pending,
  retry,
}: {
  save: Save;
  pending: boolean;
  retry: () => void;
}) {
  const registered = !!localStorage.member;
  const start = registered ? "unlock" : "join";
  const [mode, change] = useState<"unlock" | "setup" | "recover" | "join">(
    start,
  );
  const unlock = mode === "unlock",
    setup = mode === "setup",
    join = mode === "join";
  if (pending)
    return (
      <section className="login waiting" aria-live="polite">
        <Clock3 size={35} />
        <h2>Waiting for approval</h2>
        <p>
          Your request is with the group admin. This screen will update
          automatically. You can also come back later on this browser.
        </p>
        <p>
          Request reference{" "}
          <code>{localStorage.requestId?.slice(0, 8).toUpperCase()}</code>
        </p>
        <button onClick={retry} className="wide">
          <RefreshCw size={17} /> Check status
        </button>
      </section>
    );
  return (
    <section className="login">
      <h2>
        {join
          ? "Join your group"
          : unlock
            ? "Unlock this device"
            : setup
              ? "Owner setup"
              : "Recover access"}
      </h2>
      <p>
        {join
          ? "Enter your name and group code. After approval, this browser remembers you."
          : unlock
            ? "No PIN? Just tap Unlock."
            : setup
              ? "Use the setup key from your server to create the first owner."
              : "Enter your saved name and the private reset code from your admin."}
      </p>
      <Form
        key={mode}
        title={
          join
            ? "Join group"
            : unlock
              ? "Unlock"
              : setup
                ? "Create group"
                : "Restore device"
        }
        submit={(body) =>
          save(
            join
              ? "group/join"
              : unlock
                ? "unlock"
                : setup
                  ? "group/create"
                  : "device/recover",
            "POST",
            body,
          )
        }
      >
        {!unlock && (
          <>
            <Field
              label="Your name"
              placeholder="Full name"
              name="name"
              required
              maxLength={70}
              autoComplete="name"
            />
            <Field
              label={
                join
                  ? "Group code"
                  : setup
                    ? "Owner setup key"
                    : "Recovery code"
              }
              name="code"
              placeholder={join ? "ZS-XXXXX-XXXXX" : undefined}
              type={join ? "text" : "password"}
              autoCapitalize="characters"
              spellCheck={false}
              required
              autoComplete="off"
            />
          </>
        )}
        {!join && (
          <details className="extra" open={unlock}>
            <summary hidden={unlock}>Add a PIN (optional)</summary>
            <Field
              label={unlock ? "PIN" : "Optional PIN (6–12 digits)"}
              type="password"
              name="pin"
              inputMode="numeric"
              pattern="[0-9]{6,12}"
              autoComplete="off"
            />
          </details>
        )}
      </Form>
      <div className="row">
        {(join || unlock) && (
          <button className="link" onClick={() => change("recover")}>
            Recover access
          </button>
        )}
        {join && (
          <button className="link" onClick={() => change("setup")}>
            Owner setup
          </button>
        )}
        {!join && !unlock && (
          <button className="link" onClick={() => change(start)}>
            Back
          </button>
        )}
      </div>
    </section>
  );
}
