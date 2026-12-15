// 04 · 虚空障壁的一拍。画布向左为来光方向，地面在 y=1240。
import { still, between, n } from '../03/portraits.mjs'
import { face } from './face.mjs'

export const defs = between(still, '<defs>', '<g id="hair-flow">')
const originalProp = between(still, '<g id="prop"', '<g id="shirt">')
const ink = '#0e1332', paper = '#fffefa', skin = '#ffe9dc'
const lerp = (a,b,t) => a + (b-a)*t
const sat = t => Math.max(0, Math.min(1, t))
const ease = t => t*t*(3-2*t)
export const ramp = (v,a,b) => ease(sat((v-a)/(b-a)))
const point = (x,y) => `${n(x)} ${n(y)}`
export const move = (x,y) => `translate(${point(x,y)})`
export const group = (tf, art) => `<g transform="${tf}">${art}</g>`
const color = c => c[0]==='#' ? c : `url(#${c})`
export const fill = (c,d) => `<path fill="${color(c)}" d="${d}"/>`
export const gleam = (x,y,s,c='#fff',a=0) => `<use xlink:href="#lumen" transform="${move(x,y)} rotate(${n(a)}) scale(${n(s)})" fill="${c}"/>`

// 只在对应的衣料、发束曲线间插值。支撑脚、手腕和头部分别定位。
function trace(a,b,t,offset) {
  const coordinates = /(-?\d+) (-?\d+)/g
  const keys = b.matchAll(coordinates)
  return a.replace(coordinates, (_,u,v) => {
    const [,r,s] = keys.next().value
    const x=lerp(+u,+r,t), y=lerp(+v,+s,t)
    return offset ? point(...offset(x,y,+u,+v)) : point(x,y)
  })
}
const draw = (t,offset) => (c,a,b) => fill(c,trace(a,b,t,offset))

function skirt({load:k, wind}) {
  const panel = draw(k,(x,y,u,v)=>{
    const w = sat((u-525)/420)*sat((v-560)/310)
    return [x + 21*w*wind, y - 47*w*wind]
  })
  const back = panel('veil',
    'M369 661 Q304 799 262 1011 L314 1094 Q540 976 803 1131 L905 923 L533 731Z',
    'M373 686 Q224 735 115 875 L121 946 Q547 843 1020 1030 L1136 762 L533 643Z')
  const edge = panel('sky',
    'M526 812 C731 875 781 842 958 944 Q846 1016 803 1131 Q678 971 526 812Z',
    'M562 679 C771 775 965 630 1207 744 Q1078 841 1020 1030 Q775 858 562 679Z')
  const cloth = panel('silk',
    'M383 532 L558 514 C629 702 889 717 958 944 C806 851 781 1092 567 1000 C423 931 338 948 262 1011 Q302 735 383 532Z',
    'M386 541 L562 515 C715 635 994 505 1207 744 C983 684 936 984 587 889 C359 825 245 779 115 875 Q204 654 386 541Z')
  const folds = panel('fold',
    'M446 551 Q432 806 512 978 L439 957 Q409 767 446 551Z',
    'M454 541 Q360 679 263 814 L188 836 Q327 694 454 541Z') +
    panel('azure',
      'M542 545 C665 816 797 746 958 944 C877 902 828 935 768 981 Q606 906 542 545Z',
      'M546 532 C772 702 955 596 1207 744 C1101 724 993 794 942 826 Q745 818 546 532Z') +
    panel('#52caff',
      'M542 545 Q621 874 768 981 Q604 890 542 545Z',
      'M546 532 Q743 813 942 826 Q723 825 546 532Z')
  const top = edge + cloth + `<clipPath id="silhouette">${cloth}</clipPath><g clip-path="url(#silhouette)">${folds}</g>`
  return {back,top}
}

// 脚底在舞台坐标内单独定位。脚踝上方的曲线经过膝部，连接到裙内。
function legs({dx,dy,step,foot,load:k}) {
  function leg(rear) {
    const c=rear?'#20254a':ink
    const ax=rear?563:396-395*step, ay=(rear?1138:1158)- (rear?0:foot)
    const kx=rear?540-153*k:431-448*k-.18*foot
    const ky=rear?889+48*k:878+51*k-.74*foot
    const hip=dx+(rear?519:427), high=610+dy
    const p=(x,y)=>point(kx+x,ky+y)
    const a=(x,y)=>point(ax+x,ay+y)
    const f = (u,w)=>point(lerp(kx,ax,u)+w,lerp(ky,ay,u))
    const calf=fill(c,`M${point(hip-72,high)} L${point(hip+66,high)}
      Q${p(43,-43)} ${p(48,3)} C${f(.3,54)} ${f(.61,24)} ${a(33,1)}
      L${a(-32,1)} Q${f(.62,-29)} ${p(-47,15)}
      Q${p(-54,-11)} ${p(-45,-47)}Z`)
    const highlight = rear?'':fill('#343c77', `M${p(-34,32)} L${p(-13,37)} Q${f(.32,-34)} ${a(-20,-12)} Q${f(.32,-36)} ${p(-34,32)}Z`)
    const boot=fill(c,'M-32 -3 L29 -3 Q36 5 39 22 L35 82 H6 L4 65 Q-38 85 -115 81 Q-123 63 -93 54 Q-54 47 -32 -3Z')+
      fill(rear?'#414973':'#344177','M-29 25 Q-43 59 -96 65 Q-41 65 -29 25Z')
    return calf + highlight + group(move(ax,ay)+` rotate(${n(rear ? 0 : -foot*.14)})`,boot)
  }
  return leg(true) + leg(false)
}


