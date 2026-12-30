import { money } from "./api";
import { Field, Form, type Props } from "./controls";
export function Members({ d, save }: Props) {
  const admin = d.members.find((x) => x.member_id === d.me)?.role === "admin";
  return (
    <>
      {admin && (
        <section>
          <h2>Manage friends</h2>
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
