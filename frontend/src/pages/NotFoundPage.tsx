import { ArrowLeft } from 'lucide-react'
import { useLocation } from 'react-router'
import { AppWindow } from '../components/ui/AppWindow.tsx'
import { Button } from '../components/ui/Button.tsx'
import { Kicker } from '../components/ui/Kicker.tsx'
import { TerminalBlock } from '../components/ui/TerminalBlock.tsx'

export function NotFoundPage() {
  const { pathname } = useLocation()
  return (
    <AppWindow title="bash" labelledBy="not-found-title" className="mx-auto max-w-3xl" bodyClassName="p-6 sm:p-8">
      <Kicker>{'// error 404'}</Kicker>
      <h1 id="not-found-title" className="mt-1 text-3xl font-bold tracking-tight text-fg sm:text-4xl">
        Página no encontrada
      </h1>
      <TerminalBlock
        className="mt-6"
        label="Salida del error"
        lines={[
          { kind: 'command', command: pathname },
          { kind: 'output', text: `bash: ${pathname}: No such file or directory`, tone: 'danger' },
        ]}
        cursor
      />
      <Button to="/" variant="secondary" className="mt-6">
        <ArrowLeft aria-hidden="true" className="size-4" />
        Volver a Inicio
      </Button>
    </AppWindow>
  )
}