function head({load:k, wind, breath, lift, focus}) {
  const tilt = 8*k
  const x=427-50*k, y=150+14*k-breath
  const anchor=move(x,y)+` rotate(${n(tilt)}) translate(-405 -150)`
  const locks=draw(k,(x,y,u,v)=>{
    const wave=sat((u-500)/455)*wind
    return [x+wave*18, y-wave*64]
  })
  const back = locks('quill',
    'M264 175 C242 267 152 332 145 455 Q207 398 306 369 Q380 340 419 237 C524 494 745 728 926 500 Q853 553 717 427 C820 492 941 481 982 325 C803 483 638 219 470 70Z',
    'M265 173 C260 203 300 230 305 259 Q324 251 358 237 Q393 235 422 220 C629 366 918 517 1125 302 Q1036 363 859 233 C965 231 1076 200 1115 71 C870 223 626 83 470 70Z') +
  locks('ink',
    'M239 121 C230 242 121 245 104 403 Q177 358 222 286 C203 330 162 378 161 427 Q256 373 333 301 L377 269 C542 488 724 651 926 500 C769 535 757 438 657 340 C836 482 954 437 982 325 C801 476 638 141 494 24 Q387 -3 303 69Z',
    'M239 121 C235 215 257 230 274 251 Q277 247 278 232 C279 245 295 251 310 258 Q333 262 349 254 L393 234 C635 307 934 462 1125 302 C924 336 953 266 783 183 C903 225 1078 182 1115 71 C898 190 683 47 475 19 Q396 9 303 69Z') +
  locks('sky',
    'M572 293 C704 345 711 557 880 512 Q767 566 653 401 L682 417 Q617 306 572 293Z',
    'M581 184 C769 174 839 347 1049 314 Q913 347 770 251 L788 253 Q647 183 581 184Z')
  const strand = locks(ink,
    'M254 160 C270 296 376 290 254 416 C330 295 213 326 254 160 M506 195 C506 335 699 333 721 563 C638 368 460 366 506 195Z',
    'M254 160 C245 246 317 296 358 323 C272 293 218 238 254 160 M506 195 C565 319 755 228 899 380 C722 266 525 350 506 195Z')
  const profile = face(lift,focus)
  return {back:group(anchor,back), front:group(anchor,profile + strand)}
}

function body({load:k, wind}) {
  const top=draw(k)
  const blouse=top('#f9d6ca',
    'M382 234 L469 213 L484 341 L403 360Z',
    'M334 240 L417 217 L458 348 L367 367Z') +
    top('blouse',
      'M391 291 Q440 309 475 283 L484 313 C583 322 614 388 559 461 L551 545 L394 547 Q333 433 352 382 L358 336 L396 321Z',
      'M347 290 Q385 321 437 295 L452 320 C524 325 570 374 548 450 L559 531 L399 565 Q307 467 314 403 L311 345 L352 330Z') +
    top('shade',
      'M349 381 Q385 471 528 435 L477 471 Q526 476 563 426 L545 543 L395 543 Q347 467 349 381Z',
      'M311 390 Q375 485 497 426 L450 472 Q506 456 543 410 L560 525 L397 554 Q309 472 311 390Z')
  const ribbon=top('#13132e',
    'M410 360 Q390 346 364 349 L371 378 L406 366 Q402 397 369 425 Q401 416 413 366 Q426 409 462 418 Q426 391 418 365 L447 380 L451 347Z',
    'M373 345 Q353 333 333 335 L338 356 L365 349 Q370 397 332 433 Q381 429 376 353 Q398 428 449 414 Q399 405 382 346 L411 349 L405 327Z')
  const sash=top('#101330',
    'M380 495 Q453 517 555 476 L572 548 Q492 580 387 561Z',
    'M367 514 Q465 523 543 464 L578 541 Q512 585 401 585Z') +
    group(move(435+6*k,554+13*k) + ` rotate(${n(6-50*k-13*wind)})`,
      fill('sky','M0 -3 Q20 108 -9 207 L-23 219 L-33 197 Q0 112 0 -3Z')) +
    gleam(435+6*k,554+13*k,1.08,'#9decff',-17*k)
  return blouse + ribbon + sash
}


