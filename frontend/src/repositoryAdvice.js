const repositoryLink = /^https:\/\/github\.com\/([a-z\d][a-z\d-]*)\/([a-z\d_.-]+)\/?$/i

export function repositoryPath(url) {
  const match = repositoryLink.exec(url?.trim() ?? '')
  if (!match) return ''
  const name = match[2].replace(/\.git$/i, '')
  return name && name !== '.' && name !== '..' ? `${match[1]}/${name}` : ''
}

const suggestions = [
  { type: 'dir', name: /^(?:tests?|__tests__)$/i, title: 'Проверьте граничные значения в тестах для одной публичной функции.' },
  { type: 'dir', name: /^examples?$/i, title: 'Включите запуск одного из примеров в автоматические проверки.' },
  { type: 'dir', name: /^docs?$/i, title: 'Проверьте пример из документации в чистом окружении.' },
  { type: 'file', name: /^readme(?:\.|$)/i, title: 'Пройдите шаги установки из README и сверьте результат с примером.' },
]

function unavailable(observation) {
  return { state: 'unavailable', observation }
}

export async function getRepositoryAdvice(path, signal) {
  const repository = `https://github.com/${path}`
  try {
    const response = await fetch(`https://api.github.com/repos/${path}/contents`, {
      headers: { Accept: 'application/vnd.github+json' },
      signal,
    })
    if (response.status === 404) {
      return unavailable('GitHub не нашёл файлы по этой ссылке. Проверьте адрес и публичный доступ к репозиторию.')
    }
    if (response.status === 403 || response.status === 429) {
      const body = await response.json().catch(() => null)
      const limited = response.status === 429 || response.headers.get('x-ratelimit-remaining') === '0'
        || response.headers.has('retry-after') || /rate limit/i.test(body?.message ?? '')
      return unavailable(limited ? 'Достигнут лимит запросов к GitHub. Попробуйте позже.'
        : 'GitHub ограничил доступ к файлам репозитория.')
    }
    if (!response.ok) return unavailable('GitHub не вернул файлы репозитория.')

    const entries = await response.json()
    if (!Array.isArray(entries)) return unavailable('GitHub не вернул список файлов.')
    for (const suggestion of suggestions) {
      const entry = entries.find(item => item?.type === suggestion.type && suggestion.name.test(item.name))
      if (!entry) continue
      const directory = entry.type === 'dir'
      const label = directory ? `${entry.name}/` : entry.name
      const source = /^https:\/\/github\.com\//i.test(entry.html_url) ? entry.html_url : repository
      return {
        state: 'ready',
        title: suggestion.title,
        observation: `В корне ${path} есть ${directory ? 'каталог' : 'файл'} ${label}.`,
        source,
        sourceLabel: source === repository ? 'Открыть репозиторий на GitHub' : `Открыть ${label} на GitHub`,
      }
    }
    return {
      state: 'ready',
      title: 'Добавьте в README короткий пример запуска и ожидаемый результат.',
      observation: `В списке файлов корня ${path}, который вернул GitHub, нет README.`,
      source: repository,
      sourceLabel: 'Открыть репозиторий на GitHub',
    }
  } catch (error) {
    return unavailable(error.name === 'AbortError' ? 'GitHub не ответил вовремя.'
      : 'Не удалось получить файлы с GitHub. Проверьте подключение.')
  }
}
