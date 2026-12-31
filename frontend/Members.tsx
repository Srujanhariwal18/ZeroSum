import { Avatar } from "./Dashboard";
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
          <h2>Add a friend</h2>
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
          <Form title="Add member" submit={(b) => save("members", "POST", b)}>
            <Field
              label="Friend’s name"
              name="name"
              placeholder="Enter a name"
              required
              maxLength={70}
            />
          </Form>
          <small>
            Include them in bills right away. For access on their own device,
            share your group code privately and approve their request.
          </small>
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
          <details className="extra">
            <summary>Change group code</summary>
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
          </details>
          <Audit d={d} />
        </section>
      )}
      {d.members.map((x) => (
        <section key={x.member_id}>
          <div className="row">
            <div className="person">
              <Avatar name={x.member_name} />
              <strong>
                {x.member_name}
                {x.status !== "active" ? " · inactive" : ""}
              </strong>
            </div>
            <strong className={x.net < 0 ? "debit" : "credit"}>
              {x.net
                ? (x.net < 0 ? "Owes " : "Gets back ") + money(Math.abs(x.net))
                : "Settled"}
            </strong>
          </div>
          <details className="extra">
            <summary>Balance details</summary>
            <p>
              Paid {money(x.paid)} · Share {money(x.share)} · {x.visits}{" "}
              expenses
            </p>
            <p>
              Sent {money(x.sent)} · Received {money(x.received)}
            </p>
          </details>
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
