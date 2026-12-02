import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import { Button } from './Button.tsx'
import { Callout } from './Callout.tsx'
import { LoadingScreen } from './LoadingScreen.tsx'
import { SkeletonRegion } from './Skeleton.tsx'
import { StatTile } from './StatTile.tsx'

describe('componentes de interfaz (Fase 10)', () => {
  it('Button en carga queda deshabilitado y con aria-busy', () => {
    render(<Button loading>Guardar</Button>)
    const button = screen.getByRole('button', { name: 'Guardar' })
    expect(button).toBeDisabled()
    expect(button).toHaveAttribute('aria-busy', 'true')
  })

  it('Button respeta el relleno del llamador y renderiza enlaces', () => {
    render(
      <MemoryRouter>
        <Button size="lg" className="px-3">A</Button>
        <Button to="/misiones">Ir</Button>
      </MemoryRouter>,
    )
    expect(screen.getByRole('button', { name: 'A' }).className).not.toMatch(/px-6/)
    expect(screen.getByRole('link', { name: 'Ir' })).toHaveAttribute('href', '/misiones')
  })

  it('Callout usa alert para errores y status para el resto', () => {
    render(
      <>
        <Callout tone="danger" title="Error">Fallo</Callout>
        <Callout tone="success">Bien</Callout>
      </>,
    )
    expect(screen.getByRole('alert')).toHaveTextContent('ErrorFallo')
    expect(screen.getByRole('status')).toHaveTextContent('Bien')
  })

  it('StatTile muestra el valor formateado y una raya sin datos', () => {
    render(
      <>
        <StatTile label="XP" value={1500} />
        <StatTile label="Precisión" value={null} />
      </>,
    )
    expect(screen.getAllByText(/^1\.?500$/).length).toBeGreaterThan(0)
    expect(screen.getAllByText('—').length).toBeGreaterThan(0)
  })

  it('SkeletonRegion y LoadingScreen se anuncian a lectores de pantalla', () => {
    render(
      <>
        <SkeletonRegion label="Cargando datos…">
          <span />
        </SkeletonRegion>
        <LoadingScreen label="Cargando la misión…" />
      </>,
    )
    const statuses = screen.getAllByRole('status')
    expect(statuses[0]).toHaveTextContent('Cargando datos…')
    expect(statuses[1]).toHaveTextContent('Cargando la misión…')
  })
})
