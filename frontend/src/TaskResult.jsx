import React from 'react'

export default function TaskResult({ result }) {
  const report = result.report ?? result.summary
  const files = result.changed_files ?? []
  const issues = result.issues ?? result.review?.issues ?? []

  return (
    <div className="result">
      <h2>Отчёт</h2>
      <p className="description">{typeof report === 'string' ? report : report?.summary ?? 'Отчёт отсутствует.'}</p>
      <h3>Изменённые файлы</h3>
      {files.length ? <ul>{files.map((file, index) => (
        <li key={index}><code>{typeof file === 'string' ? file : file.path}</code></li>
      ))}</ul> : <p>Изменённых файлов нет.</p>}
      <h3>Diff</h3>
      {result.diff ? <pre tabIndex={0} aria-label="Изменения в коде">{result.diff}</pre> : <p>Diff отсутствует.</p>}
      <h3>Замечания ревьюера</h3>
      {issues.length ? <ul>{issues.map((issue, index) => (
        <li key={index}>
          {typeof issue === 'string' ? issue : (
            <>{issue.file && <><code>{issue.file}</code>{' — '}</>}{issue.description}{issue.severity && ` (${issue.severity})`}</>
          )}
        </li>
      ))}</ul> : <p>Замечаний нет.</p>}
    </div>
  )
}
