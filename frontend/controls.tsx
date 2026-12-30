import { type ReactNode } from "react";
import { type Summary } from "./api";
export type Save = (path: string, method: string, data?: object) => void;
export function Field({
  label,
  ...props
}: { label: string } & React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label>
      {label}
      <input {...props} />
    </label>
  );
}
export function Select({
  label,
  options,
  ...props
}: {
  label: string;
  options: string[][];
} & React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <label>
      {label}
      <select {...props}>
        {options.map(([id, name]) => (
          <option key={id} value={id}>
            {name}
          </option>
        ))}
      </select>
    </label>
  );
}
export function Form({
  children,
  submit,
  title,
}: {
  children: ReactNode;
  submit: (data: Record<string, string>) => void;
  title: string;
}) {
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        submit(
          Object.fromEntries(new FormData(e.currentTarget)) as Record<
            string,
            string
          >,
        );
      }}
    >
      {children}
      <button className="primary">{title}</button>
    </form>
  );
}
export function people(d: Summary, active = false) {
  return d.members
    .filter((x) => !active || x.status === "active")
    .map((x) => [
      x.member_id,
      x.member_name + (x.status === "active" ? "" : " (inactive)"),
    ]);
}
export function Amount({
  value,
  change,
}: {
  value: string;
  change: (s: string) => void;
}) {
  return (
    <Field
      label="Amount (₹)"
      inputMode="decimal"
      required
      pattern="[0-9]{1,9}([.][0-9]{1,2})?"
      value={value}
      onChange={(e) => change(e.target.value)}
    />
  );
}
export type Props = { d: Summary; save: Save };
