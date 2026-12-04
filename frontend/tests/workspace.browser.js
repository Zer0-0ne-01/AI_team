import assert from 'node:assert/strict'
import { after, before, test } from 'node:test'
import { chromium } from 'playwright'
import { createServer } from 'vite'
import { demoResult, demoStages } from '../src/demo.js'
import { stageLabels } from '../src/workflow.js'

let server, browser, origin

before(async () => {
  server = await createServer({ server: { host: '127.0.0.1', port: 0 }, logLevel: 'error' })
  await server.listen()
  origin = server.resolvedUrls.local[0]
  browser = await chromium.launch({ channel: process.env.PLAYWRIGHT_CHANNEL })
})
after(async () => {
  if (browser?.isConnected()) {
    const session = await browser.newBrowserCDPSession()
    const closed = new Promise(resolve => browser.once('disconnected', resolve))
    await session.send('Browser.close')
    await closed
  }
  await server?.close()
})

async function openPage(t, viewport) {
  const page = await browser.newPage({ viewport })
  t.after(() => page.close())
  await page.route('https://api.github.com/repos/**/contents', route => route.fulfill({
    json: [{ name: 'tests', type: 'dir' }],
  }))
  await page.goto(origin)
  await page.locator('.agent-card').first().waitFor()
  return page
}

test('selects one, two or three agents, validates the repository and keeps advice independent', async t => {
  const page = await openPage(t, { width: 390, height: 844 })
  const roles = page.locator('.agent-card')
  for (const [index, count] of [[0, 2], [1, 1], [2, 0]]) {
    await roles.nth(index).click()
    assert.equal(await page.locator('.selection-count').innerText(), 'Выбрано ' + count + ' из 3')
  }
  await page.getByRole('button', { name: 'Запустить задачу' }).click()
  await page.getByText('Выберите хотя бы одного агента.').waitFor()
  await roles.nth(1).click()
  await page.getByRole('button', { name: 'Запустить задачу' }).click()
  await page.getByText('Опишите, что нужно сделать в репозитории.').waitFor()
  await page.getByRole('button', { name: 'Меню репозиториев' }).click()
  await page.getByRole('button', { name: 'Добавить репозиторий' }).click()
  await page.getByLabel('Ссылка на GitHub').fill('https://example.com/wrong')
  await page.getByRole('button', { name: 'Добавить', exact: true }).click()
  await page.locator('#repo-error').waitFor()
  await page.getByLabel('Ссылка на GitHub').fill('https://github.com/example/project.git')
  await page.getByRole('button', { name: 'Добавить', exact: true }).click()
  await page.locator('.advice-observation').filter({ hasText: 'В корне example/project' }).waitFor()
  assert.equal(await page.locator('#prompt').inputValue(), '')
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
  await page.reload()
  await page.getByRole('link', { name: 'GitHub', exact: true }).waitFor()
  assert.equal(await page.locator('.repo-link').getAttribute('href'), 'https://github.com/example/project')
})

test('creates a live task, retries network and report errors, restores it after reload', async t => {
  const page = await openPage(t, { width: 1024, height: 768 })
  let posted, polls = 0, reports = 0
  await page.route('**/api/tasks', route => {
    posted = route.request().postDataJSON()
    return route.fulfill({ status: 202, json: { task_id: 'task-43', status: 'created' } })
  })
  await page.route('**/api/tasks/task-43', route => ++polls === 1 ? route.abort()
    : route.fulfill({ json: { status: 'completed_with_warnings', agents: ['developer', 'reviewer'] } }))
  await page.route('**/api/tasks/task-43/result', route => ++reports === 1
    ? route.fulfill({ status: 409, json: { error: { code: 'result_not_ready' } } })
    : route.fulfill({ json: { ...demoResult, status: 'completed_with_warnings', analysis: null,
      development: { summary: 'Начало. '.repeat(4000) + 'Конец отчёта.', changed_files: ['stats.py'],
        diff: '--- a/stats.py\n+++ b/stats.py\n@@ -1 +1,5000 @@\n-old\n' + '+new line\n'.repeat(5000) },
      review: { status: 'changes_requested', summary: 'Нужны тесты', issues: ['Пустой список'] } } }))
  await page.getByRole('button', { name: /^Analyst/ }).click()
  await page.locator('#prompt').fill('Проверь среднее значение')
  await page.getByRole('button', { name: 'Запустить задачу' }).click()
  await page.getByRole('button', { name: 'Обновить статус' }).click()
  await page.getByRole('button', { name: 'Загрузить отчёт ещё раз' }).click()
  await page.getByText('Нерешённые замечания').waitFor()
  assert.deepEqual(posted.agents, ['developer', 'reviewer'])
  assert.equal(posted.prompt, 'Проверь среднее значение')
  assert.equal(await page.locator('.result pre .diff-added').count(), 1)
  assert.equal(await page.locator('.result pre').evaluate(el => el.scrollHeight > el.clientHeight), true)
  assert.equal(await page.locator('.description').first().innerText().then(text => text.endsWith('Конец отчёта.')), true)
  await page.reload()
  await page.getByText('Нерешённые замечания').waitFor()
  await page.getByRole('button', { name: 'К новой задаче' }).click()
  await page.getByRole('heading', { name: 'Работа с репозиторием' }).waitFor()
})

test('shows every demo stage and the final report', async t => {
  const page = await openPage(t, { width: 1280, height: 800 })
  await page.clock.install()
  await page.getByRole('button', { name: /Демонстрация/ }).click()
  for (const [index, status] of demoStages.entries()) {
    if (index) await page.clock.runFor(1100)
    assert.equal(await page.locator('.progress-card strong').innerText(), stageLabels[status])
  }
  await page.getByRole('heading', { name: 'Отчёт', exact: true }).waitFor()
  assert.equal(await page.locator('.result .diff-added').count() > 0, true)
})

test('keeps completed reports after a later agent fails', async t => {
  const page = await openPage(t, { width: 768, height: 1024 })
  await page.route('**/api/tasks', route => route.fulfill({ json: { task_id: 'failed-1', status: 'created' } }))
  await page.route('**/api/tasks/failed-1', route => route.fulfill({ json: {
    status: 'failed', error: { code: 'agent_provider_failed', details: { stage: 'developer' } },
  } }))
  await page.route('**/api/tasks/failed-1/result', route => route.fulfill({ json: {
    status: 'failed', analysis: demoResult.analysis, agent_runs: [{ agent: 'analyst' }],
  } }))
  await page.locator('#prompt').fill('Изучи модуль статистики')
  await page.getByRole('button', { name: 'Запустить задачу' }).click()
  await page.getByRole('heading', { name: 'План реализации' }).waitFor()
  assert.deepEqual(await page.locator('.stage-state').allTextContents(), ['Готово', 'Ошибка', 'Остановлен'])
  assert.match(await page.getByRole('alert').innerText(), /Сервис модели недоступен/)
})
