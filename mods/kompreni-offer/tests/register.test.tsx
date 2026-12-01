import { expect, test } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'
import type { On } from 'claude-code'

import { buildPrompt, buildWalkthroughPrompt, optionsFor, parseArgs } from '../hooks/register'

const turn = (agentId?: string) => ({
  reason: 'answer' as const,
  answer: 'Done.',
  durationMs: 1000,
  isAborted: false,
  turnId: 't1',
  ...(agentId === undefined ? {} : { agentId }),
})

// An in-memory $.store, standing for the engine's.
const memoryStore = (on: On) => {
  const store = new Map<string, unknown>()
  on('store.get', (_, e) => ({ value: store.get(e.key) }))
  on('store.set', (_, e) => {
    store.set(e.key, e.value)
    return { value: undefined }
  })
  return store
}

const typed = (text: string) => ({ text, wait: false, origin: { kind: 'composer' as const } })

const command = (name: string) => ({ name, description: '', source: 'plugin' as const })

const BAND = {
  plugin: 'kompreni-offer',
  component: 'AbovePrompt',
  props: {
    hasSurvey: false,
    isCollapsed: false,
    isWorking: false,
    maxRows: 3,
    bodyColumns: 100,
    scroll: { offset: 0, bodyRows: 3 },
    view: {},
  },
} as const

test('builds the prompt from settings', async () => {
  expect(buildPrompt('kompreni:explain', 'auto', 'auto')).toBe('/kompreni:explain')
  expect(buildPrompt('kompreni-explain', 'deep', 'new-to-language')).toBe(
    '/kompreni-explain depth=deep level=new-to-language',
  )
  expect(buildPrompt('kompreni:explain', 'auto', 'fluent in R, new to Python')).toBe(
    '/kompreni:explain level="fluent in R, new to Python"',
  )
  expect(buildPrompt('kompreni:explain', 'brief', 'auto', 'all')).toBe('/kompreni:explain scope=all depth=brief')
  expect(buildPrompt('kompreni:explain', 'auto', 'auto', 'new')).toBe('/kompreni:explain')
})

test('parses settings arguments', async () => {
  expect(parseArgs('off depth=brief level="knows R, new to Python" command=/kompreni-explain')).toEqual({
    enabled: 'off',
    depth: 'brief',
    level: 'knows R, new to Python',
    command: '/kompreni-explain',
  })
})

test('show=changes: no band before any edit, a band after a turn that edited a file', async ($, on) => {
  memoryStore(on).set('show', 'changes')
  on('tool.call', () => ({ result: {} }))
  on('turn.complete', (_, e) => ({ text: e.answer }))
  on('prompt.submit', (_, e) => ({ text: e.text }))

  const before = await $.ui.mount({ ...BAND, surface: 'vscode' })
  expect(await before.find({ key: 'explain' })).toBeUndefined()
  await before.unmount()

  await $.prompt.submit(typed('fix the bug'))
  await $.tool.call({ tool: 'Edit', file_path: '/repo/a.py', old_string: 'a', new_string: 'b' })
  await $.turn.complete(turn())

  for (const surface of ['terminal', 'vscode', 'desktop'] as const) {
    const ui = await $.ui.mount({ ...BAND, surface })
    expect((await ui.find({ type: 'Text', text: /Kompreni/ }))?.text).toBe('Kompreni: 1 file changed in this conversation.')
    expect(await ui.find({ key: 'explain' })).toBeDefined()
    await ui.unmount()
  }
})

test('show=changes: a turn with no edits, or a subagent turn, offers nothing', async ($, on) => {
  memoryStore(on).set('show', 'changes')
  on('tool.call', () => ({ result: {} }))
  on('turn.complete', (_, e) => ({ text: e.answer }))
  on('prompt.submit', (_, e) => ({ text: e.text }))

  await $.prompt.submit(typed('what does this do?'))
  await $.tool.call({ tool: 'Read', file_path: '/repo/a.py' })
  await $.turn.complete(turn())
  await $.tool.call({ tool: 'Write', file_path: '/repo/b.py', content: 'x' })
  await $.turn.complete(turn('sub-1'))

  const ui = await $.ui.mount({ ...BAND, surface: 'vscode' })
  expect(await ui.find({ key: 'explain' })).toBeUndefined()
  await ui.unmount()
})

