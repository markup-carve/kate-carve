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
      text(l1 = 0, c1 = 0, l2 = lines.length - 1, c2 = lines[l2].length) {
        const part = lines.slice(l1, l2 + 1)
        part[part.length - 1] = part[part.length - 1].slice(0, c2)
        return [part[0].slice(c1), ...part.slice(1)].join('\n')
      },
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
  vm.createContext(context)
  vm.runInContext(source, context)
  return { run: (fn) => { vm.runInContext(`${fn}()`, context, { timeout: 5000 }); return { text: lines.join('\n'), cursor } } }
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

test('toggles a task box', () => {
  assert.equal(kate('- [ ] todo\n', 0, 0).run('carveToggleTask').text, '- [x] todo\n')
  assert.equal(kate('  * [X] done\n', 0, 0).run('carveToggleTask').text, '  * [ ] done\n')
  assert.equal(kate('- [>] moved\n', 0, 0).run('carveToggleTask').text, '- [ ] moved\n')
  assert.equal(kate('1. [ ] go\n', 0, 0).run('carveToggleTask').text, '1. [x] go\n')
  assert.equal(kate('. [x] go\n', 0, 0).run('carveToggleTask').text, '. [ ] go\n')
  assert.equal(kate('a) [ ] go\n', 0, 0).run('carveToggleTask').text, 'a) [x] go\n')
  assert.equal(kate('A.  [ ] go\n', 0, 0).run('carveToggleTask').text, 'A.  [x] go\n')
  assert.equal(kate('{.x}\n1. [ ] go\n', 1, 0).run('carveToggleTask').text, '{.x}\n1. [x] go\n')
  assert.equal(kate('Intro\n1. [ ] go', 1, 0).run('carveToggleTask').text, 'Intro\n1. [ ] go')
  assert.equal(kate('-{.red} [ ] item\n', 0, 0).run('carveToggleTask').text, '-{.red} [x] item\n')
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

test('leaves brackets that are no task box alone', () => {
  for (const text of ['- [a](url)', '- [é] résumé', '- [x](url)', '- [x]', '-  [ ] two spaces', '+ [ ] no marker', 'A. [ ] one space', '-{bad!} [ ] text', '-{:en_US} [ ] text', '-{:en-} [ ] text', '-{_foo} [ ] text']) {
    assert.equal(kate(text, 0, 0).run('carveToggleTask').text, text)
  }
})

test('text that only looks like a marker is no item', () => {
  assert.equal(kate('(1) Foo\n(2) Bar', 1, 0).run('carveNest').text, '(1) Foo\n    (2) Bar')
  assert.equal(kate('A. Foo\nB. Bar', 1, 0).run('carveNest').text, 'A. Foo\n    B. Bar')
  assert.equal(kate('- a\n+ b', 1, 0).run('carveNest').text, '- a\n    + b')
  for (const text of ['.{.red} . b', '.  . b']) assert.equal(kate(`- a\n${text}`, 1, 0).run('carveNest').text, `- a\n    ${text}`)
  assert.equal(kate('- a\ndid. b', 1, 0).run('carveNest').text, '- a\n    did. b')
})

test('attributes on the marker move with the item and do not widen its content column', () => {
  assert.deepEqual(kate('- a\n-{.red} item', 1, 10).run('carveNest'), { text: '- a\n  -{.red} item', cursor: { line: 1, column: 12 } })
  assert.equal(kate('- a\n  -{.red k="}"} item', 1, 0).run('carveUnnest').text, '- a\n-{.red k="}"} item')
  assert.equal(kate('-{.red} a\n- b', 1, 2).run('carveNest').text, '-{.red} a\n  - b')
  assert.equal(kate('1. a\n2.{.red} b', 1, 3).run('carveNest').text, '1. a\n   1.{.red} b')
})

test('code, comments and front matter hold no items', () => {
  const blocks = [
    '```txt\n1. a\n2. b\n```',
    '- a\n  ````\n  ```\n  2. b\n  ````',
    '- [ ] ```\n  - a\n  2. b\n  ```',
    ':: term\n:  ```\n   1. a\n   2. b\n   ```',
    '%%%\n1. a\n2. b\n%%%',
    '---\n1. a\n2. b\n---',
    '--- toml\n1. a\n2. b\n---',
    '- a\n\n  ```\n\tcode\n  2. b\n  ```',
    '- a\n\n\t```\n    2. b\n\t```',
    '[^n]: ```\n  2. b\n  ```',
    'A.  [ ] ```\n    2. b\n    ```',
  ]
  for (const text of blocks) {
    const lines = text.split('\n')
    const at = lines.findIndex((l) => l.trim() === '2. b')
    const nested = lines.slice()
    nested[at] = `    ${lines[at]}`
    assert.equal(kate(text, at, 0).run('carveNest').text, nested.join('\n'))
    lines[at] = lines[at].replace('2. b', '- [ ] b')
    assert.equal(kate(lines.join('\n'), at, 0).run('carveToggleTask').text, lines.join('\n'))
  }
})

test('items after a block are items again', () => {
  const before = [
    '```\n```js\n```',
    '- x\n  ```\n  unfinished',
    '%%%\n```\n%%%%',
    '- %%%\n%%%',
    '> ```\n> quoted\n> ```',
    ':: term\n:  ```\n   code\n   ```',
    'a ```b` c',
    '[^n]: ```\n  code\n  ```',
    'text\n[^n]: ```',
    '- [^n]: ```',
    '- item\n[^a]\n  %%%',
    '[^a]: ```\n  ```\n[^b]: ```\n  ```',
    '::: note\n\n---yaml',
  ]
  for (const text of before) {
    const last = text.split('\n').length
    assert.equal(kate(`${text}\n\n- [ ] b`, last + 1, 0).run('carveToggleTask').text, `${text}\n\n- [x] b`)
  }
})

test('letters and roman numerals restart and continue like numbers', () => {
  assert.equal(kate('a. first\nb. second', 1, 2).run('carveNest').text, 'a. first\n   a. second')
  assert.equal(kate('i. first\nii. second', 1, 2).run('carveNest').text, 'i. first\n   i. second')
  assert.equal(kate('h) x\ni) y', 1, 2).run('carveNest').text, 'h) x\n   a) y')
  assert.equal(kate('iv. x\nv. y\n    body', 1, 2).run('carveNest').text, 'iv. x\n    i. y\n        body')
  assert.equal(kate('1. x\n   a. y\n2. z', 2, 2).run('carveNest').text, '1. x\n   a. y\n   b. z')
  assert.equal(kate('viii. x\n      i. y', 1, 8).run('carveUnnest').text, 'viii. x\nix. y')
  assert.equal(kate('A.  x\n    1. y\n       body', 1, 4).run('carveUnnest').text, 'A.  x\nB.  y\n    body')
})

test('a number inside a paragraph is no list to join or to leave', () => {
  assert.equal(kate('1. a\n   2024. first\n2. next', 2, 2).run('carveNest').text, '1. a\n   2024. first\n   1. next')
  assert.equal(kate('1. a\n   2024. x\n   2025. y', 2, 0).run('carveNest').text, '1. a\n   2024. x\n       2025. y')
  assert.equal(kate('1. a\n\n   3. x\n2. b', 3, 2).run('carveNest').text, '1. a\n\n   3. x\n   4. b')
  assert.equal(kate('- 1. a\n  2. b\n  3. c', 2, 2).run('carveNest').text, '- 1. a\n  2. b\n     1. c')
})

test('children below a lazy line move with their item', () => {
  assert.equal(kate('- a\n- b\nlazy\n  - c', 1, 2).run('carveNest').text, '- a\n  - b\n  lazy\n    - c')
  assert.equal(kate('- a\n  - b\nlazy\n  - c', 3, 2).run('carveNest').text, '- a\n  - b\nlazy\n    - c')
  assert.equal(kate('- a\n- b\n\ntext\n  - c', 1, 2).run('carveNest').text, '- a\n  - b\n\ntext\n  - c')
})

test('siblings below an un-nested item become a list of their own', () => {
  assert.equal(kate('1. a\n   1. b\n   2. c', 1, 4).run('carveUnnest').text, '1. a\n2. b\n   1. c')
  assert.equal(kate('1. a\n   1. b\n      1. x\n   2. c\n   3. d', 1, 4).run('carveUnnest').text, '1. a\n2. b\n   1. x\n   2. c\n   3. d')
  assert.equal(kate('1. a\n   1. b\nlazy\n   2. c\n      body\n\n   3. d\n2. e', 1, 4).run('carveUnnest').text, '1. a\n2. b\nlazy\n   1. c\n      body\n\n   2. d\n2. e')
  assert.equal(kate('1. a\n   - b\n     - c\n   - d', 1, 4).run('carveUnnest').text, '1. a\n- b\n  - c\n  - d')
})

test('siblings that join a list in another style continue that style', () => {
  assert.equal(kate('a. x\n   1. y\n      a. z\n   2. b\n   3. c', 1, 0).run('carveUnnest').text, 'a. x\nb. y\n   a. z\n   b. b\n   c. c')
})

test('a task keeps its box when the marker changes its style', () => {
  assert.equal(kate('1. x\n   A.  [ ] y\n       z', 1, 0).run('carveUnnest').text, '1. x\n2. [ ] y\n   z')
})

test('a list in another style below the adopted siblings stays its own', () => {
  assert.equal(kate('1. x\n   1. a\n   2. b\n   a. c\n   b. d', 1, 0).run('carveUnnest').text, '1. x\n2. a\n   1. b\n   a. c\n   b. d')
})

test('text below an unclosed block does not belong to the item', () => {
  assert.equal(kate('- a\n- b\n  %%%\n  hidden\nout\n\n  - c', 1, 0).run('carveNest').text, '- a\n  - b\n    %%%\n    hidden\nout\n\n  - c')
})

test('a list may start right below front matter', () => {
  assert.equal(kate('---\nt: X\n---\n1. a\n2. b', 4, 0).run('carveNest').text, '---\nt: X\n---\n1. a\n   1. b')
})

test('a numbered line in a paragraph is no task', () => {
  for (const text of ['Intro\n1. a\n   1. [ ] b', 'Intro\n. [ ] b', 'Intro\n---\n1. [ ] b', 'Intro\n---yaml\nt: X\n---\n1. [ ] b', '```\n\n---yaml\n```\nIntro\n---\n1. [ ] b']) {
    assert.equal(kate(text, text.split('\n').length - 1, 0).run('carveToggleTask').text, text)
  }
})

test('no marker grows past nine characters', () => {
  assert.equal(kate('999999999. a\n           1. b', 1, 0).run('carveUnnest').text, '999999999. a\n       1. b')
})

test('a closed fence with a blank line leaves the item open', () => {
  assert.equal(kate('- a\n- b\n  ```\n\n  ```\n  c\nlazy\n  - d', 1, 0).run('carveNest').text, '- a\n  - b\n    ```\n\n    ```\n    c\n  lazy\n    - d')
})

test('deep numbering in a paragraph is checked once per level', () => {
  const text = `Intro\n${Array.from({ length: 40 }, (_, i) => `${'   '.repeat(i)}1. [ ] b`).join('\n')}`
  assert.equal(kate(text, 40, 0).run('carveToggleTask').text, text)
})

test('a metadata block above a list is no open text', () => {
  assert.equal(kate('Intro\n\n---yaml\nt: X\n---\n1. a\n2. b', 6, 0).run('carveNest').text, 'Intro\n\n---yaml\nt: X\n---\n1. a\n   1. b')
  for (const front of ['---\nx: |\n  ```\n  foo\n---', '---toml\nx = """\n---foo\n"""\n---', 'Intro\n\n---toml\nx = """\n----\n"""\n---', 'Intro\n\n---yaml\nx: |\n  ::: note\n---',
    '- ```js\n  code\n  ```\n\n---yaml\nt: X\n---', '```code```\n\n---yaml\nt: X\n---',
    '::: note\ntext\n  :::\n\n---yaml\nt: X\n---', '::: |\n::: note\n:::\n\n---yaml\nt: X\n---',
    '- ::: note\n  hi\n  :::\n\n---yaml\nt: X\n---', '- item\n  ::: note\n  hi\n\nout\n\n---yaml\nt: X\n---']) {
    assert.equal(kate(`${front}\n1. [ ] b`, front.split('\n').length, 0).run('carveToggleTask').text, `${front}\n1. [x] b`)
  }
  const text = '---\ntags:\n\n  - a\n---\nIntro\n    1. [ ] b'
  assert.equal(kate(text, 6, 0).run('carveToggleTask').text, text)
  assert.equal(kate('- a\n- b\n---\n  %%%\n  %%%\n\n  c\nlazy\n  - d', 1, 0).run('carveNest').text, '- a\n  - b\n  ---\n    %%%\n    %%%\n\n    c\n  lazy\n    - d')
})

test('a metadata opener in a div is text and hides no later metadata block', () => {
  const fence = '```\n---\n```'
  for (const above of [`::: note\n\n---yaml\ntext\n\n${fence}\n:::`, `::: a\n\n:::: b\n\n---yaml\ntext\n\n${fence}\n:::`,
    `::: \\\n- ::: |\n  x\n\n---yaml\ntext\n\n${fence}\n:::`]) {
    const list = `${above}\n\n---yaml\nt: X\n---\n1. a`
    assert.equal(kate(`${list}\n2. b`, list.split('\n').length, 0).run('carveNest').text, `${list}\n   1. b`)
  }
  for (const above of ['::: note', ':::: note\n:::', '::: note\n- x\n  :::', '::: note\n```\n:::\n```']) {
    const text = `${above}\n\n---yaml\nt: X\n---\n1. [ ] b`
    assert.equal(kate(text, text.split('\n').length - 1, 0).run('carveToggleTask').text, text)
  }
})

test('the lines above a metadata block do not leave a div open', () => {
  for (const above of ['Intro\n\n{.red}\n---yaml\nx: |\n  ::: note\n---', '::: | {.poem}\n::: note\n:::', '::: note\nIntro\n1. prose\n   :::',
    '- a\n\n---yaml\nt: X\n---\n  ::: note\nhi\n:::', '{#a}{.b}\n- ::: note\n  x\n  :::', '{title="}"}\n- ::: note\n  x\n  :::',
    '{#a}{.b}\n---yaml\nx: |\n  ::: note\n---', '* * *\n- ::: note\n  x\n  :::', '- ::: note\n  cold\n-5 degrees\n  :::',
    '- ::: note\n  a\n:smile: b\n  :::']) {
    const text = `${above}\n\n---yaml\nt: X\n---\n1. a\n2. b`
    assert.equal(kate(text, text.split('\n').length - 1, 0).run('carveNest').text, text.replace(/2\. b$/, '   1. b'))
  }
})
