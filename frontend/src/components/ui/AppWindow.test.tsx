import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { AppWindow } from './AppWindow.tsx'
import { TerminalBlock } from './TerminalBlock.tsx'

describe('AppWindow', () => {
  it('renderiza una sección etiquetada con el nombre del proceso por defecto', () => {
    render(
      <AppWindow title="misiones.exe">
        <p>contenido</p>
      </AppWindow>,
    )
    const region = screen.getByRole('region', { name: 'misiones.exe' })
    expect(region.tagName).toBe('SECTION')
    expect(region).toHaveTextContent('contenido')
  })

  it('usa el encabezado indicado como nombre accesible y oculta los controles decorativos', () => {
    render(
      <AppWindow title="paso_1.exe" labelledBy="t" as="article">
        <h3 id="t">Lee</h3>
      </AppWindow>,
    )
    const article = screen.getByRole('article', { name: 'Lee' })
    expect(article.tagName).toBe('ARTICLE')
    // Los controles _ □ × no son botones y están ocultos a tecnologías de asistencia.
    expect(screen.queryAllByRole('button')).toHaveLength(0)
    const controls = screen.getByText('×').parentElement
    expect(controls).toHaveAttribute('aria-hidden', 'true')
  })
})

describe('TerminalBlock', () => {
  it('muestra el prompt con el comando y las líneas de salida', () => {
    render(
      <TerminalBlock
        label="demo"
        lines={[
          { kind: 'command', command: 'pwd' },
          { kind: 'output', text: '/home/user' },
          { kind: 'command', command: 'ls', prompt: 'root@rootquest:/#' },
        ]}
      />,
    )
    const block = screen.getByRole('group', { name: 'demo' })
    expect(block).toHaveTextContent('user@rootquest:~$ pwd')
    expect(screen.getByText('/home/user')).toBeInTheDocument()
    expect(block).toHaveTextContent('root@rootquest:/# ls')
  })

  it('es de solo lectura: no contiene campos ni botones', () => {
    render(<TerminalBlock lines={[{ kind: 'command', command: 'whoami' }]} cursor />)
    expect(screen.queryByRole('textbox')).toBeNull()
    expect(screen.queryByRole('button')).toBeNull()
  })
})