test('Explain fills the prompt with the installed command and the chosen settings', async ($, on) => {
  const filled: string[] = []
  memoryStore(on)
  on('tool.call', () => ({ result: {} }))
  on('turn.complete', (_, e) => ({ text: e.answer }))
  on('prompt.submit', (_, e) => ({ text: e.text }))
  on('command.list', () => ({
    value: [command('compact'), command('kompreni-explain')],
  }))
  on('prompt.read', () => ({ value: { text: '', cursor: 0 } }))
  on('prompt.fill', (_, e) => {
    filled.push(e.text)
    return { isFilled: true, text: e.text, cursor: e.text.length }
  })

  await $.prompt.submit(typed('add a feature'))
  await $.tool.call({ tool: 'Write', file_path: '/repo/new.py', content: 'x' })
  await $.turn.complete(turn())

  const ui = await $.ui.mount({ ...BAND, surface: 'vscode' })
  await ui.select({ key: 'level', value: 'new-to-language' })
  await ui.select({ key: 'depth', value: 'deep' })
  await ui.press({ key: 'explain' })
  expect(filled).toEqual(['/kompreni-explain depth=deep level=new-to-language'])
  expect(await ui.find({ key: 'explain' })).toBeUndefined()
  await ui.unmount()
})

test('a draft in the prompt box is never overwritten', async ($, on) => {
  const filled: string[] = []
  memoryStore(on)
  on('tool.call', () => ({ result: {} }))
  on('turn.complete', (_, e) => ({ text: e.answer }))
  on('prompt.submit', (_, e) => ({ text: e.text }))
  on('command.list', () => ({ value: [command('kompreni:explain')] }))
  on('prompt.read', () => ({ value: { text: 'half-typed question', cursor: 5 } }))
  on('prompt.fill', (_, e) => {
    filled.push(e.text)
    return { isFilled: true, text: e.text, cursor: 0 }
  })

  await $.prompt.submit(typed('change it'))
  await $.tool.call({ tool: 'Edit', file_path: '/repo/a.py', old_string: 'a', new_string: 'b' })
  await $.turn.complete(turn())

  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  await ui.press({ key: 'explain' })
  expect(filled).toEqual([])
  expect(await ui.find({ key: 'explain' })).toBeDefined()
  await ui.unmount()
})

// Shared setup for the accumulation tests: the engine stubs, and helpers for a turn.
const setUp = ($: Engine, on: On) => {
  const store = memoryStore(on)
  on('tool.call', () => ({ result: {} }))
  on('turn.complete', (_, e) => ({ text: e.answer }))
  on('prompt.submit', (_, e) => ({ text: e.text }))
  const editTurn = async (path: string) => {
    await $.prompt.submit(typed('change something'))
    await $.tool.call({ tool: 'Edit', file_path: path, old_string: 'a', new_string: 'b' })
    await $.turn.complete(turn())
  }
  const rowText = async (isWorking = false) => {
    const ui = await $.ui.mount({ ...BAND, props: { ...BAND.props, isWorking }, surface: 'vscode' })
    const found = (await ui.find({ type: 'Text', text: /Kompreni/ }))?.text
    await ui.unmount()
    return found
  }
  return { editTurn, rowText, store }
}

test('edits accumulate across turns until an explanation runs', async ($, on) => {
  const { editTurn, rowText } = setUp($, on)
  await editTurn('/repo/a.py')
  await editTurn('/repo/b.py')
  await editTurn('/repo/a.py')
  expect(await rowText()).toBe('Kompreni: 2 files changed in this conversation.')
})

test('show=changes: a turn with no edits hides the row but keeps the count', async ($, on) => {
  const { editTurn, rowText, store } = setUp($, on)
  store.set('show', 'changes')
  await editTurn('/repo/a.py')
  await $.prompt.submit(typed('just a question'))
  await $.turn.complete(turn())
  expect(await rowText()).toBeUndefined()
  await editTurn('/repo/b.py')
  expect(await rowText()).toBe('Kompreni: 2 files changed in this conversation.')
})

