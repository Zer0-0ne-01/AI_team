import assert from 'node:assert/strict'
import test from 'node:test'
import { getRepositoryAdvice, repositoryPath } from '../src/repositoryAdvice.js'

test('accepts only links to a GitHub repository root', () => {
  assert.equal(repositoryPath(' https://github.com/pallets/flask.git/ '), 'pallets/flask')
  for (const url of ['', 'https://github.com/pallets/..', 'https://github.com/pallets/flask/issues',
    'https://github.com.other.test/pallets/flask', 'https://github.com/pallets/flask?token=abc']) {
    assert.equal(repositoryPath(url), '')
  }
})

test('grounds advice in the root listing from GitHub', async t => {
  const url = 'https://github.com/pallets/flask/tree/main/tests'
  const request = t.mock.method(globalThis, 'fetch', async () => Response.json([
    { type: 'dir', name: 'tests', html_url: url },
  ]))
  const advice = await getRepositoryAdvice('pallets/flask')
  assert.equal(request.mock.calls[0].arguments[0], 'https://api.github.com/repos/pallets/flask/contents')
  assert.equal(advice.source, url)
  assert.match(advice.observation, /tests\//)
  assert.equal(advice.state, 'ready')
})

test('distinguishes a missing or private repository from a rate limit', async t => {
  const request = t.mock.method(globalThis, 'fetch', async () => new Response(null, { status: 404 }))
  const missing = await getRepositoryAdvice('owner/repo')
  assert.equal(missing.state, 'unavailable')
  assert.match(missing.observation, /публичн/)

  request.mock.mockImplementation(async () => new Response(null, {
    status: 403,
    headers: { 'x-ratelimit-remaining': '0' },
  }))
  const limited = await getRepositoryAdvice('owner/repo')
  assert.equal(limited.state, 'unavailable')
  assert.match(limited.observation, /лимит/i)
  assert.equal(limited.source, undefined)
})
