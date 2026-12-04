const base = (import.meta.env?.VITE_API_URL ?? '').replace(/\/+$/, '')

const messages = {
  task_not_found: 'Сервер не нашёл эту задачу. Можно начать новую.',
  result_not_ready: 'Сервер ещё готовит отчёт. Повторите запрос чуть позже.',
  validation_error: 'Сервер отклонил параметры задачи. Проверьте адрес репозитория и выбранные роли.',
  repository_unavailable: 'Файлы недоступны на GitHub. Проверьте ссылку и публичный доступ.',
  repository_timeout: 'GitHub не ответил вовремя. Попробуйте позже.',
  repository_invalid_response: 'GitHub вернул неполные данные о репозитории.',
  repository_response_too_large: 'Ответ GitHub превышает допустимый размер.',
  github_request_failed: 'GitHub отклонил запрос файлов репозитория.',
  github_rate_limited: 'Достигнут лимит запросов к GitHub. Попробуйте позже.',
  github_unavailable: 'Серверу не удалось подключиться к GitHub.',
  orchestration_failed: 'Сервер прервал обработку задачи.',
  internal_error: 'Сервер не смог обработать запрос.',
  agent_provider_failed: 'Сервис модели недоступен. Проверьте настройки подключения на сервере.',
  task_timeout: 'Сервер превысил время ожидания ответа.',
  invalid_agent_response: 'Ответ агента не удалось обработать.',
}

export function errorMessage(error) {
  return messages[error?.code] ?? error?.message ?? 'Сервер не смог выполнить задачу.'
}

async function request(path, options) {
  let response
  const timeout = AbortSignal.timeout(20000)
  try {
    response = await fetch(`${base}/api/tasks${path}`, { ...options,
      signal: options?.signal ? AbortSignal.any([options.signal, timeout]) : timeout })
  } catch (error) {
    if (options?.signal?.aborted) throw error
    throw new Error(timeout.aborted ? 'Сервер не ответил вовремя. Повторите запрос.'
      : 'Нет связи с сервером задач. Проверьте подключение и повторите попытку.')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok || !data || typeof data !== 'object' || Array.isArray(data)) {
    if (data?.error) throw new Error(errorMessage(data.error))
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