test('a typed explain command resets the count', async ($, on) => {
  const { editTurn, rowText } = setUp($, on)
  await editTurn('/repo/a.py')
  await $.prompt.submit({ ...typed('/kompreni:explain depth=brief'), command: { name: 'kompreni:explain', args: 'depth=brief' } })
  await $.turn.complete(turn())
  await editTurn('/repo/b.py')
  expect(await rowText()).toBe('Kompreni: 1 file changed since the last explanation.')
})

test('Claude invoking the skill resets the count', async ($, on) => {
  const { editTurn, rowText } = setUp($, on)
  await editTurn('/repo/a.py')
  await $.prompt.submit(typed('explain what you changed'))
  await $.tool.call({ tool: 'Skill', skill: 'kompreni-explain', args: '' })
  await $.turn.complete(turn())
  await editTurn('/repo/b.py')
  expect(await rowText()).toBe('Kompreni: 1 file changed since the last explanation.')
})

test('a history-mode explanation does not reset the count', async ($, on) => {
  const { editTurn, rowText } = setUp($, on)
  await editTurn('/repo/a.py')
  await $.prompt.submit({ ...typed('/kompreni:explain branch=main'), command: { name: 'kompreni:explain', args: 'branch=main' } })
  await $.tool.call({ tool: 'Skill', skill: 'kompreni:explain', args: 'commit=abc123' })
  await $.turn.complete(turn())
  await editTurn('/repo/b.py')
  expect(await rowText()).toBe('Kompreni: 2 files changed in this conversation.')
})

test('filling the command without running it keeps the count', async ($, on) => {
  const { editTurn, rowText } = setUp($, on)
  on('command.list', () => ({ value: [command('kompreni:explain')] }))
  on('prompt.read', () => ({ value: { text: '', cursor: 0 } }))
  on('prompt.fill', (_, e) => ({ isFilled: true, text: e.text, cursor: e.text.length }))
  await editTurn('/repo/a.py')
  const ui = await $.ui.mount({ ...BAND, surface: 'vscode' })
  await ui.press({ key: 'explain' })
  await ui.unmount()
  expect(await rowText()).toBeUndefined()
  await editTurn('/repo/b.py')
  expect(await rowText()).toBe('Kompreni: 2 files changed in this conversation.')
})

test('the scope toggle is hidden until an explanation has run', async ($, on) => {
  const { editTurn } = setUp($, on)
  await editTurn('/repo/a.py')
  const ui = await $.ui.mount({ ...BAND, surface: 'vscode' })
  expect(await ui.find({ key: 'scope' })).toBeUndefined()
  await ui.unmount()
})

test('choosing the whole conversation changes the count and the command', async ($, on) => {
  const { editTurn, rowText } = setUp($, on)
  const filled: string[] = []
  on('command.list', () => ({ value: [command('kompreni:explain')] }))
  on('prompt.read', () => ({ value: { text: '', cursor: 0 } }))
  on('prompt.fill', (_, e) => {
    filled.push(e.text)
    return { isFilled: true, text: e.text, cursor: e.text.length }
  })

  await editTurn('/repo/a.py')
  await editTurn('/repo/b.py')
  await $.prompt.submit({ ...typed('/kompreni:explain'), command: { name: 'kompreni:explain', args: '' } })
  await $.turn.complete(turn())
  await editTurn('/repo/c.py')
  expect(await rowText()).toBe('Kompreni: 1 file changed since the last explanation.')

  const ui = await $.ui.mount({ ...BAND, surface: 'vscode' })
  await ui.select({ key: 'scope', value: 'all' })
  await ui.unmount()
  expect(await rowText()).toBe('Kompreni: 3 files changed in this conversation.')

  const again = await $.ui.mount({ ...BAND, surface: 'terminal' })
  await again.press({ key: 'explain' })
  await again.unmount()
  expect(filled).toEqual(['/kompreni:explain scope=all'])
})

