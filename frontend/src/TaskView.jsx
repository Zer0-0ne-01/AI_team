import React, { useEffect, useRef, useState } from 'react'
import { errorMessage, getResult, getTask } from './api.js'
import { demoResult, demoStages } from './demo.js'
import { agents, agentState, isTerminal, stageLabels } from './workflow.js'
import TaskResult from './TaskResult.jsx'

export default function TaskView({ task, onNew }) {
  const [snapshot, setSnapshot] = useState({ status: task.status ?? 'created' })
  const [result, setResult] = useState(null)
  const [failure, setFailure] = useState(null)
  const [attempt, setAttempt] = useState(0)
  const heading = useRef(null)
  const terminal = isTerminal(snapshot.status)
  const failed = snapshot.status === 'failed'
  const members = snapshot.agents ?? task.agents

  useEffect(() => { heading.current.focus() }, [task.id, terminal])
  useEffect(() => {
    if (task.demo) {
      let step = 0
      const interval = setInterval(() => {
        step++
        setSnapshot({ status: demoStages[step] })
        if (step === demoStages.length - 1) {
          setResult(demoResult)
          clearInterval(interval)
        }
      }, 1100)
      return () => clearInterval(interval)
    }

    const controller = new AbortController()
    const { signal } = controller
    let timer
    async function poll() {
      let loadingResult = false
      try {
        const current = await getTask(task.id, signal)
        if (signal.aborted) return
        if (!(current.status in stageLabels)) throw new Error('Сервер вернул неизвестный этап задачи.')
        setSnapshot(current)
        if (isTerminal(current.status)) {
          loadingResult = true
          const output = await getResult(task.id, signal)
          if (!signal.aborted) setResult(output)
        } else {
          timer = setTimeout(poll, 1200)
        }
      } catch (error) {
        if (!signal.aborted) setFailure({ loadingResult, message: error.message })
      }
    }
    poll()
    return () => { controller.abort(); clearTimeout(timer) }
  }, [task.id, task.demo, attempt])

  return <>
    <div className="intro">
      <span className="eyebrow">{task.demo ? 'Демонстрация · учебный пример' : 'Задача репозитория'}</span>
      <h1 tabIndex="-1" ref={heading}>{failed ? 'Задача прервана' : terminal ? 'Результат задачи' : 'Выполнение задачи'}</h1>
      {task.demo && <p className="intro-copy">Запись примера с функцией среднего значения. Этапы и отчёты подготовлены заранее.</p>}
    </div>
    <section className="task-panel" aria-label="Ход задачи">
      <h2>Исходный запрос</h2>
      <p className="task-request">{task.prompt}</p>
      <div className="progress-card">
        <strong role="status">{stageLabels[snapshot.status]}</strong>
        <small>Задача {task.id}</small>
        {!terminal && !failure && <progress aria-label="Выполнение задачи" />}
      </div>
      <ul className="stage-list" aria-label="Состояния агентов">{agents.map(agent => {
        const state = agentState(agent.id, members, snapshot, result)
        return <li key={agent.id} className="stage-row" data-state={state}>
          <strong>{agent.name}</strong><span className="stage-state">{state}</span>
        </li>
      })}</ul>
      {failed && <p className="error" role="alert">{snapshot.error_message ?? errorMessage(snapshot.error)}</p>}
      {failure && <div role="alert">
        <p className="error">{failure.loadingResult && 'Отчёт недоступен. '}{failure.message}</p>
        <button className="secondary" onClick={() => { setFailure(null); setAttempt(value => value + 1) }}>
          {failure.loadingResult ? 'Загрузить отчёт ещё раз' : 'Обновить статус'}
        </button>
      </div>}
      {terminal && !result && !failure && <p role="status">Загружаем отчёт…</p>}
      {result && <TaskResult result={result} agents={members} />}
      <button className="secondary" onClick={onNew}>К новой задаче</button>
    </section>
  </>
}
