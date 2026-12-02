import { useCallback, useEffect, useRef, useState, type RefObject } from 'react'
import type { LabTerminalHandle } from './LabTerminal.tsx'

export const INSERT_UNAVAILABLE_NOTICE =
  'La terminal no está lista (hay un comando en curso o no hay conexión). Inténtalo de nuevo en un momento.'

export interface PendingInsert {
  command: string
  currentLine: string
}

/** Estado y acciones para insertar comandos del tutor en la terminal (nunca los ejecuta). */
export interface TerminalInsert {
  terminalRef: RefObject<LabTerminalHandle | null>
  /** Hay una línea escrita que hay que confirmar antes de sustituirla. */
  pendingInsert: PendingInsert | null
  insertNotice: string | null
  insertCommand: (command: string) => void
  confirmReplace: () => void
  cancelReplace: () => void
  dismissInsertNotice: () => void
}

/**
 * Coloca un comando en la línea de la terminal. Si el usuario ya escribía algo,
 * pide confirmación antes de sustituirlo. `onInserted` se llama tras insertar
 * (p. ej. para cerrar la hoja del tutor en pantallas pequeñas).
 */
export function useTerminalInsert(onInserted: () => void): TerminalInsert {
  const terminalRef = useRef<LabTerminalHandle | null>(null)
  const [pendingInsert, setPendingInsert] = useState<PendingInsert | null>(null)
  const [insertNotice, setInsertNotice] = useState<string | null>(null)
  const onInsertedRef = useRef(onInserted)

  useEffect(() => {
    onInsertedRef.current = onInserted
  }, [onInserted])

  const afterInsert = useCallback((result: 'inserted' | 'needs_confirmation' | 'unavailable') => {
    if (result === 'inserted') {
      setInsertNotice(null)
      onInsertedRef.current()
    } else if (result === 'unavailable') {
      setInsertNotice(INSERT_UNAVAILABLE_NOTICE)
    }
  }, [])

  const insertCommand = useCallback(
    (command: string) => {
      const terminal = terminalRef.current
      const result = terminal ? terminal.insertCommand(command) : 'unavailable'
      if (result === 'needs_confirmation') {
        setPendingInsert({ command, currentLine: terminal?.currentLine() ?? '' })
        return
      }
      afterInsert(result)
    },
    [afterInsert],
  )

  const confirmReplace = useCallback(() => {
    if (!pendingInsert) return
    const terminal = terminalRef.current
    const result = terminal ? terminal.insertCommand(pendingInsert.command, { replace: true }) : 'unavailable'
    setPendingInsert(null)
    afterInsert(result)
  }, [pendingInsert, afterInsert])

  const cancelReplace = useCallback(() => setPendingInsert(null), [])
  const dismissInsertNotice = useCallback(() => setInsertNotice(null), [])

  return {
    terminalRef,
    pendingInsert,
    insertNotice,
    insertCommand,
    confirmReplace,
    cancelReplace,
    dismissInsertNotice,
  }
}