test("'auto' options say what they mean; other options show their value", async () => {
  expect(optionsFor('depth', ['auto', 'brief'])).toEqual([
    { value: 'auto', label: 'auto (picked from the size of the change)' },
    { value: 'brief' },
  ])
  expect(optionsFor('level', ['auto'])[0]?.label).toBe('auto (intermediate, unless this chat, CLAUDE.md or memory says otherwise)')
})

test('show=always (the default): the row shows before any edit, but not while Claude works', async ($, on) => {
  const { editTurn, rowText } = setUp($, on)
  expect(await rowText()).toBe('Kompreni: no file edits seen in this conversation.')
  expect(await rowText(true)).toBeUndefined()
  const compact = await $.ui.mount({ ...BAND, surface: 'vscode' })
  expect(await compact.find({ key: 'explain' })).toBeDefined()
  expect(await compact.find({ key: 'depth' })).toBeUndefined()
  await compact.unmount()
  await editTurn('/repo/a.py')
  await $.prompt.submit(typed('just a question'))
  await $.turn.complete(turn())
  expect(await rowText()).toBe('Kompreni: 1 file changed in this conversation.')
  const full = await $.ui.mount({ ...BAND, surface: 'vscode' })
  expect(await full.find({ key: 'depth' })).toBeDefined()
  await full.unmount()
})

test('show=always: with nothing new since an explanation, Explain fills the remembered settings', async ($, on) => {
  const { editTurn, rowText, store } = setUp($, on)
  const filled: string[] = []
  on('command.list', () => ({ value: [command('kompreni:explain')] }))
  on('prompt.read', () => ({ value: { text: '', cursor: 0 } }))
  on('prompt.fill', (_, e) => {
    filled.push(e.text)
    return { isFilled: true, text: e.text, cursor: e.text.length }
  })
  store.set('depth', 'brief')
  await editTurn('/repo/a.py')
  await $.prompt.submit({ ...typed('/kompreni:explain'), command: { name: 'kompreni:explain', args: '' } })
  await $.turn.complete(turn())
  expect(await rowText()).toBe('Kompreni: no file edits seen since the last explanation.')
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await ui.find({ key: 'scope' })).toBeUndefined()
  await ui.press({ key: 'explain' })
  await ui.unmount()
  expect(filled).toEqual(['/kompreni:explain depth=brief'])
})

test('show=always: "Whole conversation" on the one-line row opens the full row with that scope', async ($, on) => {
  const { editTurn, rowText } = setUp($, on)
  const before = await $.ui.mount({ ...BAND, surface: 'vscode' })
  expect(await before.find({ key: 'scope-all' })).toBeUndefined()
  await before.unmount()
  await editTurn('/repo/a.py')
  await $.prompt.submit({ ...typed('/kompreni:explain'), command: { name: 'kompreni:explain', args: '' } })
  await $.turn.complete(turn())
  const ui = await $.ui.mount({ ...BAND, surface: 'vscode' })
  await ui.press({ key: 'scope-all' })
  await ui.unmount()
  expect(await rowText()).toBe('Kompreni: 1 file changed in this conversation.')
  const full = await $.ui.mount({ ...BAND, surface: 'vscode' })
  expect(await full.find({ key: 'scope' })).toBeDefined()
  await full.unmount()
})

test('show=always: Dismiss hides the row until the next turn finishes, edits or not', async ($, on) => {
  const { rowText } = setUp($, on)
  const ui = await $.ui.mount({ ...BAND, surface: 'vscode' })
  await ui.press({ key: 'dismiss' })
  await ui.unmount()
  expect(await rowText()).toBeUndefined()
  await $.prompt.submit(typed('just a question'))
  await $.turn.complete(turn('sub-1'))
  expect(await rowText()).toBeUndefined()
  await $.turn.complete(turn())
  expect(await rowText()).toBe('Kompreni: no file edits seen in this conversation.')
})

test('off hides the row whichever show setting is chosen', async ($, on) => {
  const { rowText, store } = setUp($, on)
  store.set('enabled', 'off')
  expect(await rowText()).toBeUndefined()
})

// Walkthrough and Code tour buttons.

