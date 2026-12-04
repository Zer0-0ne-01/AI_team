import React, { useEffect, useRef, useState } from 'react'
import { Brand, Icon } from './Icons.jsx'
import { repositoryPath } from './repositoryAdvice.js'

export default function Sidebar({ repositories, activeUrl, history, task, busy, onNew, onRepository, onTask, onDemo }) {
  const [adding, setAdding] = useState(false)
  const [address, setAddress] = useState('')
  const [error, setError] = useState('')
  const input = useRef(null)

  useEffect(() => { if (adding) input.current.focus() }, [adding])

  function add(event) {
    event.preventDefault()
    const path = repositoryPath(address)
    if (!path) {
      setError('Введите ссылку вида https://github.com/owner/repository.')
      input.current.focus()
      return
    }
    onRepository('https://github.com/' + path)
    setAddress('')
    setAdding(false)
  }

  return <aside id="navigation" className="sidebar" aria-label="Рабочее пространство">
    <Brand />
    <button className="new-task" disabled={busy} onClick={onNew}><Icon name="plus" />Новая задача</button>
    <section className="sidebar-section" aria-labelledby="repo-list-label">
      <h2 className="sidebar-label" id="repo-list-label">Репозитории</h2>
      <ul className="sidebar-list">{repositories.map(url => {
        const path = repositoryPath(url)
        const [owner, name] = path.split('/')
        return <li key={url}><button disabled={busy} className={'nav-button' + (activeUrl === url ? ' active' : '')}
          aria-current={activeUrl === url} title={path} onClick={() => onRepository(url)}>
          <Icon name="book" /><span><b>{name}</b><small>{owner}</small></span>
        </button></li>
      })}</ul>
      <button className="repo-add" disabled={busy} aria-expanded={adding}
        onClick={() => { setError(''); setAdding(open => !open) }}>
        <Icon name="plus" />{adding ? 'Закрыть форму' : 'Добавить репозиторий'}
      </button>
      {adding && <form className="repo-form" onSubmit={add} noValidate>
        <label htmlFor="repository_url">Ссылка на GitHub</label>
        <input ref={input} id="repository_url" name="repository_url" type="url" required maxLength={2048}
          value={address} placeholder="https://github.com/owner/repo" aria-invalid={Boolean(error)}
          aria-describedby={error ? 'repo-error' : undefined}
          onChange={event => { setAddress(event.target.value); setError('') }} />
        {error && <small className="error" id="repo-error" role="alert">{error}</small>}
        <button className="secondary" disabled={busy}>Добавить</button>
      </form>}
    </section>
    <section className="sidebar-section" aria-labelledby="recent-label">
      <h2 className="sidebar-label" id="recent-label">Последние задачи</h2>
      {history.length ? <ul className="sidebar-list">{history.map(item => (
        <li key={item.id}><button className={'nav-button' + (task?.id === item.id ? ' active' : '')}
          disabled={busy} title={item.prompt} onClick={() => onTask(item)}><Icon name="task" /><span>{item.prompt}</span></button></li>
      ))}</ul> : <p className="empty-history">Здесь появятся запущенные задачи.</p>}
    </section>
    <button className="sidebar-footer" onClick={onDemo} disabled={busy}>
      <Icon name="play" /><span><strong>Демонстрация</strong><small>Разобрать пример из кейса</small></span>
    </button>
  </aside>
}
