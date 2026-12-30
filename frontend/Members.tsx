import { useState } from "react";
import { api, money } from "./api";
import { Field, Form, type Props } from "./controls";
export function Members({ d, save }: Props) {
  const [invite, setInvite] = useState(""),
    [error, setError] = useState("");
  const admin = d.members.find((x) => x.member_id === d.me)?.role === "admin";
  return (
    <>
      {admin && (
        <section>
          <h2>Group access</h2>
          {d.requests.length > 0 && (
            <div className="queue">
              <p>
                Check the name and request reference with your friend before
                approving.
              </p>
              {d.requests.map((x) => (
                <article key={x.id}>
                  <div className="row">
                    <div>
                      <b>{x.name}</b> ·{" "}
                      <code>{x.id.slice(0, 8).toUpperCase()}</code>
                      <small>
                        {new Date(x.created_at).toLocaleString("en-IN")}
                      </small>
                      {x.link && (
                        <small>
                          Links to an existing profile and its balance
                        </small>
                      )}
                    </div>
                    <div className="buttons">
                      <button
                        className="primary"
                        onClick={() =>
                          save("group/requests/" + x.id + "/approve", "PATCH")
                        }
                      >
                        Approve
                      </button>
                      <button
                        className="danger"
                        onClick={() =>
                          save("group/requests/" + x.id + "/reject", "PATCH")
                        }
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}
          <div className="buttons">
            <button
              onClick={async () => {
                setError("");
                if (invite) {
                  setInvite("");
                  return;
                }
                try {
                  const result = await api("group/invite");
                  if (result.invite) setInvite(result.invite);
                  else
                    setError(
                      "Generate a new group code to start inviting friends.",
                    );
                } catch (e) {
                  setError((e as Error).message);
                }
              }}
            >
              {invite ? "Hide code" : "Show group code"}
            </button>
            <button
              onClick={() => {
                if (
                  confirm(
                    "Replace the code and decline all pending requests? Current members keep access.",
                  )
                ) {
                  setInvite("");
                  setError("");
                  save("group/invite", "POST");
                }
              }}
            >
              New group code
            </button>
          </div>
          {invite && (
            <div className="row">
              <code>{invite}</code>
              <button
                onClick={async () => {
                  try {
                    await navigator.clipboard.writeText(invite);
                    setError("Copied");
                  } catch {
                    setError("Select the code and copy it manually.");
                  }
                }}
              >
                Copy code
              </button>
            </div>
          )}
          {error && <p role="status">{error}</p>}
          <small>Share the code privately. You approve each request.</small>
          <Audit d={d} />
          <Form title="Add member" submit={(b) => save("members", "POST", b)}>
            <Field label="Friend’s name" name="name" required maxLength={70} />
          </Form>
          <small>
            Add a name to include this friend in shared expenses. This does not
            grant device access.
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
            Paid {money(x.paid)} · Share {money(x.share)} · {x.visits} expenses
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
                <>
                  <button
                    onClick={() =>
                      confirm(
                        "Verified this friend privately? Their current device will lose access immediately. Share the new code only with them within 15 minutes.",
                      ) && save("members/" + x.member_id + "/recover", "POST")
                    }
                  >
                    Replace device
                  </button>
                  <button
                    onClick={() =>
                      confirm(
                        "Deactivate " +
                          x.member_name +
                          "? History and balances will remain.",
                      ) &&
                      save("members/" + x.member_id + "/deactivate", "PATCH")
                    }
                  >
                    Deactivate
                  </button>
                </>
              )}
            </details>
          )}
        </section>
      ))}
    </>
  );
}

import { Audit } from "./Activity";