test('builds the walkthrough prompt: standard and deep only, no scope, code=all for a tour', async () => {
  expect(buildWalkthroughPrompt('kompreni:walkthrough', 'auto', 'auto')).toBe('/kompreni:walkthrough')
  expect(buildWalkthroughPrompt('kompreni:walkthrough', 'brief', 'auto')).toBe('/kompreni:walkthrough')
  expect(buildWalkthroughPrompt('kompreni:walkthrough', 'deep', 'new-to-language')).toBe(
    '/kompreni:walkthrough depth=deep level=new-to-language',
  )
  expect(buildWalkthroughPrompt('kompreni-walkthrough', 'standard', 'knows R, new to Python', 'all')).toBe(
    '/kompreni-walkthrough code=all depth=standard level="knows R, new to Python"',
  )
})

// Stubs for the button tests: the installed commands, an empty or drafted prompt box, and what was filled.
const withCommands = (on: On, names: string[], draft = '') => {
  const filled: string[] = []
  on('command.list', () => ({ value: names.map(command) }))
  on('prompt.read', () => ({ value: { text: draft, cursor: 0 } }))
  on('prompt.fill', (_, e) => {
    filled.push(e.text)
    return { isFilled: true, text: e.text, cursor: e.text.length }
  })
  return filled
}

test('Walkthrough and Code tour fill the walkthrough command with the chosen settings', async ($, on) => {
  const { editTurn, store } = setUp($, on)
  const filled = withCommands(on, ['kompreni:explain', 'kompreni:walkthrough'])
  store.set('depth', 'deep')
  store.set('level', 'new-to-language')
  await editTurn('/repo/a.py')
  await $.prompt.submit({ ...typed('/kompreni:explain'), command: { name: 'kompreni:explain', args: '' } })
  await $.turn.complete(turn())
  await editTurn('/repo/b.py')

  const ui = await $.ui.mount({ ...BAND, surface: 'vscode' })
  await ui.select({ key: 'scope', value: 'all' })
  await ui.press({ key: 'walkthrough' })
  await ui.unmount()
  await $.turn.complete(turn()) // filling hid the row until the next turn
  const again = await $.ui.mount({ ...BAND, surface: 'terminal' })
  await again.press({ key: 'code-tour' })
  await again.unmount()
  expect(filled).toEqual([
    '/kompreni:walkthrough depth=deep level=new-to-language',
    '/kompreni:walkthrough code=all depth=deep level=new-to-language',
  ])
})

test('no walkthrough buttons without the walkthrough skill', async ($, on) => {
  const { rowText } = setUp($, on)
  withCommands(on, ['kompreni:explain'])
  expect(await rowText()).toBe('Kompreni: no file edits seen in this conversation.')
  const without = await $.ui.mount({ ...BAND, surface: 'vscode' })
  expect(await without.find({ key: 'explain' })).toBeDefined()
  expect(await without.find({ key: 'walkthrough' })).toBeUndefined()
  expect(await without.find({ key: 'code-tour' })).toBeUndefined()
  await without.unmount()
})

test('the walkthrough buttons show on the one-line row when the skill is installed', async ($, on) => {
  setUp($, on)
  withCommands(on, ['kompreni:explain', 'kompreni-walkthrough'])
  const ui = await $.ui.mount({ ...BAND, surface: 'vscode' })
  expect(await ui.find({ key: 'walkthrough' })).toBeDefined()
  expect(await ui.find({ key: 'code-tour' })).toBeDefined()
  await ui.unmount()
})

test('Walkthrough never overwrites a draft', async ($, on) => {
  const { editTurn } = setUp($, on)
  const filled = withCommands(on, ['kompreni:walkthrough'], 'half-typed')
  await editTurn('/repo/a.py')
  const ui = await $.ui.mount({ ...BAND, surface: 'vscode' })
  await ui.press({ key: 'walkthrough' })
  expect(filled).toEqual([])
  expect(await ui.find({ key: 'walkthrough' })).toBeDefined()
  await ui.unmount()
})

