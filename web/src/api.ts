import type {Component, FeedEvaluation, Project, ProjectSummary, SolveResult, StoredProject} from './types'

export class ApiError extends Error {
  constructor(message: string, readonly code?: string, readonly context?: Record<string, unknown>) {
    super(message)
  }
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    headers: {'Content-Type': 'application/json', ...options?.headers},
    ...options,
  })
  if (!response.ok) {
    const body = await response.json().catch(() => ({detail: response.statusText}))
    const detail = body.detail
    const message = typeof detail === 'string' ? detail : detail?.message ?? JSON.stringify(detail)
    throw new ApiError(message, typeof detail === 'object' ? detail?.code : undefined, typeof detail === 'object' ? detail?.context : undefined)
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export const api = {
  examples: () => request<Array<{id: string; name: string}>>('/api/v1/examples'),
  example: (id: string) => request<Project>(`/api/v1/examples/${encodeURIComponent(id)}`),
  projects: () => request<ProjectSummary[]>('/api/v1/projects'),
  project: (id: string) => request<StoredProject>(`/api/v1/projects/${id}`),
  create: (project: Project) => request<StoredProject>('/api/v1/projects', {
    method: 'POST', body: JSON.stringify({project}),
  }),
  update: (id: string, project: Project) => request<StoredProject>(`/api/v1/projects/${id}`, {
    method: 'PUT', body: JSON.stringify({project}),
  }),
  solve: (project: Project) => request<SolveResult>('/api/v1/solve', {
    method: 'POST', body: JSON.stringify({project}),
  }),
  evaluateFeed: (components: Component[], state: Record<string, unknown>) => request<FeedEvaluation>('/api/v1/feed/evaluate', {
    method: 'POST', body: JSON.stringify({components, state}),
  }),
}
