import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { between, drawings, leap, still } from './portraits.mjs'
import { duration, frame, standingDuration, standingFrame } from './motion.mjs'

const read = name => readFileSync(new URL(name, import.meta.url), 'utf8').replaceAll('\r\n', '\n')
const art = drawings()
const old = read('../../../_packs/sprites/emyake_lin_yu.svg')
const prop = between(old, '<g id="bone_weapon"', '</svg>')
const eyes = svg => between(svg, '<g id="eyes">', '<path fill="#a96065"')
const outsideHead = svg => svg.slice(svg.indexOf('<defs>')).replace(between(svg, '<g id="head"', '<g id="hair-front">'), '')

test('闭眼保留 02 原稿，抬眸和腾空不改变各自的体态', () => {
  for (const [name, svg] of Object.entries(art)) {
    assert.equal(read(`LinYu-${name}.svg`), svg)
    assert.ok(svg.includes(prop))
  }
  assert.equal(art.Pause, still)
  assert.equal(outsideHead(art.Gaze), outsideHead(still))
  assert.equal(outsideHead(art.Leap), outsideHead(leap))
  assert.equal(eyes(art.Leap), eyes(still))
  assert.notEqual(eyes(art.Gaze), eyes(still))
  assert.ok(art.Duet.includes(eyes(still).replace('id="eyes"', 'id="b_eyes"')))
})

test('固定站姿只改变眼睑和眼内可见区域，两眼的瞳心在过渡中保持不动', () => {
  const outsideEyes = svg => svg.slice(svg.indexOf('<defs>')).replace(eyes(svg), '')
  const iris = svg => [...eyes(svg).matchAll(/<g transform="translate\(([^)]+)\)">\s*<ellipse[^>]+fill="url\(#iris\)"/g)]
    .map(m => m[1])
  const stillBody = outsideEyes(standingFrame(0))
  const pupils = iris(art.Gaze)
  assert.equal(pupils.length, 2)
  assert.equal(eyes(standingFrame(0)), eyes(still))
  assert.equal(eyes(standingFrame(1)), eyes(art.Gaze))
  assert.equal(standingFrame(standingDuration), standingFrame(0))
  for (let i = 0; i < standingDuration * 60; i++) {
    const time = i / 60
    const svg = standingFrame(time)
    assert.equal(outsideEyes(svg), stillBody)
    assert.equal(eyes(svg), eyes(frame(time)))
    if (eyes(svg) !== eyes(still)) assert.deepEqual(iris(svg), pupils)
  }
})

test('睁眼时头部只随呼吸起伏', () => {
  const angle = t => Number(frame(t).match(/id="head" transform="translate\([^)]+\) rotate\(([^)]+)\)/)[1])
  for (const t of [0.72, 0.84, 0.96, 1.2]) {
    assert.ok(Math.abs(angle(t) - 0.8 * Math.sin(Math.PI * t / 3)) <= 0.005)
  }
})

test('抬眸跨过起跳，腾空合眼，落地回到原姿势', () => {
  assert.equal(eyes(frame(0)), eyes(still))
  assert.equal(eyes(frame(1.25)), eyes(art.Gaze))
  assert.equal(eyes(frame(2.63)), eyes(art.Gaze))
  assert.equal(eyes(frame(3.47)), eyes(still))
  assert.equal(eyes(frame(4.78)), eyes(still))
  assert.notEqual(eyes(frame(0.85)), eyes(art.Gaze))
  assert.notEqual(eyes(frame(0.85)), eyes(still))
  for (const close of [true, false]) assert.equal(frame(duration, close), frame(0, close))
})

test('两台相机逐帧共用同一幅画，五官不漂移，沿用原剑', () => {
  const fixed = svg => svg.match(/<path fill="#(?:ffdece|fff5eb|fbd8d6|52405a|a96065)"[^>]+>|<g transform="translate\(\d+ 262\) scale\([^)]+\)">/g)
  const original = fixed(still)
  assert.equal(original.length, 8)
  for (let i = 0; i < duration * 60; i++) {
    const shot = frame(i / 60)
    const detail = frame(i / 60, true)
    assert.equal(detail.slice(detail.indexOf('>')), shot.slice(shot.indexOf('>')))
    assert.doesNotMatch(shot, /NaN|undefined|Infinity|<image/)
    assert.match(shot, /id="head" transform="translate\([^)]+\) rotate\([^)]+\) scale\(\.90\) rotate\(-12\) translate\(-416 -211\)"/)
    assert.deepEqual(fixed(shot), original)
    assert.ok(shot.includes(prop))
    assert.equal(shot.match(/id="bone_weapon"/g).length, 1)
  }
})
