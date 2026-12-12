import { useEffect, useRef, type ReactNode } from 'react'

interface ModalProps {
  title: string
  onClose: () => void
  children: ReactNode
}

const FOCUSABLE =
  'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'

// Bakım geçmişi ve bakım formu aynı anda açık olabilir. Yalnızca en üstteki
// modal klavyeye tepki verir; scroll kilidi son modal kapanana kadar sürer.
interface ModalEntry {
  token: symbol
  dialog: HTMLDivElement | null
  focus: HTMLElement | null
}

const stack: ModalEntry[] = []
let lockedOverflow: string | null = null

function focusableItems(dialog: HTMLDivElement | null): HTMLElement[] {
  return Array.from(dialog?.querySelectorAll<HTMLElement>(FOCUSABLE) ?? [])
}

export function Modal({ title, onClose, children }: ModalProps) {
  const dialogRef = useRef<HTMLDivElement>(null)
  const onCloseRef = useRef(onClose)

  useEffect(() => {
    onCloseRef.current = onClose
  }, [onClose])

  useEffect(() => {
    const token = Symbol('modal')
    const entry: ModalEntry = {
      token,
      dialog: dialogRef.current,
      focus: document.activeElement as HTMLElement | null,
    }
    if (stack.length === 0) {
      lockedOverflow = document.body.style.overflow
      document.body.style.overflow = 'hidden'
    }
    stack.push(entry)
    ;(focusableItems(entry.dialog)[0] ?? entry.dialog)?.focus()

    const handleKeyDown = (event: KeyboardEvent) => {
      if (stack[stack.length - 1]?.token !== token) return

      if (event.key === 'Escape') {
        event.preventDefault()
        onCloseRef.current()
        return
      }

      if (event.key !== 'Tab') return
      const dialog = entry.dialog
      const items = focusableItems(dialog)
      if (items.length === 0) {
        event.preventDefault()
        dialog?.focus()
        return
      }

      const first = items[0]
      const last = items[items.length - 1]
      const active = document.activeElement
      if (event.shiftKey && (active === first || !dialog?.contains(active))) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && (active === last || !dialog?.contains(active))) {
        event.preventDefault()
        first.focus()
      }
    }

    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('keydown', handleKeyDown)
      const index = stack.findIndex((item) => item.token === token)
      const [removed] = index === -1 ? [] : stack.splice(index, 1)

      const previousFocus = removed?.focus
      const canRestore =
        previousFocus &&
        previousFocus !== document.body &&
        document.contains(previousFocus)

      if (stack.length === 0 && lockedOverflow !== null) {
        document.body.style.overflow = lockedOverflow
        lockedOverflow = null
      }

      if (canRestore && previousFocus) {
        previousFocus.focus()
      } else {
        // Açılış odağı kaldırıldıysa odak kalan modalda tutulur.
        const top = stack[stack.length - 1]
        ;(focusableItems(top?.dialog ?? null)[0] ?? top?.dialog)?.focus()
      }
    }
  }, [])

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onCloseRef.current()
      }}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        tabIndex={-1}
        className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-2xl bg-white p-6 shadow-xl outline-none"
      >
        <div className="mb-5 flex items-start justify-between gap-4">
          <h2 className="text-lg font-semibold text-slate-900">{title}</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Kapat"
            className="rounded-lg px-2 py-1 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
          >
            ✕
          </button>
        </div>
        {children}
      </div>
    </div>
  )
}
