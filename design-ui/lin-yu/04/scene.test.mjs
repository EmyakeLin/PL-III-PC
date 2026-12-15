import { readFileSync } from 'node:fs'
import assert from 'node:assert/strict'
import test from 'node:test'
import { still, between } from '../03/portraits.mjs'
import { face, base } from './face.mjs'
import { contact, duration, frame, poseAt, standingDuration, standingFrame } from './scene.mjs'

const read = path => readFileSync(new URL(path,import.meta.url),'utf8').replaceAll('\r\n','\n')
const eyes = svg => between(svg,'<g id="eyes">','<path fill="#a96065"')
const outsideEyes = svg => svg.replace(eyes(svg),'')
const fixedFace = outsideEyes(base)
const original = read('../../../_packs/sprites/emyake_lin_yu.svg')
const prop = between(original, '<g id="bone_weapon"', '</svg>')
const gradients = [...original.matchAll(/<linearGradient id="ly_(?:blade_main|wing_spur)"[\s\S]*?<\/linearGradient>/g)]
  .map(([gradient])=>gradient)

test('站姿只改眼部，凝神时完全还原闭眼脸部', () => {
  assert.equal(face(0,1),base)
  assert.ok(standingFrame(0).includes(base))
  assert.equal(eyes(standingFrame(0)),eyes(still))
  assert.notEqual(eyes(standingFrame(.69)),eyes(standingFrame(0)))
  assert.notEqual(eyes(standingFrame(.69)),eyes(standingFrame(1)))
  const fixed = outsideEyes(standingFrame(0))
  for (let i=0; i<standingDuration*60; i++) {
    assert.equal(outsideEyes(standingFrame(i/60)),fixed)
  }
})

test('睁眼时瞳心不随眼睑漂移，注视来光时双眼一起向画面左侧转动', () => {
  function centers(svg) {
    const offsets = [...eyes(svg).matchAll(/<g transform="scale\(([\d.]+) 1\)">[\s\S]*?<g transform="translate\(([-.\d]+) ([-.\d]+)\)">/g)]
    assert.equal(offsets.length,2)
    return offsets.map(([,scale,x,y],i)=>[scale*x*(i===0?-.825:1.04),Number(y)])
  }
  const rest = centers(standingFrame(1))
  for (let i=0; i<standingDuration*60; i++) {
    const svg = standingFrame(i/60)
    if (svg.includes(base)) continue
    centers(svg).forEach(([x,y],j)=>{
      assert.ok(Math.abs(x-rest[j][0])<=.01)
      assert.equal(y,rest[j][1])
    })
  }
  centers(frame(contact)).forEach(([x],i)=>assert.ok(x < rest[i][0]))
})

test('先看、再迈步，掌前接触时前脚已经落地，受力后重心短暂后移', () => {
  const standing = poseAt(.88)
  assert.equal(standing.lift,1)
  assert.equal(standing.step,0)
  assert.equal(standing.arm,0)
  assert.ok(poseAt(1.37).foot > 55)
  assert.equal(poseAt(1.37).recoil,0)
  assert.equal(poseAt(contact-.25).step,1)
  assert.equal(poseAt(contact).arm,1)
  assert.ok(poseAt(contact+.13).dx > poseAt(contact).dx)
  assert.ok(poseAt(contact+.13).dy > poseAt(contact).dy)
  assert.ok(poseAt(3.54).foot > 55)
  for (let i=0; i<duration*60; i++) {
    const t = i/60
    const svg = frame(t)
    // 核对实际两只靴子的变换。前脚离地时，后脚仍在原位。
    const boots = [...svg.matchAll(/<g transform="translate\(([-.\d]+) ([-.\d]+)\) rotate\(([-.\d]+)\)"><path [^>]*d="M-32 -3 /g)]
    assert.equal(boots.length,2)
    assert.deepEqual(boots[0].slice(1),['563','1138','0'])
    assert.ok(Number(boots[1][2])<=1158)
    if (t>=1.7 && t<=3.01) assert.deepEqual(boots[1].slice(1),['1','1158','0'])
  }
})

test('两段循环逐帧保留原剑、渐变和五官，所有绘制引用都有唯一来源', () => {
  assert.equal(gradients.length,2)
  for (const [draw,seconds] of [[frame,duration],[standingFrame,standingDuration]]) {
    assert.equal(draw(0),draw(seconds))
    for (let i=0; i<60*seconds; i++) {
      const svg = draw(i/60)
      assert.doesNotMatch(svg,/NaN|undefined|Infinity|<image/)
      assert.ok(outsideEyes(svg).includes(fixedFace))
      assert.equal(svg.match(/id="bone_weapon"/g).length,1)
      assert.ok(svg.includes(prop))
      for (const gradient of gradients) assert.ok(svg.includes(gradient))
      const ids = [...svg.matchAll(/ id="([^"]+)"/g)].map(([,id])=>id)
      const unique = new Set(ids)
      assert.equal(unique.size,ids.length)
      for (const [,key] of svg.matchAll(/(?:url\(#|href="#)([\w-]+)/g)) assert.ok(unique.has(key),key)
    }
  }
})

test('预览取自同一段动画的第 123 帧', () => {
  assert.equal(read('LinYu-Guard.svg').trimEnd(),frame(123/60))
})
