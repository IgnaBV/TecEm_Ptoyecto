import {
  useId,
  useState,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from 'react'

interface FieldBaseProps {
  label: string
  /** Error de validación en línea (aria-invalid y aria-describedby). */
  error?: string | null | undefined
  hint?: string | undefined
}

const INPUT_BASE =
  'w-full rounded-md border bg-surface-sunken px-3 py-2.5 text-sm text-fg placeholder:text-fg-muted focus:border-accent focus:outline-none'

function inputClass(error: string | null | undefined, extra = '') {
  return `${INPUT_BASE} ${error ? 'border-danger' : 'border-line'} ${extra}`
}

function useFieldIds(id: string | undefined) {
  const generated = useId()
  const inputId = id ?? generated
  const hintId = `${inputId}-hint`
  const errorId = `${inputId}-error`
  return { inputId, hintId, errorId }
}

function describedBy(ids: { hintId: string; errorId: string }, hint: string | undefined, error: string | null | undefined) {
  const parts = [hint ? ids.hintId : null, error ? ids.errorId : null].filter(Boolean)
  return parts.length > 0 ? parts.join(' ') : undefined
}

function FieldFrame({
  label,
  inputId,
  hint,
  hintId,
  error,
  errorId,
  children,
}: FieldBaseProps & { inputId: string; hintId: string; errorId: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={inputId} className="text-sm font-medium text-fg">
        {label}
      </label>
      {children}
      {hint ? (
        <p id={hintId} className="text-xs text-fg-muted">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={errorId} className="text-xs text-danger">
          {error}
        </p>
      ) : null}
    </div>
  )
}

export type TextFieldProps = FieldBaseProps & InputHTMLAttributes<HTMLInputElement>

/** Campo de texto con etiqueta, ayuda y error en línea. */
export function TextField({ label, error, hint, id, className = '', ...input }: TextFieldProps) {
  const ids = useFieldIds(id)
  return (
    <FieldFrame label={label} inputId={ids.inputId} hint={hint} hintId={ids.hintId} error={error} errorId={ids.errorId}>
      <input
        {...input}
        id={ids.inputId}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(ids, hint, error)}
        className={inputClass(error, className)}
      />
    </FieldFrame>
  )
}

/** Contraseña con botón Mostrar/Ocultar que alterna el tipo del campo. */
export function PasswordField({ label, error, hint, id, className = '', ...input }: TextFieldProps) {
  const ids = useFieldIds(id)
  const [visible, setVisible] = useState(false)
  return (
    <FieldFrame label={label} inputId={ids.inputId} hint={hint} hintId={ids.hintId} error={error} errorId={ids.errorId}>
      <div className="relative">
        <input
          {...input}
          id={ids.inputId}
          type={visible ? 'text' : 'password'}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy(ids, hint, error)}
          className={inputClass(error, `pr-24 ${className}`)}
        />
        <button
          type="button"
          onClick={() => setVisible((v) => !v)}
          aria-controls={ids.inputId}
          className="absolute top-1/2 right-2 -translate-y-1/2 rounded-sm px-2 py-1 font-mono text-xs text-fg-muted hover:text-fg"
        >
          {visible ? 'Ocultar' : 'Mostrar'}
        </button>
      </div>
    </FieldFrame>
  )
}

export type TextAreaFieldProps = FieldBaseProps & TextareaHTMLAttributes<HTMLTextAreaElement>

/** Texto de varias líneas con etiqueta, ayuda y error en línea. */
export function TextAreaField({ label, error, hint, id, className = '', ...input }: TextAreaFieldProps) {
  const ids = useFieldIds(id)
  return (
    <FieldFrame label={label} inputId={ids.inputId} hint={hint} hintId={ids.hintId} error={error} errorId={ids.errorId}>
      <textarea
        {...input}
        id={ids.inputId}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(ids, hint, error)}
        className={inputClass(error, `min-h-20 resize-y ${className}`)}
      />
    </FieldFrame>
  )
}

export type SelectFieldProps = FieldBaseProps &
  SelectHTMLAttributes<HTMLSelectElement> & { options: readonly { value: string; label: string }[] }

/** Lista desplegable con etiqueta, ayuda y error en línea. */
export function SelectField({ label, error, hint, id, className = '', options, ...input }: SelectFieldProps) {
  const ids = useFieldIds(id)
  return (
    <FieldFrame label={label} inputId={ids.inputId} hint={hint} hintId={ids.hintId} error={error} errorId={ids.errorId}>
      <select
        {...input}
        id={ids.inputId}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(ids, hint, error)}
        className={inputClass(error, className)}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </FieldFrame>
  )
}
