import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { between, still } from '../03/portraits.mjs'
import { face } from './face.mjs'
import { rightHand, wrist } from './figure.mjs'
import { frame, contact, duration, poseAt } from './scene.mjs'

const read = name => readFileSync(new URL(name,import.meta.url),'utf8').replaceAll('\r\n','\n')
const prop = between(read('../../../_packs/sprites/emyake_lin_yu.svg'), '<g id="bone_weapon"', '</svg>')
const layers = svg => svg.slice(svg.indexOf('<defs>'))
const eyes = svg => between(svg,'<g id="eyes">','<path fill="#ae6661"')
const apart = svg => svg.replace(eyes(svg),'')
const center = svg => [...eyes(svg).matchAll(/translate\(([-.\d]+) ([-.\d]+)\) scale\(([-.\d]+)/g)]
  .map(([,x,y,w])=>[Number(x),Number(y),Math.abs(Number(w))])

test('保留选定的睁眼稿，开合途中脸部外形、鼻尖、嘴角和发饰都不动', () => {
  const stillOpen = read('LinYu-Gaze.svg')
  assert.ok(stillOpen.includes(face(1)))
  assert.equal(layers(stillOpen.trimEnd()), layers(frame(.84)))
  assert.deepEqual(center(stillOpen),[[326.64,260.35,.81],[422.27,261.85,1.03]])
  const closedLine = between(still,'<path fill="#141533"','<path fill="#52405a"')
  assert.equal(eyes(face(0)).split(closedLine).length-1,2)
  assert.doesNotMatch(eyes(face(1)),/fill="#141533"/)
  for (let i=0; i<=20; ++i) assert.equal(apart(face(i/20)),apart(face(1)))
})

test('来光先牵动视线，再带动头和身体。远眼变窄，两眼与鼻尖共同转向', () => {
  assert.equal(poseAt(.88).turn,0)
  assert.ok(poseAt(.88).focus>0)
  assert.ok(poseAt(.96).turn>0)
  assert.equal(poseAt(.96).load,0)
  const guard = frame(contact)
  assert.ok(guard.includes(face(1,1,1)))
  const [far,near] = center(guard)
  const [a,b] = center(frame(.84))
  assert.ok(far[0]<a[0] && near[0]<b[0])
  assert.ok(far[2]<a[2] && far[2]>.5)
  assert.ok(near[2]>far[2] && near[2]>.9)
  const nose = svg => Number(svg.match(/fill="#debcab" d="M([\d.]+)/)[1])
  assert.ok(nose(guard)<nose(frame(.84)))
})

test('空手从裙侧移到光幕前，右手退向身后，回到原位时没有跳帧', () => {
  const rest=poseAt(0), hit=poseAt(contact)
  assert.ok(wrist(rest)[1]>600 && wrist(rest)[0]>rightHand(rest)[0])
  assert.ok(rightHand(hit)[0]>rightHand(rest)[0]+400)
  assert.deepEqual(wrist(hit),[57,375])
  assert.equal(hit.step,1)
  assert.equal(hit.turn,1)
  for (const shot of ['close','full']) assert.equal(frame(0,shot),frame(duration,shot))
})

test('两台相机逐帧共用同一份画面，双眼始终成对，无腮红图层，原剑只出现一次', () => {
  assert.equal(frame(123/60),read('LinYu-Guard.svg').trimEnd())
  for (let i=0; i<duration*60; ++i) {
    const svg=frame(i/60)
    assert.equal(layers(svg),layers(frame(i/60,'close')))
    assert.equal(center(svg).length,2)
    assert.doesNotMatch(svg,/NaN|undefined|Infinity|<image|#fbd8d6/i)
    assert.ok(svg.includes(prop))
    assert.equal(svg.match(/id="bone_weapon"/g).length,1)
    const ids = [...svg.matchAll(/ id="([^"]+)"/g)].map(([,id])=>id)
    const unique = new Set(ids)
    assert.equal(unique.size,ids.length)
    for (const [,ref] of svg.matchAll(/(?:url\(#|href="#)([\w-]+)/g)) assert.ok(unique.has(ref),ref)
  }
})