function hangingArm({load:k,foot}) {
  const reach= 9*k + .61*foot
  const a=draw(k,(x,y)=>[x-reach*ramp(y,350,530),y])
  const sleeve=a(paper,
    'M386 328 Q335 315 292 475 Q219 509 196 582 L151 609 L230 664 L263 620 Q360 601 365 528 Q402 463 403 391Z',
    'M351 332 Q281 337 231 447 Q158 467 132 517 L96 540 L171 589 L201 547 Q288 558 323 481 Q393 395 394 383Z')+
    a('shade',
      'M151 609 Q188 639 249 623 Q213 606 196 582 Q230 608 286 559 L272 588 Q339 558 372 449 Q381 605 263 620 L230 664Z',
      'M96 540 Q148 572 187 553 Q139 540 132 517 Q164 547 216 492 L206 516 Q304 472 345 386 Q312 553 201 547 L171 589Z')
  const grip = fill('#ffcebb','M180 526 L197 565 L212 569 L229 550 L203 526Z') + originalProp +
    fill(skin,'M186 530 L213 543 L204 568 Q198 579 183 571 L174 566 Q165 558 176 539Z') +
    fill('#edb4a7','M185 539 L180 551 L180 566 L175 562 L176 547Z')
  return group(move(-56*k-reach,101-72*k) + ` rotate(${n(18*k)} 193 550)`,grip) + sleeve
}

// 肩头、肘弯、袖口各自经过中间姿势，手掌绕同一袖口向外翻开。
const arc = u => (a,m,b) => lerp(a,b,u)+4*u*(1-u)*(m-(a+b)/2)
export function wrist(u) {
  const at = arc(u)
  return [at(432,206,57), at(350,420,375)]
}

function openArm({arm:u}) {
  const at = arc(u)
  function sweep(a,m,b) {
    const mid=m.match(/\d+/g), end=b.match(/\d+/g)
    let i=0
    return a.replace(/\d+/g,s=>n(at(+s,+mid[i],+end[i++])))
  }
  const contour=sweep(
    'M489 347 C534 330 584 368 565 401 Q531 374 486 350 L459 308 L397 389 L444 413 Q465 483 558 495 C645 455 614 304 489 347Z',
    'M512 326 C457 338 435 410 415 416 Q328 363 260 391 L198 369 L208 470 L264 456 Q332 554 471 502 C562 483 618 339 512 326Z',
    'M451 325 C386 311 334 339 279 348 Q181 292 99 341 L57 326 L50 422 L107 415 Q163 466 299 446 C460 460 558 342 451 325Z')
  const shade=sweep(
    'M397 389 L446 347 L433 376 Q487 457 540 435 L525 450 Q575 473 607 418 Q606 487 562 500 Q476 504 444 413Z',
    'M208 470 L233 425 L242 446 Q301 476 386 463 L357 481 Q493 482 561 369 Q569 478 471 510 Q343 561 264 456Z',
    'M50 422 L82 383 L93 402 Q178 434 244 388 L226 410 Q396 408 500 361 Q447 439 299 446 Q195 473 107 415Z')
  const palm=curveHand(ramp(u,.07,.72))
  const clip=`<clipPath id="sleeve">${fill(paper,contour)}</clipPath>`
  return group(move(...wrist(u)),palm) + fill(paper,contour) +
    clip + `<g clip-path="url(#sleeve)">${fill('shade',shade)}</g>`
}

function curveHand(u) {
  const outline=trace(
    'M17 -5 L-2 -27 Q-16 -44 -36 -41 L-57 -38 L-77 -21 Q-79 -16 -73 -15 L-51 -24 L-40 -20 L-57 -11 Q-59 -7 -56 -3 L-40 -6 Q-31 -3 -27 3 L-36 7 L-35 12 L-23 12 Q-13 13 -5 21 L10 26Z',
    'M21 -9 L-3 -34 Q-4 -58 -14 -76 L-21 -90 L-27 -92 Q-31 -104 -36 -108 L-42 -106 L-33 -77 L-45 -97 Q-51 -96 -49 -88 L-40 -59 Q-44 -46 -40 -36 L-56 -53 L-63 -52 L-60 -42 Q-47 -10 -19 6 L19 25Z',u)
  return fill('#ffe5d5',outline) + fill('#efab99',trace(
    'M-67 -20 L-48 -31 L-37 -29 L-29 -21 L-45 -25Z',
    'M-40 -38 L-29 -30 L-15 -26 L-26 -27 L-35 -31Z',u))
}

export function figure(pose) {
  const cloth=skirt(pose)
  const hair=head(pose)
  const root=move(pose.dx,pose.dy)
  return group(root,hair.back + cloth.back) + legs(pose) +
    group(root,cloth.top + hangingArm(pose) + body(pose) + hair.front + openArm(pose))
}

// 后续造型稿沿用同一组衣料、站位及原始道具图层。
export { draw, trace, lerp, arc, originalProp, skirt, legs, body }
