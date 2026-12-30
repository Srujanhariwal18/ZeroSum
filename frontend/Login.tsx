import { useState } from "react";
import { Field, Form, type Save } from "./controls";

export function Login({ save }: { save: Save }) {
  const registered = !!localStorage.member;
  const [mode, setMode] = useState<"unlock" | "setup" | "recover" | "locked">(
    registered ? "unlock" : "locked",
  );
  const unlock = mode === "unlock",
    setup = mode === "setup";
  return (
    <section className="login">
      <h2>
        {unlock
          ? "Unlock this device"
          : setup
            ? "Owner setup"
            : mode === "recover"
              ? "Recover access"
              : "Device not linked"}
      </h2>
      {mode === "locked" ? (
        <>
          <p>
            Open ZeroSum on your registered device. If you lost access, ask your
            group admin to reset it.
          </p>
          <button className="primary wide" onClick={() => setMode("recover")}>
            Recover access
          </button>
          <button className="link" onClick={() => setMode("setup")}>
            Owner setup
          </button>
        </>
      ) : (
        <>
          <p>
            {unlock
              ? "Enter your PIN or leave it blank if you didn’t set one."
              : setup
                ? "Use the server setup key to create the first owner."
                : "Use your existing name and the private recovery code issued by your admin."}
          </p>
          <Form
            key={mode}
            title={
              unlock ? "Unlock" : setup ? "Create group" : "Restore device"
            }
            submit={(body) =>
              save(
                unlock ? "unlock" : setup ? "group/create" : "device/recover",
                "POST",
                body,
              )
            }
          >
            {!unlock && (
              <>
                <Field label="Your name" name="name" required maxLength={70} />
                <Field
                  label={setup ? "Owner setup key" : "Recovery code"}
                  name="code"
                  type="password"
                  required
                  autoComplete="off"
                />
              </>
            )}
            <Field
              label={unlock ? "PIN" : "Optional PIN (6–12 digits)"}
              type="password"
              name="pin"
              inputMode="numeric"
              pattern="[0-9]{6,12}"
              autoComplete="off"
            />
          </Form>
          <button
            className="link"
            onClick={() =>
              setMode(unlock ? "recover" : registered ? "unlock" : "locked")
            }
          >
            {unlock ? "Recover access" : "Back"}
          </button>
        </>
      )}
    </section>
  );
}
