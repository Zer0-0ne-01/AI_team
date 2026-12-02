import React, { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { createTask, getTask, getResult } from './api.js'
import TaskResult from './TaskResult.jsx'
import './style.css'

const agents = [
  { name: 'Analyst', initials: 'AN', detail: 'Изучает репозиторий и составляет план' },
  { name: 'Developer', initials: 'DV', detail: 'Готовит изменения в коде' },
  { name: 'Reviewer', initials: 'RV', detail: 'Проверяет изменения и критерии приёмки' },
]

const stages = [
  { label: 'Задача создана', states: ['Ожидает', 'Ожидает', 'Ожидает'] },
  { label: 'Получение репозитория', states: ['Ожидает', 'Ожидает', 'Ожидает'] },
  { label: 'Анализ репозитория', states: ['В работе', 'Ожидает', 'Ожидает'] },
  { label: 'Подготовка изменений', states: ['Готово', 'В работе', 'Ожидает'] },
  { label: 'Проверка изменений', states: ['Готово', 'Готово', 'В работе'] },
  { label: 'Исправление замечаний', states: ['Готово', 'В работе', 'Нужны правки'] },
  { label: 'Задача завершена', states: ['Готово', 'Готово', 'Готово'] },
  { label: 'Задача завершена с замечаниями', states: ['Готово', 'Готово', 'Есть замечания'] },
  { label: 'Выполнение прервано', states: [] },
]
const statusNames = ['created', 'fetching_repository', 'analyzing', 'developing', 'reviewing',
  'revision', 'completed', 'completed_with_warnings', 'failed']
const stagesByStatus = new Map(statusNames.map((name, index) => [name, stages[index]]))
const completed = new Set(['completed', 'completed_with_warnings'])

const repositoryPattern = /^https:\/\/github\.com\/[a-z\d][a-z\d-]*\/[a-z\d_.-]+\/?$/i

function App() {
  const [task, setTask] = useState(null)
  const [snapshot, setSnapshot] = useState(null)
  const [result, setResult] = useState(null)
  const [requestError, setRequestError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [retry, setRetry] = useState(0)
  const [errors, setErrors] = useState({})
  const heading = useRef(null)
  const status = snapshot?.status
  const finished = completed.has(status)
  const failed = status === 'failed'
  const stage = stagesByStatus.get(status)
  const screen = finished ? 'Результат задачи' : task ? 'Выполнение задачи' : 'Новая задача'

  useEffect(() => {
    heading.current.focus()
  }, [screen])

  useEffect(() => {
    if (!task) return
    const controller = new AbortController()
    const { signal } = controller
    let timer

    async function poll() {
      try {
        const current = await getTask(task.id, signal)
        if (signal.aborted) return
        setSnapshot(current)
        if (completed.has(current.status)) {
          const output = await getResult(task.id, signal)
          if (!signal.aborted) setResult(output)
        } else if (current.status !== 'failed') {
          timer = setTimeout(poll, 1500)
        }
      } catch (error) {
        if (!signal.aborted) setRequestError(error.message)
      }
    }

    poll()
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [task, retry])

  async function submit(event) {
    event.preventDefault()
    if (submitting) return
    const form = event.currentTarget
    const repositoryUrl = form.elements.repository_url.value.trim()
    const prompt = form.elements.prompt.value.trim()
    const nextErrors = {}

    if (!repositoryPattern.test(repositoryUrl) || /\/\.{1,2}\/?$/.test(repositoryUrl)) {
      nextErrors.repository_url = 'Введите ссылку вида https://github.com/owner/repository.'
    }
    if (!prompt) nextErrors.prompt = 'Опишите, что нужно изменить в репозитории.'

    setErrors(nextErrors)
    const firstInvalid = Object.keys(nextErrors)[0]
    if (firstInvalid) {
      form.elements[firstInvalid].focus()
      return
    }

    setSubmitting(true)
    setRequestError('')
    const input = { repository_url: repositoryUrl, prompt }
    try {
      const created = await createTask(input)
      setSnapshot(created)
      setTask({ ...input, id: created.task_id })
    } catch (error) {
      setRequestError(error.message)
    } finally {
      setSubmitting(false)
    }
  }

  function reset() {
    setTask(null)
    setSnapshot(null)
    setResult(null)
    setRequestError('')
  }

  function clearError(event) {
    const { name } = event.target
    setErrors(current => ({ ...current, [name]: undefined }))
  }

  return (
    <>
      <header className="topbar">
        <div className="brand"><span className="brand-mark" aria-hidden="true">AT</span> Agent Team</div>
      </header>
      <main>
        <div className="intro">
          <div className="intro-copy">
            <h1 tabIndex="-1" ref={heading}>{screen}</h1>
            {!task && <p>Укажите публичный репозиторий GitHub и опишите изменение.</p>}
          </div>
          <div className="signal" aria-hidden="true">
            <span /><span /><span />
          </div>
        </div>
        <div className="workspace">
          <section className="panel" aria-labelledby="task-heading">
            {task ? (
              <>
                <h2 id="task-heading">Запрос</h2>
                <p className="repository">{task.repository_url}</p>
                <p className="description">{task.prompt}</p>
                <div className="progress-card">
                  <p role="status">{stage?.label ?? 'Ожидаем статус задачи'}</p>
                  <small>Задача {task.id}</small>
                  {!finished && !failed && !requestError && <progress aria-label="Задача выполняется" />}
                </div>
                {requestError && (
                  <>
                    <p className="error" role="alert">{requestError}</p>
                    <button className="secondary" onClick={() => {
                      setRequestError('')
                      setRetry(current => current + 1)
                    }}>Обновить статус</button>
                  </>
                )}
                {failed && <p className="error" role="alert">{snapshot.error_message || 'Сервер не смог выполнить задачу.'}</p>}
                {finished && !result && !requestError && <p role="status">Загружаем результат…</p>}
                {result && <TaskResult result={result} />}
                <button className="secondary" onClick={reset}>К новой задаче</button>
              </>
            ) : (
              <>
                <h2 id="task-heading">Параметры задачи</h2>
                <form noValidate onSubmit={submit} onInput={clearError}>
                  <div className="field">
                    <label htmlFor="repository_url">GitHub-репозиторий</label>
                    <input id="repository_url" name="repository_url" type="url" required
                      placeholder="https://github.com/owner/repository"
                      aria-invalid={Boolean(errors.repository_url)}
                      aria-describedby={errors.repository_url ? 'repository-error' : undefined} />
                    {errors.repository_url && <small className="error" id="repository-error" role="alert">{errors.repository_url}</small>}
                  </div>
                  <div className="field">
                    <label htmlFor="prompt">Описание задачи</label>
                    <textarea id="prompt" name="prompt" rows="5" required
                      placeholder="Например, добавь функцию вычисления среднего значения и покрой её тестами."
                      aria-invalid={Boolean(errors.prompt)}
                      aria-describedby={errors.prompt ? 'prompt-error' : undefined} />
                    {errors.prompt && <small className="error" id="prompt-error" role="alert">{errors.prompt}</small>}
                  </div>
                  {requestError && <p className="error" role="alert">{requestError}</p>}
                  <button type="submit" disabled={submitting}>{submitting ? 'Создаём задачу…' : 'Запустить задачу'}</button>
                </form>
              </>
            )}
          </section>
          <aside className="panel" aria-labelledby="team-heading">
            <h2 id="team-heading">Маршрут задачи</h2>
            <ol className="agents">
              {agents.map((agent, index) => {
                const status = task ? stage?.states[index] : null
                return (
                  <li className="agent" key={agent.name}>
                    <span className="agent-mark" aria-hidden="true">{agent.initials}</span>
                    <div className="agent-info">
                      <strong>{agent.name}</strong>
                      <small>{agent.detail}</small>
                      {status && <span className="status" data-active={status === 'В работе'}>{status}</span>}
                    </div>
                  </li>
                )
              })}
            </ol>
          </aside>
        </div>
      </main>
    </>
  )
}

createRoot(document.getElementById('root')).render(<App />)
