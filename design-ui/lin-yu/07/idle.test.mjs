import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { duration, still, idle, frame, motion } from './idle.mjs'

const read = file => readFileSync(new URL(file,import.meta.url),'utf8').replaceAll('\r\n','\n')
const section = (svg,from,to) => {
  const a = svg.indexOf(from), b = svg.indexOf(to,a+1)
  assert.ok(a>=0 && b>a)
  return svg.slice(a,b).trimEnd()
}

test('静帧沿用 02 凝神，只去掉颊色，起始姿态与透明立绘一致', () => {
  const source = read('../02/LinYu-Pause.svg')
  const cheeks = source.split('\n').find(line=>line.includes('#fbd8d6'))
  assert.ok(cheeks)
  assert.equal(still,source.replace(cheeks+'\n',''))
  assert.equal(read('LinYu-Pause.svg'),still)
  assert.equal(frame(0).replace('<g id="breath" transform="translate(0 0)">','')
    .replace('</g><g id="hair-front">','<g id="hair-front">'),still)
  assert.equal(frame(0),frame(duration))
})

test('头、胸前的手和衣领同步呼吸，脚、腰、掌心及原剑不漂移', () => {
  const prop = section(read('../../../_packs/sprites/emyake_lin_yu.svg'),'<g id="bone_weapon"','</svg>')
  const head = section(still,'<g id="head"','<g id="hair-front">')
  const shoes = section(still,'<g id="steps">','<g id="skirt">')
  const hand = section(still,'<g id="palm">','<g id="shirt">')
  assert.ok(hand.includes(prop))
  assert.ok(motion(1.5).rise < -3.8)
  assert.equal(motion(4).rise,0)
  assert.ok(motion(5.5).rise < -3.8)
  for (let i=0; i<60*duration; ++i) {
    const pose = motion(i/60)
    const svg = frame(i/60)
    assert.ok(svg.includes(head) && svg.includes(shoes) && svg.includes(hand))
    assert.ok(pose.rise >= -4 && pose.rise <= 0)
    assert.deepEqual(pose.hands(422,290),[422,290+pose.rise])
    assert.deepEqual(pose.shirt(392,271),[392,271+pose.rise])
    assert.deepEqual(pose.hands(186,530),[186,530])
    assert.deepEqual(pose.hem(393,466),[393,466])
    assert.doesNotMatch(svg,/NaN|Infinity|undefined|#fbd8d6|<image/)
  }
})

test('发梢与裙角小幅跟随，峰值错开，固定位置的发根和腰带仍接在原处', () => {
  const a = motion(1.5), b = motion(2)
  assert.deepEqual(a['hair-flow'](470,70),[470,70+a.rise])
  assert.deepEqual(a.bow(430,474),[430,474])
  assert.ok(a['hair-flow'](982,325)[1] < b['hair-flow'](982,325)[1])
  assert.ok(a.hem(942,843)[1] > b.hem(942,843)[1])
  for (let i=0; i<duration*60; ++i) {
    const p = motion(i/60)
    assert.ok(Math.abs(p['hair-flow'](982,325)[1]-325)<26)
    assert.ok(Math.abs(p.hem(942,843)[1]-843)<12)
  }
})

test('独立 SVG 不需要脚本和外部素材，所有动画轨道首尾一致', () => {
  assert.equal(read('LinYu-Idle.svg'),idle)
  assert.doesNotMatch(idle,/<script|<image|href="[^#]|NaN|Infinity|undefined/)
  assert.ok(idle.includes(section(still,'<defs>','<g id="hair-flow">')))
  assert.ok(idle.includes(section(still,'<g id="palm">','<g id="shirt">')))
  assert.ok(idle.includes(section(still,'<g id="head"','<g id="hair-front">')))
  const animations = [...idle.matchAll(/<animate(?:Transform)? [^>]*values="([^"]+)"\/>/g)]
  assert.ok(animations.length>1)
  for (const [tag,values] of animations) {
    const keys = values.split(';')
    assert.ok(tag.includes(`dur="${duration}s" repeatCount="indefinite"`))
    assert.equal(keys[0], keys.at(-1))
    assert.ok(keys.some(value=>value!==keys[0]))
  }
})
