import React, { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { createTask } from './api.js'
import { demoTask } from './demo.js'
import { Icon } from './Icons.jsx'
import RepositoryAdvice from './RepositoryAdvice.jsx'
import { repositoryPath } from './repositoryAdvice.js'
import Sidebar from './Sidebar.jsx'
import TaskView from './TaskView.jsx'
import { agents, allAgents } from './workflow.js'
import './style.css'

const initialRepos = ['https://github.com/pallets/flask', 'https://github.com/pypa/sampleproject']
const storageKey = 'repograph.workspace.v1'

function readWorkspace() {
  try {
    const data = JSON.parse(localStorage.getItem(storageKey))
    const repositories = data.repositories.filter(url => typeof url === 'string' && repositoryPath(url))
    const history = data.history.filter(item => item && typeof item.id === 'string' &&
      typeof item.prompt === 'string' && repositoryPath(item.repository_url) &&
      Array.isArray(item.agents) && item.agents.length && item.agents.every(id => allAgents.includes(id)))
    return { repositories: repositories.length ? repositories : initialRepos, history,
      url: repositories.includes(data.url) ? data.url : repositories[0] ?? initialRepos[0],
      task: history.find(item => item.id === data.taskId) ?? null }
  } catch {
    return { repositories: initialRepos, history: [], url: initialRepos[0], task: null }
  }
}

function App() {
  const [saved] = useState(readWorkspace)
  const [repositories, setRepositories] = useState(saved.repositories)
  const [url, setUrl] = useState(saved.url)
  const [history, setHistory] = useState(saved.history)
  const [task, setTask] = useState(saved.task)
  const [members, setMembers] = useState(allAgents)
  const [prompt, setPrompt] = useState('')
  const [error, setError] = useState('')
  const [invalid, setInvalid] = useState(false)
  const [busy, setBusy] = useState(false)
  const [menu, setMenu] = useState(false)
  const textarea = useRef(null)
  const toggle = useRef(null)
  const heading = useRef(null)
  const activeUrl = task?.demo ? '' : task?.repository_url ?? url
  const path = repositoryPath(activeUrl)

  useEffect(() => {
    try { localStorage.setItem(storageKey, JSON.stringify({ repositories, url, history, taskId: task?.id })) }
    catch { /* Storage is optional in private browsing. */ }
  }, [repositories, url, history, task])

  useEffect(() => {
    if (!menu) return
    document.querySelector('.new-task')?.focus()
    const mobile = window.matchMedia('(max-width: 860px)')
    const resize = () => { if (!mobile.matches) setMenu(false) }
    const dismiss = event => {
      if (event.key === 'Escape') { setMenu(false); requestAnimationFrame(() => toggle.current.focus()) }
    }
    document.addEventListener('keydown', dismiss)
    mobile.addEventListener('change', resize)
    return () => {
      document.removeEventListener('keydown', dismiss)
      mobile.removeEventListener('change', resize)
    }
  }, [menu])

  function newTask() {
    setTask(null)
    setError('')
    setInvalid(false)
    setPrompt('')
    setMembers(allAgents)
    setMenu(false)
    requestAnimationFrame(() => textarea.current?.focus())
  }

  function pickRepository(address) {
    setRepositories(current => current.includes(address) ? current : [address, ...current])
    setUrl(address)
    setTask(null)
    setMenu(false)
    setError('')
    setInvalid(false)
    requestAnimationFrame(() => heading.current?.focus())
  }

  function toggleAgent(id) {
    setMembers(current => current.includes(id)
      ? current.filter(member => member !== id)
      : allAgents.filter(member => member === id || current.includes(member)))
    setError('')
  }

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    if (!members.length) { setError('Выберите хотя бы одного агента.'); return }
    if (!prompt.trim()) {
      setInvalid(true)
      setError('Опишите, что нужно сделать в репозитории.')
      textarea.current.focus()
      return
    }
    setBusy(true)
    setError('')
    const input = { repository_url: url, prompt: prompt.trim(), agents: members }
    try {
      const created = await createTask(input)
      const next = { ...input, id: String(created.task_id), status: created.status }
      setHistory(current => [next, ...current.filter(item => item.id !== next.id)].slice(0, 12))
      setTask(next)
      setPrompt('')
    } catch (reason) { setError(reason.message) }
    finally { setBusy(false) }
  }

  function openTask(item) {
    setTask(item)
    if (!item.demo) setUrl(item.repository_url)
    setMenu(false)
    setError('')
  }

  return <div className={'app-shell' + (menu ? ' menu-open' : '')}>
    <Sidebar repositories={repositories} activeUrl={activeUrl} history={history} task={task} busy={busy}
      onNew={newTask} onRepository={pickRepository} onTask={openTask} onDemo={() => openTask(demoTask)} />
    {menu && <button className="menu-backdrop" aria-label="Закрыть меню" onClick={() => {
      setMenu(false); requestAnimationFrame(() => toggle.current.focus())
    }} />}
    <div className="main-column" inert={menu}>
      <header className="topbar">
        <button className="mobile-toggle" ref={toggle} aria-label="Меню репозиториев" aria-controls="navigation"
          aria-expanded={menu} onClick={() => setMenu(value => !value)}><Icon name="menu" /></button>
        <div className="breadcrumbs"><Icon name="branch" /><span>Проекты</span><span aria-hidden="true">/</span>
          <span>{task?.demo ? 'Учебный пример' : path}</span>
        </div>
        {activeUrl && <a className="repo-link" href={activeUrl} target="_blank" rel="noreferrer">
          <span>GitHub</span><Icon name="external" />
        </a>}
      </header>
      <main className="workspace">
        {task ? <TaskView key={task.id} task={task} onNew={newTask} /> : <>
          <div className="intro">
            <span className="eyebrow">Новая задача</span>
            <h1 ref={heading} tabIndex="-1">Работа с репозиторием</h1>
            <p className="intro-copy">Выберите, кто составит план, подготовит изменения или проверит код.</p>
          </div>
          <section className="team-section" aria-labelledby="team-heading">
            <div className="section-heading"><h2 id="team-heading">Состав команды</h2>
              <span className="selection-count" aria-live="polite">Выбрано {members.length} из 3</span>
            </div>
            <div className="agent-grid">{agents.map(agent => (
              <button type="button" className="agent-card" key={agent.id} aria-pressed={members.includes(agent.id)}
                disabled={busy} onClick={() => toggleAgent(agent.id)}>
                <span className={'agent-art ' + agent.id} aria-hidden="true">
                  <Icon className="agent-glyph" name={agent.id} /><span className="selection-mark" />
                </span>
                <span className="agent-copy"><strong>{agent.name}</strong><small>{agent.detail}</small></span>
              </button>
            ))}</div>
          </section>
          <form className="composer" onSubmit={submit} noValidate>
            <div className="section-heading"><label htmlFor="prompt">Описание задачи</label>
              <button className="prompt-example" type="button" disabled={busy} onClick={() => {
                setPrompt('Проверь, как в README описан запуск тестов. Предложи недостающие команды и покажи изменения в diff.')
                setInvalid(false); setError(''); textarea.current.focus()
              }}>Пример запроса</button>
            </div>
            <div className="composer-field">
              <textarea ref={textarea} id="prompt" name="prompt" rows={3} required maxLength={10000} disabled={busy}
                placeholder="Что нужно изменить или проверить?" value={prompt}
                aria-invalid={invalid} aria-describedby={error ? 'task-error' : undefined}
                onChange={event => { setPrompt(event.target.value); setError(''); setInvalid(false) }}
                onKeyDown={event => {
                  if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
                    event.preventDefault(); event.currentTarget.form.requestSubmit()
                  }
                }} />
              <div className="composer-actions">
                <span className="composer-hint"><Icon name="book" />{path}</span>
                <button className="primary" type="submit" disabled={busy}>{busy ? 'Создаём задачу…' : 'Запустить задачу'}</button>
              </div>
            </div>
            {error && <p className="error" id="task-error" role="alert">{error}</p>}
          </form>
        </>}
        {activeUrl && <RepositoryAdvice url={activeUrl} />}
      </main>
    </div>
  </div>
}

createRoot(document.getElementById('root')).render(<App />)
