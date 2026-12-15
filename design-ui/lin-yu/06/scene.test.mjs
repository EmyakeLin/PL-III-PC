import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { between } from '../03/portraits.mjs'
import { move } from '../04/figure.mjs'
import { headAnchor } from '../05/figure.mjs'
import { frame as baseFrame } from '../05/scene.mjs'
import { face } from './face.mjs'
import { duration, frame, poseAt } from './scene.mjs'

const read = file => readFileSync(new URL(file,import.meta.url),'utf8').replaceAll('\r\n','\n').trimEnd()
const layers = svg => svg.slice(svg.indexOf('<defs>'))
const eyeGroup = /<g id="eyes">[\s\S]*?(?=\s*<g opacity=)/
const eyes = head => [...head.match(eyeGroup)[0].matchAll(/translate\(([-.\d]+) ([-.\d]+)\) scale\(([-.\d]+) 1\)/g)]
  .map(([,x,y,w]) => ({x:+x, y:+y, w:+w}))
const contour = head => head.match(/<clipPath id="face"><path d="([^"]+)"/)[1].match(/[-.\d]+/g).map(Number)

test('正面双眼等高等宽，眼间中点和下巴对齐。开合不改变任一朝向的脸型', () => {
  const head = face(1)
  const [far, near] = eyes(head)
  assert.equal(far.y,near.y)
  assert.equal(-far.w,near.w)
  assert.equal((far.x+near.x)/2,contour(head)[30])
  for (const turn of [0,.25,.5,.75,1]) {
    const still = face(0,turn).replace(eyeGroup,'')
    for (let i=1; i<=10; ++i) assert.equal(face(i/10,turn).replace(eyeGroup,''),still)
  }
})

test('下颌连续转向左侧，颏部两段曲线相切，侧面鼻尖超出额头与唇线', () => {
  let previous = Infinity
  for (let i=0; i<=100; ++i) {
    const c = contour(face(1,i/100,1))
    const [beforeX,beforeY,chinX,chinY,afterX,afterY] = c.slice(28,34)
    assert.ok(beforeX<chinX && chinX<afterX && chinX<previous)
    assert.equal(beforeY,chinY)
    assert.equal(afterY,chinY)
    previous = chinX
  }
  const profile = contour(face(1,1,1))
  const [forehead,tip,lip] = [profile[4],profile[8],profile[16]]
  assert.ok(tip<forehead && tip<lip && lip<previous)
})

test('远眼离开面部裁切区域后才停画，招架保持近眼睁开', () => {
  const last = face(1,.8399,1)
  const [far, near] = eyes(last)
  const edge = Math.min(...contour(last).filter((_,i)=>i%2===0))
  assert.ok(far.x + Math.abs(far.w)*25 < edge)
  assert.ok(near.x>edge)
  const profile = face(1,1,1)
  assert.equal(eyes(profile).length,1)
  assert.match(profile,/clipPath id="near"/)
  assert.ok(frame(123/60).includes(profile))
})

test('转头只平移头部和后发，正面原位、侧面右移 40，取景和身体保持不变', () => {
  for (let i=0; i<=duration*60; ++i) {
    const t = i/60
    const pose = poseAt(t)
    const [x,y] = headAnchor(pose)
    const before = baseFrame(t,'face',face)
    const anchor = left => move(left,y) + ' rotate('
    const layers = before.split(anchor(x))
    assert.equal(layers.length,3)
    assert.equal(frame(t,'face'),layers.join(anchor(x+40*pose.turn)))
  }
})

test('静帧与镜头取自同一动作，逐帧检查原剑、图层引用和循环', () => {
  for (const [file,i,shot] of [['Gaze',51,'face'],['Profile',123,'face'],['Guard',123,'full']]) {
    const expected = frame(i/60,shot)
    assert.equal(read('LinYu-'+file+'.svg'),shot==='face' ? expected.replace('width="1920"','width="1280"') : expected)
  }
  const prop = between(read('../../../_packs/sprites/emyake_lin_yu.svg'),'<g id="bone_weapon"','</svg>')
  assert.equal(frame(0),frame(duration))
  for (let i=0; i<duration*60; ++i) {
    const t = i/60, svg = frame(t)
    const {lift,turn,focus} = poseAt(t)
    assert.ok(svg.includes(face(lift,turn,focus)))
    assert.equal(layers(svg),layers(frame(t,'close')))
    assert.equal(layers(svg),layers(frame(t,'face')))
    assert.ok(svg.includes(prop))
    assert.equal(svg.match(/id="bone_weapon"/g).length,1)
    assert.doesNotMatch(svg,/NaN|undefined|Infinity|<image|#fbd8d6/i)
    const ids = [...svg.matchAll(/ id="([^"]+)"/g)].map(([,id])=>id)
    const unique = new Set(ids)
    assert.equal(unique.size,ids.length)
    for (const [,ref] of svg.matchAll(/(?:url\(#|href="#)([\w-]+)/g)) assert.ok(unique.has(ref),ref)
  }
})
