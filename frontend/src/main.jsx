import React, { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './style.css'

const roles = [
  ['Data Analyst', 'Проверка качества данных'],
  ['Data Engineer', 'Подключение источников'],
  ['ML Engineer', 'Улучшение модели'],
]

function App() {
  const [task, setTask] = useState(null)
  const [step, setStep] = useState(0)
  const heading = useRef(null)

  useEffect(() => {
    if (!task) return
    heading.current.focus()
    const timer = setInterval(() => {
      setStep(current => Math.min(current + 1, 2))
    }, 2000)
    return () => clearInterval(timer)
  }, [task])

  function submit(event) {
    event.preventDefault()
    const form = event.currentTarget
    for (const field of [form.elements.title, form.elements.description]) {
      if (!field.value.trim()) {
        field.setCustomValidity('Заполните поле.')
        field.reportValidity()
        return
      }
    }
    setStep(0)
    setTask(Object.fromEntries(new FormData(form)))
  }

  return <>
    <header><span className="mark" aria-hidden="true">M</span> ML-команда</header>
    <main>
      <section>
        <h1 tabIndex="-1" ref={heading}>{task ? 'Выполнение задачи' : 'Новая задача'}</h1>
        {task ? <>
          <h2>{task.title}</h2><p className="description">{task.description}</p>
          {task.ticket && <p>Карточка трекера · {task.ticket}</p>}
          <p className="notice">Демонстрационный режим · локальная имитация выполнения</p>
          <ol aria-label="Этапы выполнения">
            {['Получение задачи', 'Распределение роли', roles[Number(task.role)][1]].map((label, index) =>
              <li key={label} aria-current={index === step ? 'step' : undefined}>
                <strong>{label}</strong>
                <small>{index < step ? 'Завершено' : index === step ? 'Выполняется' : 'Ожидает'}</small>
              </li>)}
          </ol>
          <p role="status">Исполнитель · {roles[Number(task.role)][0]}</p>
          <button onClick={() => setTask(null)}>К новой задаче</button>
        </> : <form onSubmit={submit} onInput={event => event.target.setCustomValidity('')}>
          <label>Название задачи<input name="title" required placeholder="Например, проверить качество выборки" /></label>
          <label>Описание<textarea name="description" rows="4" required placeholder="Какие данные нужно изучить и что требуется получить?" /></label>
          <label>Направление<select name="role">{roles.map(([role, label], index) =>
            <option key={role} value={index}>{label}</option>)}</select></label>
          <label>Карточка трекера (необязательно)<input name="ticket" placeholder="Например, DATA-42" /></label>
          <button>Запустить демо</button>
        </form>}
      </section>
      <aside><h2>Состав команды</h2>{roles.map(([role, label], index) =>
        <div className="member" key={role}><span aria-hidden="true">{['DA','DE','ML'][index]}</span><div><strong>{role}</strong><small>{label}</small></div></div>)}</aside>
    </main>
  </>
}

createRoot(document.getElementById('root')).render(<App />)
