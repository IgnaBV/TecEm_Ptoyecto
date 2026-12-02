import { ChevronRight, FileText, Folder, FolderOpen } from 'lucide-react'
import { useMemo, useRef, useState, type KeyboardEvent } from 'react'
import type { LabFsNode } from '../../types/lab.ts'
import { ancestorPaths } from './fsTree.ts'

interface FileExplorerProps {
  /** Raíz del sistema de archivos virtual; `null` mientras carga. */
  root: LabFsNode | null
  currentDirectory: string | null
  className?: string
}

interface VisibleItem {
  node: LabFsNode
  level: number
  parentPath: string | null
}

function isDirectory(node: LabFsNode): boolean {
  return node.type === 'directory'
}

function flatten(root: LabFsNode, expanded: ReadonlySet<string>): VisibleItem[] {
  const items: VisibleItem[] = []
  const visit = (node: LabFsNode, level: number, parentPath: string | null) => {
    items.push({ node, level, parentPath })
    if (isDirectory(node) && expanded.has(node.path)) {
      for (const child of node.children ?? []) visit(child, level + 1, node.path)
    }
  }
  visit(root, 1, null)
  return items
}

/**
 * Explorador de solo lectura del sistema de archivos virtual.
 * Los nombres se muestran siempre como texto (React escapa el contenido).
 */
export function FileExplorer({ root, currentDirectory, className = '' }: FileExplorerProps) {
  const [expanded, setExpanded] = useState<ReadonlySet<string>>(
    () => new Set(currentDirectory ? ancestorPaths(currentDirectory) : ['/']),
  )
  const [focusedPath, setFocusedPath] = useState<string | null>(null)
  const [lastCurrent, setLastCurrent] = useState(currentDirectory)
  const itemRefs = useRef(new Map<string, HTMLLIElement>())

  // Al cambiar el directorio actual, se expanden sus ancestros (sin cerrar nada).
  if (currentDirectory !== lastCurrent) {
    setLastCurrent(currentDirectory)
    if (currentDirectory) {
      const next = new Set(expanded)
      for (const path of ancestorPaths(currentDirectory)) next.add(path)
      setExpanded(next)
    }
  }

  const visible = useMemo(() => (root ? flatten(root, expanded) : []), [root, expanded])
  const visiblePaths = useMemo(() => new Set(visible.map((item) => item.node.path)), [visible])

  // Elemento que recibe el Tab (roving tabindex): el enfocado, el actual o la raíz.
  const tabStop =
    (focusedPath && visiblePaths.has(focusedPath) && focusedPath) ||
    (currentDirectory && visiblePaths.has(currentDirectory) && currentDirectory) ||
    visible[0]?.node.path ||
    null

  if (!root) {
    return (
      <p className={`px-3 py-2 font-mono text-xs text-fg-muted ${className}`} role="status">
        Cargando archivos…
      </p>
    )
  }

  const toggle = (path: string, open?: boolean) => {
    setExpanded((prev) => {
      const next = new Set(prev)
      const shouldOpen = open ?? !next.has(path)
      if (shouldOpen) next.add(path)
      else next.delete(path)
      return next
    })
  }

  const focusPath = (path: string) => {
    setFocusedPath(path)
    itemRefs.current.get(path)?.focus()
  }

  const onKeyDown = (event: KeyboardEvent<HTMLUListElement>) => {
    const index = visible.findIndex((item) => item.node.path === tabStop)
    const item = visible[index]
    if (!item) return
    const { node } = item
    const dir = isDirectory(node)
    const open = dir && expanded.has(node.path)
    let handled = true

    switch (event.key) {
      case 'ArrowDown': {
        const next = visible[index + 1]
        if (next) focusPath(next.node.path)
        break
      }
      case 'ArrowUp': {
        const prev = visible[index - 1]
        if (prev) focusPath(prev.node.path)
        break
      }
      case 'ArrowRight':
        if (dir && !open) toggle(node.path, true)
        else if (open && node.children?.[0]) focusPath(node.children[0].path)
        break
      case 'ArrowLeft':
        if (open) toggle(node.path, false)
        else if (item.parentPath) focusPath(item.parentPath)
        break
      case 'Home': {
        const first = visible[0]
        if (first) focusPath(first.node.path)
        break
      }
      case 'End': {
        const last = visible.at(-1)
        if (last) focusPath(last.node.path)
        break
      }
      case 'Enter':
      case ' ':
        if (dir) toggle(node.path)
        break
      default:
        handled = false
    }
    if (handled) event.preventDefault()
  }

  const renderNode = (node: LabFsNode, level: number) => {
    const dir = isDirectory(node)
    const open = dir && expanded.has(node.path)
    const current = dir && node.path === currentDirectory
    const Icon = dir ? (open ? FolderOpen : Folder) : FileText
    const children = node.children ?? []

    return (
      <li
        key={node.path}
        ref={(element) => {
          if (element) itemRefs.current.set(node.path, element)
          else itemRefs.current.delete(node.path)
        }}
        role="treeitem"
        aria-level={level}
        aria-expanded={dir ? open : undefined}
        aria-selected={current}
        aria-current={current ? 'location' : undefined}
        aria-label={node.name}
        title={node.path}
        tabIndex={node.path === tabStop ? 0 : -1}
        data-path={node.path}
        data-current={current ? 'true' : undefined}
        onFocus={(event) => {
          if (event.target === event.currentTarget) setFocusedPath(node.path)
        }}
        className="rounded-sm outline-none focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-accent"
      >
        <div
          onClick={() => {
            setFocusedPath(node.path)
            if (dir) toggle(node.path)
          }}
          style={{ paddingLeft: `${(level - 1) * 0.875 + 0.25}rem` }}
          className={`flex cursor-default items-center gap-1.5 rounded-sm py-1 pr-2 font-mono text-[13px] ${
            current ? 'bg-accent-soft text-fg' : 'text-fg-muted hover:bg-surface-overlay/60 hover:text-fg'
          }`}
        >
          <ChevronRight
            aria-hidden="true"
            className={`size-3.5 shrink-0 transition-transform ${dir ? '' : 'invisible'} ${open ? 'rotate-90' : ''}`}
          />
          <Icon aria-hidden="true" className={`size-4 shrink-0 ${dir ? 'text-accent' : 'text-fg-muted'}`} />
          <span className="truncate">{node.name}</span>
        </div>
        {dir && open && children.length > 0 ? (
          <ul role="group">{children.map((child) => renderNode(child, level + 1))}</ul>
        ) : null}
      </li>
    )
  }

  return (
    <ul role="tree" aria-label="Sistema de archivos del laboratorio" onKeyDown={onKeyDown} className={className}>
      {renderNode(root, 1)}
    </ul>
  )
}
