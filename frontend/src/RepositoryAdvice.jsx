import React, { useEffect, useState } from 'react'
import { getRepositoryAdvice, repositoryPath } from './repositoryAdvice.js'

const examples = {
  'pallets/flask': {
    title: 'Добавьте один пример Flask в проверку установки пакета.',
    source: 'https://github.com/pallets/flask/tree/main/examples',
    sourceLabel: 'Открыть examples/ на GitHub',
  },
  'pypa/sampleproject': {
    title: 'Запустите тесты на установленном wheel, чтобы проверить состав пакета.',
    source: 'https://github.com/pypa/sampleproject/tree/main/tests',
    sourceLabel: 'Открыть tests/ на GitHub',
  },
}

export default function RepositoryAdvice({ url }) {
  const path = repositoryPath(url)
  const [result, setResult] = useState(null)
  const [attempt, setAttempt] = useState(0)
  const advice = result?.path === path && result.attempt === attempt ? result.advice : null
  const state = path ? advice?.state ?? 'loading' : 'empty'
  const saved = state === 'unavailable' && examples[path]
  const suggestion = saved || advice

  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    let active = true
    let timeout
    const timer = setTimeout(async () => {
      timeout = setTimeout(() => controller.abort(), 8000)
      const next = await getRepositoryAdvice(path, controller.signal)
      clearTimeout(timeout)
      if (active) setResult({ path, attempt, advice: next })
    }, 450)
    return () => {
      active = false
      clearTimeout(timer)
      clearTimeout(timeout)
      controller.abort()
    }
  }, [path, attempt])

  return (
    <section className="advice" data-state={state} aria-labelledby="advice-heading">
      <h2 className="advice-heading" id="advice-heading">Рекомендации по репозиторию</h2>
      <div className="advice-body" aria-live="polite">
        {state === 'empty' && <p className="advice-observation">Введите ссылку на публичный GitHub-репозиторий.</p>}
        {state === 'loading' && <p className="advice-observation">Смотрим файлы в корне {path}…</p>}
        {advice && (
          <>
            <span className="advice-label">{saved ? 'По сохранённому примеру' : state === 'ready' ? 'По файлам репозитория' : 'Общий совет'}</span>
            <h3 className="advice-title">{suggestion.title ?? 'Проверьте инструкцию запуска в чистом окружении.'}</h3>
            <p className="advice-observation">{advice.observation}</p>
            {suggestion.source && <a className="advice-source" href={suggestion.source} target="_blank" rel="noreferrer">{suggestion.sourceLabel}</a>}
            {state === 'unavailable' && (
              <button type="button" className="advice-retry" onClick={() => setAttempt(current => current + 1)}>
                Повторить проверку
              </button>
            )}
          </>
        )}
      </div>
    </section>
  )
}
