import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { filesystem } from '../../test/labFixtures.ts'
import { FileExplorer } from './FileExplorer.tsx'
import { ancestorPaths } from './fsTree.ts'

const HOME = '/home/estudiante'

function item(name: string) {
  return screen.getByRole('treeitem', { name })
}

describe('ancestorPaths', () => {
  it('devuelve la raíz y todos los ancestros', () => {
    expect(ancestorPaths('/home/estudiante')).toEqual(['/', '/home', '/home/estudiante'])
    expect(ancestorPaths('/')).toEqual(['/'])
  })
})

describe('FileExplorer', () => {
  it('muestra un estado de carga sin árbol', () => {
    render(<FileExplorer root={null} currentDirectory={null} />)
    expect(screen.getByRole('status')).toHaveTextContent('Cargando archivos')
  })

  it('renderiza el árbol con los ancestros del directorio actual expandidos y lo resalta', () => {
    render(<FileExplorer root={filesystem().root} currentDirectory={HOME} />)
    const tree = screen.getByRole('tree', { name: /Sistema de archivos/ })
    expect(within(tree).getByRole('treeitem', { name: '/' })).toHaveAttribute('aria-expanded', 'true')
    expect(item('home')).toHaveAttribute('aria-expanded', 'true')

    const current = item('estudiante')
    expect(current).toHaveAttribute('aria-expanded', 'true')
    expect(current).toHaveAttribute('aria-current', 'location')
    expect(current).toHaveAttribute('aria-selected', 'true')
    expect(current).toHaveAttribute('title', HOME)
    expect(current).toHaveAttribute('tabindex', '0')

    // Hijos del home visibles; los archivos no tienen aria-expanded
    expect(item('readme.txt')).not.toHaveAttribute('aria-expanded')
    expect(item('readme.txt')).toHaveAttribute('title', `${HOME}/readme.txt`)
    expect(item('documentos')).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByRole('treeitem', { name: 'bienvenida.txt' })).toBeNull()
  })

  it('expande y contrae directorios con el ratón', async () => {
    const user = userEvent.setup()
    render(<FileExplorer root={filesystem().root} currentDirectory={HOME} />)

    await user.click(within(item('documentos')).getByText('documentos'))
    expect(item('documentos')).toHaveAttribute('aria-expanded', 'true')
    expect(item('bienvenida.txt')).toBeInTheDocument()

    await user.click(within(item('documentos')).getByText('documentos'))
    expect(item('documentos')).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByRole('treeitem', { name: 'bienvenida.txt' })).toBeNull()
  })

  it('se maneja con el teclado (↓, →, ←, Enter)', async () => {
    const user = userEvent.setup()
    render(<FileExplorer root={filesystem().root} currentDirectory={HOME} />)

    item('estudiante').focus()
    await user.keyboard('{ArrowDown}')
    expect(item('descargas')).toHaveFocus()
    await user.keyboard('{ArrowDown}')
    expect(item('documentos')).toHaveFocus()
    await user.keyboard('{ArrowRight}')
    expect(item('documentos')).toHaveAttribute('aria-expanded', 'true')
    await user.keyboard('{ArrowRight}')
    expect(item('bienvenida.txt')).toHaveFocus()
    await user.keyboard('{ArrowLeft}')
    expect(item('documentos')).toHaveFocus()
    await user.keyboard('{Enter}')
    expect(item('documentos')).toHaveAttribute('aria-expanded', 'false')
    await user.keyboard('{Home}')
    expect(screen.getByRole('treeitem', { name: '/' })).toHaveFocus()
  })

  it('se actualiza tras cambios: aparece proyectos tras mkdir y desaparece notas.txt tras rm', () => {
    const { rerender } = render(<FileExplorer root={filesystem().root} currentDirectory={HOME} />)
    expect(item('notas.txt')).toBeInTheDocument()
    expect(screen.queryByRole('treeitem', { name: 'proyectos' })).toBeNull()

    const afterMkdir = filesystem(HOME, [
      { name: 'descargas', type: 'directory' },
      { name: 'documentos', type: 'directory' },
      { name: 'proyectos', type: 'directory' },
      { name: 'notas.txt', type: 'file' },
      { name: 'readme.txt', type: 'file' },
    ])
    rerender(<FileExplorer root={afterMkdir.root} currentDirectory={HOME} />)
    expect(item('proyectos')).toBeInTheDocument()

    const afterRm = filesystem(HOME, [
      { name: 'descargas', type: 'directory' },
      { name: 'documentos', type: 'directory' },
      { name: 'proyectos', type: 'directory' },
      { name: 'readme.txt', type: 'file' },
    ])
    rerender(<FileExplorer root={afterRm.root} currentDirectory={HOME} />)
    expect(screen.queryByRole('treeitem', { name: 'notas.txt' })).toBeNull()
  })

  it('al cambiar de directorio actual expande sus ancestros y mueve el resaltado', () => {
    const fs = filesystem(`${HOME}/documentos`)
    const { rerender } = render(<FileExplorer root={fs.root} currentDirectory={HOME} />)
    rerender(<FileExplorer root={fs.root} currentDirectory={`${HOME}/documentos`} />)
    expect(item('documentos')).toHaveAttribute('aria-current', 'location')
    expect(item('documentos')).toHaveAttribute('aria-expanded', 'true')
    expect(item('estudiante')).not.toHaveAttribute('aria-current')
    expect(item('bienvenida.txt')).toBeInTheDocument()
  })

  it('muestra los nombres como texto, sin interpretar HTML', () => {
    const fs = filesystem(HOME, [{ name: '<img src=x onerror=alert(1)>', type: 'file' }])
    const { container } = render(<FileExplorer root={fs.root} currentDirectory={HOME} />)
    expect(screen.getByText('<img src=x onerror=alert(1)>')).toBeInTheDocument()
    expect(container.querySelector('img')).toBeNull()
  })
})
