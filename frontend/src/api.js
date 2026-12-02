const base = (import.meta.env?.VITE_API_URL ?? '').replace(/\/+$/, '')

async function request(path, options) {
  const response = await fetch(`${base}/api/tasks${path}`, options)
  const data = await response.json().catch(() => null)
  if (!response.ok || !data || typeof data !== 'object' || Array.isArray(data)) {
    throw new Error(typeof data?.detail === 'string'
      ? data.detail
      : 'Сервер не вернул данные задачи. Проверьте подключение и повторите попытку.')
  }
  return data
}

export async function createTask(input) {
  const task = await request('', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
  })
  if (task.task_id == null || task.task_id === '') {
    throw new Error('Сервер не прислал идентификатор задачи.')
  }
  return task
}

export function getTask(id, signal) {
  return request(`/${encodeURIComponent(id)}`, { signal })
}

export function getResult(id, signal) {
  return request(`/${encodeURIComponent(id)}/result`, { signal })
}
