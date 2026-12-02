/** `/home/estudiante/docs` → `['/', '/home', '/home/estudiante', '/home/estudiante/docs']`. */
export function ancestorPaths(path: string): string[] {
  const parts = path.split('/').filter(Boolean)
  const result = ['/']
  let current = ''
  for (const part of parts) {
    current += `/${part}`
    result.push(current)
  }
  return result
}
