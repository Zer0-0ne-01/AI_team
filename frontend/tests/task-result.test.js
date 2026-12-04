import assert from 'node:assert/strict'
import { after, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

const server = await createServer({
  root: fileURLToPath(new URL('../', import.meta.url)),
  optimizeDeps: { noDiscovery: true, include: [] },
  server: { middlewareMode: true, hmr: false, watch: null },
})
after(() => server.close())
const { default: TaskResult } = await server.ssrLoadModule('/src/TaskResult.jsx')

function render(result, agents) {
  return renderToStaticMarkup(createElement(TaskResult, { result, agents }))
}

test('displays the final agent reports, file changes and outstanding review items', () => {
  const diff = [
    '--- /dev/null', '+++ b/new.py', '@@ -0,0 +1 @@', '+hello',
    '--- a/old.py', '+++ /dev/null', '@@ -1 +0,0 @@', '-old',
    '--- a/app.py', '+++ b/app.py', '@@ -1 +1 @@', '-before', '+after',
  ].join('\n')
  const html = render({
    status: 'completed_with_warnings',
    analysis: { task_summary: 'Analysis summary', implementation_plan: ['Implementation plan'] },
    development: { summary: 'Developer summary', changed_files: ['new.py', 'old.py', 'app.py'], diff },
    review: {
      status: 'changes_requested', summary: 'Reviewer summary',
      issues: [{ file: 'app.py', description: 'Boundary case', severity: 'major' }],
      required_changes: ['Add a regression test'],
    },
  })
  for (const phrase of ['Analysis summary', 'Implementation plan', 'Developer summary', 'Reviewer summary',
    'Boundary case', 'Add a regression test', 'Добавлен', 'Удалён', 'Изменён', 'diff-added', 'diff-removed']) {
    assert.ok(html.includes(phrase), phrase)
  }
})

test('renders only the chosen roles and keeps legacy summaries and paths visible', () => {
  const chosen = render({ analysis: { task_summary: 'Plan only' } }, ['analyst'])
  assert.match(chosen, /Plan only/)
  assert.doesNotMatch(chosen, /Developer|Reviewer|Diff/)
  const legacy = render({ report: 'Saved report', changed_files: ['notes.txt'], issues: ['Old remark'] })
  for (const phrase of ['Saved report', 'notes.txt', 'Old remark']) assert.ok(legacy.includes(phrase))
})

test('preserves long reports and highlights header-like content inside a diff hunk', () => {
  const summary = 'Часть отчёта. '.repeat(4000) + 'Конец отчёта.'
  const added = '+another line\n'.repeat(5000)
  const diff = '--- a/file.txt\n+++ b/file.txt\n@@ -1 +1,5001 @@\n--- before\n+++ after\n' + added
  const html = render({ development: { summary, changed_files: ['file.txt'], diff } }, ['developer'])
  assert.ok(html.includes(summary))
  assert.match(html, /class="diff-removed">--- before\n<\/span>/)
  assert.ok(html.includes('<span class="diff-added">+++ after\n' + added + '</span>'))
})
