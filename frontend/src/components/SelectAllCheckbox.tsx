import type { Ref } from 'react';

/** The header checkbox of a selectable list: checked when every listed row
 *  is selected, indeterminate when only some are.
 *
 *  Pass `label` unless a wrapping `<label>` already names the checkbox. */
export default function SelectAllCheckbox({
  checked,
  indeterminate,
  label,
  disabled,
  onChange,
  ref,
}: {
  checked: boolean;
  /** Some, but not all, of the listed rows are selected. */
  indeterminate: boolean;
  label?: string;
  disabled?: boolean;
  onChange: () => void;
  /** For a page that returns focus here after a bulk action. */
  ref?: Ref<HTMLInputElement> | undefined;
}) {
  return (
    <input
      type="checkbox"
      aria-label={label}
      title={label}
      checked={checked}
      disabled={disabled}
      ref={(el) => {
        // `indeterminate` is a DOM property with no attribute to render.
        if (el) el.indeterminate = indeterminate && !checked;
        if (typeof ref === 'function') return ref(el);
        if (ref) ref.current = el;
      }}
      onChange={onChange}
    />
  );
}
