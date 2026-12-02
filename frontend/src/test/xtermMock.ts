/**
 * Dobles de @xterm/xterm y @xterm/addon-fit para jsdom (no hay canvas).
 * Registran write/clear/dispose/onData para que los tests los inspeccionen.
 */

type DataListener = (data: string) => void

export class FakeTerminal {
  static instances: FakeTerminal[] = []

  readonly options: Record<string, unknown>
  cols = 80
  rows = 24
  element: HTMLElement | null = null
  writes: string[] = []
  clearCount = 0
  disposed = false
  focused = false
  addons: FakeFitAddon[] = []
  private listeners = new Set<DataListener>()

  constructor(options: Record<string, unknown> = {}) {
    this.options = options
    FakeTerminal.instances.push(this)
  }

  static latest(): FakeTerminal {
    const term = FakeTerminal.instances.at(-1)
    if (!term) throw new Error('No se ha creado ninguna terminal')
    return term
  }

  static reset(): void {
    FakeTerminal.instances = []
  }

  open(parent: HTMLElement): void {
    const element = document.createElement('div')
    element.className = 'xterm'
    parent.appendChild(element)
    this.element = element
  }

  loadAddon(addon: FakeFitAddon): void {
    this.addons.push(addon)
  }

  write(data: string): void {
    this.writes.push(data)
  }

  clear(): void {
    this.clearCount += 1
    this.writes.push('<clear>')
  }

  focus(): void {
    this.focused = true
  }

  onData(listener: DataListener) {
    this.listeners.add(listener)
    return { dispose: () => this.listeners.delete(listener) }
  }

  get listenerCount(): number {
    return this.listeners.size
  }

  /** Simula que el usuario teclea o pega `data`. */
  type(data: string): void {
    for (const listener of [...this.listeners]) listener(data)
  }

  /** Salida escrita, sin secuencias de control, para hacer aserciones legibles. */
  get text(): string {
    return this.writes
      .join('')
      // oxlint-disable-next-line no-control-regex
      .replace(/\u001b\[[0-9;?]*[A-Za-z]/g, '')
      .replace(/\r(?!\n)/g, '')
  }

  dispose(): void {
    this.disposed = true
    this.listeners.clear()
    this.element?.remove()
  }
}

export class FakeFitAddon {
  static instances: FakeFitAddon[] = []
  fitCount = 0
  disposed = false

  constructor() {
    FakeFitAddon.instances.push(this)
  }

  activate(): void {}

  fit(): void {
    this.fitCount += 1
  }

  dispose(): void {
    this.disposed = true
  }
}