test('a session-mode walkthrough resets the count, typed or invoked; a history-mode one does not', async ($, on) => {
  const { editTurn, rowText } = setUp($, on)
  await editTurn('/repo/a.py')
  await $.prompt.submit({ ...typed('/kompreni:walkthrough'), command: { name: 'kompreni:walkthrough', args: '' } })
  await $.turn.complete(turn())
  await editTurn('/repo/b.py')
  expect(await rowText()).toBe('Kompreni: 1 file changed since the last explanation.')

  await $.prompt.submit(typed('write that up'))
  await $.tool.call({ tool: 'Skill', skill: 'kompreni:walkthrough', args: 'code=all' })
  await $.turn.complete(turn())
  await editTurn('/repo/c.py')
  expect(await rowText()).toBe('Kompreni: 1 file changed since the last explanation.')

  await $.prompt.submit(typed('document that commit'))
  await $.tool.call({ tool: 'Skill', skill: 'kompreni:walkthrough', args: 'commit=abc123' })
  await $.turn.complete(turn())
  await editTurn('/repo/d.py')
  expect(await rowText()).toBe('Kompreni: 2 files changed since the last explanation.')
})

// Checkpoint: moves the baseline without explaining.

test('a typed checkpoint resets the count and says so; a later explanation switches the wording back', async ($, on) => {
  const { editTurn, rowText } = setUp($, on)
  await editTurn('/repo/a.py')
  await editTurn('/repo/b.py')
  await $.prompt.submit({ ...typed('/kompreni:checkpoint'), command: { name: 'kompreni:checkpoint', args: '' } })
  await $.turn.complete(turn())
  expect(await rowText()).toBe('Kompreni: no file edits seen since the checkpoint.')
  await editTurn('/repo/c.py')
  expect(await rowText()).toBe('Kompreni: 1 file changed since the checkpoint.')

  const ui = await $.ui.mount({ ...BAND, surface: 'vscode' })
  expect(await ui.find({ key: 'scope' })).toBeDefined()
  await ui.select({ key: 'scope', value: 'all' })
  await ui.unmount()
  expect(await rowText()).toBe('Kompreni: 3 files changed in this conversation.')

  const back = await $.ui.mount({ ...BAND, surface: 'vscode' })
  await back.select({ key: 'scope', value: 'new' })
  await back.unmount()
  await $.prompt.submit({ ...typed('/kompreni:explain'), command: { name: 'kompreni:explain', args: '' } })
  await $.turn.complete(turn())
  await editTurn('/repo/d.py')
  expect(await rowText()).toBe('Kompreni: 1 file changed since the last explanation.')
})

test('Checkpoint fills the checkpoint command, only when it is installed and something changed', async ($, on) => {
  const { editTurn, rowText } = setUp($, on)
  const filled = withCommands(on, ['kompreni:explain', 'kompreni-checkpoint'])
  const empty = await $.ui.mount({ ...BAND, surface: 'vscode' })
  expect(await empty.find({ key: 'checkpoint' })).toBeUndefined()
  await empty.unmount()

  await editTurn('/repo/a.py')
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  await ui.press({ key: 'checkpoint' })
  await ui.unmount()
  expect(filled).toEqual(['/kompreni-checkpoint'])
  expect(await rowText()).toBeUndefined() // filling hid the row; the count resets only when it runs
})

test('no Checkpoint button without the checkpoint skill', async ($, on) => {
  const { editTurn } = setUp($, on)
  withCommands(on, ['kompreni:explain'])
  await editTurn('/repo/a.py')
  const without = await $.ui.mount({ ...BAND, surface: 'vscode' })
  expect(await without.find({ key: 'explain' })).toBeDefined()
  expect(await without.find({ key: 'checkpoint' })).toBeUndefined()
  await without.unmount()
})

test('Checkpoint never overwrites a draft', async ($, on) => {
  const { editTurn } = setUp($, on)
  const filled = withCommands(on, ['kompreni:checkpoint'], 'half-typed')
  await editTurn('/repo/a.py')
  const ui = await $.ui.mount({ ...BAND, surface: 'vscode' })
  await ui.press({ key: 'checkpoint' })
  expect(filled).toEqual([])
  expect(await ui.find({ key: 'checkpoint' })).toBeDefined()
  await ui.unmount()
})
