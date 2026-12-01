import React, { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './style.css'

const agents = [
  { name: 'Analyst', initials: 'AN', detail: 'Изучает репозиторий и составляет план' },
  { name: 'Developer', initials: 'DV', detail: 'Готовит изменения в коде' },
  { name: 'Reviewer', initials: 'RV', detail: 'Проверяет изменения и критерии приёмки' },
]

const stages = [
  { label: 'Получение репозитория', states: ['Ожидает', 'Ожидает', 'Ожидает'] },
  { label: 'Анализ репозитория', states: ['В работе', 'Ожидает', 'Ожидает'] },
  { label: 'Подготовка изменений', states: ['Готово', 'В работе', 'Ожидает'] },
  { label: 'Проверка изменений', states: ['Готово', 'Готово', 'В работе'] },
  { label: 'Исправление замечаний', states: ['Готово', 'В работе', 'Нужны правки'] },
  { label: 'Повторная проверка', states: ['Готово', 'Готово', 'В работе'] },
  { label: 'Демо завершено', states: ['Готово', 'Готово', 'Готово'] },
]

const repositoryPattern = /^https:\/\/github\.com\/[a-z\d][a-z\d-]*\/[a-z\d_.-]+\/?$/i

function App() {
  const [task, setTask] = useState(null)
  const [step, setStep] = useState(0)
  const [errors, setErrors] = useState({})
  const heading = useRef(null)
  const stage = stages[step]
  const finished = step === stages.length - 1

  useEffect(() => {
    if (task) heading.current.focus()
  }, [task])

  useEffect(() => {
    if (!task || finished) return
    const timer = setTimeout(() => setStep(step + 1), 1600)
    return () => clearTimeout(timer)
  }, [task, step, finished])

  function submit(event) {
    event.preventDefault()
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

    setStep(0)
    setTask({ repository_url: repositoryUrl, prompt })
  }

  function clearError(event) {
    const { name } = event.target
    setErrors(current => ({ ...current, [name]: undefined }))
  }

  return (
    <>
      <header className="topbar">
        <div className="brand"><span className="brand-mark" aria-hidden="true">AT</span> Agent Team</div>
        <span className="mode">Демо-режим</span>
      </header>
      <main>
        <div className="intro">
          <div className="intro-copy">
            <h1 tabIndex="-1" ref={heading}>{task ? 'Выполнение задачи' : 'Новая задача'}</h1>
            <p>{task ? 'Следите за работой команды по этапам.' : 'Укажите публичный репозиторий GitHub и опишите изменение.'}</p>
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
                  <p role="status">{stage.label}</p>
                  <progress aria-label="Ход демонстрации" max={stages.length} value={step + 1} />
                  <small>Этапы имитируются в браузере.</small>
                </div>
                <button className="secondary" onClick={() => setTask(null)}>К новой задаче</button>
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
                  <button type="submit">Запустить демо</button>
                </form>
              </>
            )}
          </section>
          <aside className="panel" aria-labelledby="team-heading">
            <h2 id="team-heading">Маршрут задачи</h2>
            <ol className="agents">
              {agents.map((agent, index) => {
                const status = task ? stage.states[index] : null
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
