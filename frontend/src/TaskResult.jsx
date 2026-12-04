import React from 'react'

const verdicts = {
  approved: 'Одобрено',
  changes_requested: 'Нужны исправления',
  rejected: 'Отклонено',
}
const changeLabels = { added: 'Добавлен', modified: 'Изменён', deleted: 'Удалён' }
const severityLabels = { critical: 'Критическое', major: 'Существенное', minor: 'Незначительное' }

function readDiff(diff) {
  const lines = diff.split('\n')
  const files = new Map()
  const blocks = []
  let oldLines = 0
  let newLines = 0
  for (let index = 0; index < lines.length; index++) {
    const line = lines[index]
    let style = ''
    const hunk = /^@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@/.exec(line)
    if (hunk) {
      oldLines = Number(hunk[1] ?? 1)
      newLines = Number(hunk[2] ?? 1)
      style = 'diff-hunk'
    } else if (oldLines > 0 || newLines > 0) {
      if (line.startsWith('+')) { style = 'diff-added'; newLines-- }
      if (line.startsWith('-')) { style = 'diff-removed'; oldLines-- }
      if (line.startsWith(' ')) { oldLines--; newLines-- }
    } else if (line.startsWith('--- ') && lines[index + 1]?.startsWith('+++ ')) {
      const before = line.slice(4).split('\t')[0].trimEnd()
      const after = lines[index + 1].slice(4).split('\t')[0].trimEnd()
      const path = (after === '/dev/null' ? before : after).replace(/^[ab]\//, '')
      files.set(path, before === '/dev/null' ? 'added' : after === '/dev/null' ? 'deleted' : 'modified')
    }
    const text = index < lines.length - 1 ? line + '\n' : line
    const last = blocks.at(-1)
    if (last && last.style === style) last.text += text
    else blocks.push({ style, text })
  }
  return { files, blocks }
}

function ReportList({ title, items, ordered = false }) {
  if (!items?.length) return null
  const List = ordered ? 'ol' : 'ul'
  return (
    <>
      <h4>{title}</h4>
      <List>{items.map((item, index) => <li key={index}>{item}</li>)}</List>
    </>
  )
}

function Changes({ files, diff }) {
  const parsed = readDiff(diff)
  const changedFiles = files.length ? files : [...parsed.files.keys()]
  return (
    <>
      <h4>Изменённые файлы</h4>
      {changedFiles.length ? <ul>{changedFiles.map(file => {
        const path = typeof file === 'string' ? file : file.path
        const label = changeLabels[parsed.files.get(path) ?? file.status]
        return <li key={path}><code>{path}</code>{label && ` — ${label}`}</li>
      })}</ul> : <p>Изменённых файлов нет.</p>}
      <h4>Diff</h4>
      {diff ? <pre tabIndex={0} aria-label="Изменения в коде"><code>{parsed.blocks.map((block, index) => (
        <span key={index} className={block.style || undefined}>{block.text}</span>
      ))}</code></pre> : <p>Diff отсутствует.</p>}
    </>
  )
}

export default function TaskResult({ result, agents = ['analyst', 'developer', 'reviewer'] }) {
  const { analysis, development, review } = result
  const report = result.report ?? result.summary
  const summary = typeof report === 'string' ? report : report?.summary
  const issues = review?.issues ?? result.issues ?? []
  const files = development?.changed_files ?? result.changed_files
  const diff = development?.diff ?? result.diff
  const hasChanges = development != null || files != null || diff != null
  const hasReview = review != null || result.issues != null
  const outstanding = review?.status === 'changes_requested' || review?.status === 'rejected' || result.status === 'completed_with_warnings'

  return (
    <div className="result">
      <h2>Отчёт</h2>
      {summary && <p className="description">{summary}</p>}
      {agents.includes('analyst') && (
        <section>
          <h3>Analyst</h3>
          <p className="description">{analysis?.task_summary ?? 'Отчёт аналитика недоступен.'}</p>
          {analysis?.repository_summary && <p className="description">{analysis.repository_summary}</p>}
          <ReportList title="План реализации" items={analysis?.implementation_plan} ordered />
          <ReportList title="Критерии приёмки" items={analysis?.acceptance_criteria} />
          {analysis?.relevant_files?.length > 0 && <details><summary>Файлы для задачи</summary>
            <ul>{analysis.relevant_files.map(file => <li key={file.path}><code>{file.path}</code> — {file.reason}</li>)}</ul>
          </details>}
          <ReportList title="Риски" items={analysis?.risks} />
        </section>
      )}
      {agents.includes('developer') && (
        <section>
          <h3>Developer</h3>
          <p className="description">{development?.summary ?? 'Описание реализации недоступно.'}</p>
          <ReportList title="Примечания" items={development?.notes} />
          {hasChanges && <Changes files={files ?? []} diff={diff ?? ''} />}
        </section>
      )}
      {agents.includes('reviewer') && (
        <section>
          <h3>Reviewer</h3>
          {review?.status && <p><strong>Вердикт</strong> — {verdicts[review.status] ?? review.status}</p>}
          {review?.summary && <p className="description">{review.summary}</p>}
          {hasReview ? <>
            <h4>{outstanding ? 'Нерешённые замечания' : 'Замечания ревьюера'}</h4>
            {issues.length ? <ul>{issues.map((issue, index) => (
              <li key={index}>
                {typeof issue === 'string' ? issue : <>
                  {issue.file && <><code>{issue.file}</code>{' — '}</>}
                  {issue.description}
                  {issue.severity && ` (${severityLabels[issue.severity] ?? issue.severity})`}
                </>}
              </li>
            ))}</ul> : <p>Замечаний нет.</p>}
            <ReportList title="Требуемые исправления" items={review?.required_changes} />
          </> : <p>Отчёт ревьюера недоступен.</p>}
        </section>
      )}
    </div>
  )
}
