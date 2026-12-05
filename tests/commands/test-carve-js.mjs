// Runs commands/carve.js against a small stand-in for Kate's document/view API.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import vm from 'node:vm'

const source = readFileSync(new URL('../../commands/carve.js', import.meta.url), 'utf8')

function kate(text, line, column, mode = 'Carve') {
  let lines = text.split('\n')
  let cursor = { line, column }
  const context = {
    require() {},
    i18n: (s) => s,
    Range: function (l1, c1, l2, c2) { return { start: { line: l1, column: c1 }, end: { line: l2, column: c2 } } },
    document: {
      lines: () => lines.length,
      highlightingMode: () => mode,
      line: (i) => lines[i],
      editBegin() {},
      editEnd() {},
      variable: () => '',
      removeText(l1, c1, l2, c2) {
        const joined = lines.slice(0, l1).concat([lines[l1].slice(0, c1) + lines[l2].slice(c2)], lines.slice(l2 + 1))
        lines = joined
      },
      insertText(l, c, s) {
        const parts = (lines[l].slice(0, c) + s + lines[l].slice(c)).split('\n')
        lines = lines.slice(0, l).concat(parts, lines.slice(l + 1))
      },
      indent(range, change) {
        for (let i = range.start.line; i <= range.end.line; i++) {
          lines[i] = change > 0 ? '    ' + lines[i] : lines[i].replace(/^ {1,4}/, '')
        }
      },
    },
    view: {
      cursorPosition: () => ({ ...cursor }),
      setCursorPosition(l, c) { cursor = typeof l === 'object' ? { ...l } : { line: l, column: c } },
      hasSelection: () => false,
      selection: () => null,
    },
  }
  vm.runInNewContext(source, context)
  return { run: (fn) => { context[fn](); return { text: lines.join('\n'), cursor } } }
}

test('nests a bullet under the item above, at its content column', () => {
  assert.equal(kate('- a\n- b\n', 1, 3).run('carveNest').text, '- a\n  - b\n')
})

test('nests under an ordered item at its wider content column', () => {
  assert.equal(kate('1. a\n- b\n', 1, 3).run('carveNest').text, '1. a\n   - b\n')
  assert.equal(kate('1. a\n2. b\n', 1, 4).run('carveNest').text, '1. a\n   1. b\n')
  assert.equal(kate('10. a\n11. b\n', 1, 5).run('carveNest').text, '10. a\n    1. b\n')
})

test('joins an existing child list with the next ordinal', () => {
  assert.equal(kate('1. a\n   1. x\n2. b\n', 2, 3).run('carveNest').text, '1. a\n   1. x\n   2. b\n')
})

test('moves continuation lines and children with the item', () => {
  assert.equal(kate('- a\n- b\n  body\n  - c\n- d\n', 1, 2).run('carveNest').text, '- a\n  - b\n    body\n    - c\n- d\n')
})

test('un-nests to the parent level and takes the next ordinal', () => {
  assert.equal(kate('- a\n  - b\n', 1, 4).run('carveUnnest').text, '- a\n- b\n')
  assert.equal(kate('1. a\n   1. b\n', 1, 6).run('carveUnnest').text, '1. a\n2. b\n')
})

test('keeps the cursor on the same text', () => {
  assert.deepEqual(kate('- a\n- b\n', 1, 3).run('carveNest').cursor, { line: 1, column: 5 })
  assert.deepEqual(kate('- a\n  - b\n', 1, 5).run('carveUnnest').cursor, { line: 1, column: 3 })
})

test('falls back to a plain indent when there is nothing to nest under', () => {
  assert.equal(kate('- a\n', 0, 0).run('carveNest').text, '    - a\n')
  assert.equal(kate('text\n', 0, 4).run('carveNest').text, 'text    \n')
  assert.equal(kate('text\n', 0, 2).run('carveNest').text, 'te  xt\n')
  assert.equal(kate('a thematic\n- - -\n', 1, 0).run('carveNest').text, 'a thematic\n    - - -\n')
})

test('a bare marker right after Enter nests too', () => {
  assert.equal(kate('- a\n- \n', 1, 2).run('carveNest').text, '- a\n  - \n')
})

test('toggles a task box on bullets only', () => {
  assert.equal(kate('- [ ] todo\n', 0, 0).run('carveToggleTask').text, '- [x] todo\n')
  assert.equal(kate('  * [X] done\n', 0, 0).run('carveToggleTask').text, '  * [ ] done\n')
  assert.equal(kate('- [>] moved\n', 0, 0).run('carveToggleTask').text, '- [ ] moved\n')
  assert.equal(kate('1. [x] text\n', 0, 0).run('carveToggleTask').text, '1. [x] text\n')
  assert.equal(kate('- plain\n', 0, 0).run('carveToggleTask').text, '- plain\n')
})

test('a dot marker nests like a bullet', () => {
  assert.equal(kate('. a\n. b\n', 1, 2).run('carveNest').text, '. a\n  . b\n')
})

test('the body follows when renumbering widens or narrows the marker', () => {
  assert.equal(kate('9. parent\n   1. child\n      body\n', 1, 6).run('carveUnnest').text, '9. parent\n10. child\n    body\n')
  assert.equal(kate('10. a\n11. b\n    body\n', 1, 5).run('carveNest').text, '10. a\n    1. b\n       body\n')
})

test('outside Carve files the commands only indent', () => {
  assert.equal(kate('- a\n- b\n', 1, 2, 'Markdown').run('carveNest').text, '- a\n-   b\n')
  assert.equal(kate('- a\n    - b\n', 1, 4, 'Markdown').run('carveUnnest').text, '- a\n- b\n')
})
