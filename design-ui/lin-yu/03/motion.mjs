// 林羽 03 · 六秒循环。时间单位为秒，坐标沿用两幅原稿的画布。
import { between, still, n, open, portrait, standing } from './portraits.mjs'

const defs = between(still, '<defs>', '<g id="hair-flow">')
const prop = between(still, '<g id="prop"', '<g id="shirt">')
const mix = (a, b, t) => a + (b - a) * t
const clamp = x => Math.max(0, Math.min(1, x))
const ease = x => x * x * (3 - 2 * x)
const ramp = (t, a, b) => ease(clamp((t - a) / (b - a)))
const crest = (t, a, b, c) => ramp(t, a, b) - ramp(t, b, c)
const color = fill => fill[0] === '#' ? fill : `url(#${fill})`
const path = (fill, d) => `<path fill="${color(fill)}" d="${d}"/>`
const group = (pose, art) => `<g transform="${pose}">${art}</g>`
const star = (x, y, scale, angle = 0, fill = 'white') =>
  `<use xlink:href="#lumen" fill="${fill}" transform="translate(${n(x)} ${n(y)}) rotate(${n(angle)}) scale(${n(scale)})"/>`

// 每段曲线在两幅关键姿势中有相同的节点顺序，发梢与裙角再各自跟随气流。
function curve(a, b, t, offset) {
  const pairs = /(-?\d+) (-?\d+)/g
  const other = b.matchAll(pairs)
  return a.replace(pairs, (_, ax, ay) => {
    const [, bx, by] = other.next().value
    const x = mix(+ax, +bx, t), y = mix(+ay, +by, t)
    const [u, v] = offset ? offset(x, y, +ax, +ay) : [x, y]
    return `${n(u)} ${n(v)}`
  })
}

export const duration = 6
export const standingDuration = 3.5

// 站姿与运动共用开合时序。眼睑不驱动头部旋转。
const gaze = t => open * (ramp(t, 0.73, 0.954) - ramp(t, 2.65, 2.824))

export function standingFrame(time) {
  const art = standing(gaze(time % standingDuration))
  return art.replace(/width="1090" height="1210" viewBox="[^"]+"/,
    'width="1440" height="1080" viewBox="91 -53 660 495"')
    .replace('</defs>', '</defs><rect x="91" y="-53" width="660" height="495" fill="#e3ebfc"/>')
}

function gesture(t) {
  const phase = clamp((t - 2.33) / 2.28)
  const air = 4 * phase * (1 - phase)
  const crouch = crest(t, 1.78, 2.15, 2.45)
  const land = crest(t, 4.52, 4.78, 5.39)
  const weight = crouch + land
  const reach = ramp(t, 2.04, 3.2) - ramp(t, 3.73, 4.87)
  const stride = ramp(t, 2.3, 3.24) - ramp(t, 3.77, 4.61)
  const lift = gaze(t)
  const beat = Math.sin(Math.PI * t / 3)
  const tilt = -3.6 * weight + 2.5 * Math.sin(2 * Math.PI * phase) + 0.8 * beat
  const sway = 11 * Math.sin(2 * Math.PI * t / 3) + 43 * Math.sin(2 * Math.PI * phase) + 16 * weight
  return { t, phase, reach, stride, air, weight, tilt, lift, sway, beat }
}

function hair({ reach: k, sway, beat, tilt, weight }) {
  function wave(x, y, ax, ay) {
    // 落地低头时让后发根随颅顶下沉。
    if (ax === 490 && ay === 26) return [x - weight * 16, y + weight * 17 - 5 * beat]
    const f = clamp((ax - 480) / 485) ** 1.4
    const left = clamp((300 - ax) / 180) * clamp((ay - 190) / 200) * (1 - k)
    return [x + f * sway * 0.48 + left * beat * 16, y + f * sway + left * sway * 0.38]
  }
  const locks = (fill, a, b) => path(fill, curve(a, b, k, wave))
  // 耳前短发先被风带向耳后，再由长发接住轮廓。
  const side = (fill, a, b) => path(fill, curve(a, b, ramp(k, 0, 0.603), (x, y, ax, ay) =>
    wave(x + 306 * k + tilt * 2.6 * clamp((165 - ay) / 39), y + 59 * k, ax, ay)))
  const back =
    side('#133bc8',
      'M264 175 C242 267 152 332 145 455 Q207 398 306 369 Q380 340 419 237Z',
      'M382 98 C375 111 393 115 409 100 Q424 112 443 106 Q452 119 466 142Z') +
    side('#0c102c',
      'M243 126 C232 242 121 245 104 403 Q177 358 222 286 C203 330 162 378 161 427 Q256 373 333 301 L377 269 L370 152 Q330 66 286 88Z',
      'M311 110 C323 120 349 143 366 122 Q345 118 344 113 C347 120 368 132 379 129 Q365 110 364 101 L399 109 L384 105 Q357 66 326 85Z') +
    locks('quill',
      'M419 237 C524 494 745 728 926 500 Q853 553 717 427 C820 492 941 481 982 325 C803 483 638 219 470 70Z',
      'M1044 249 C1242 222 1414 -14 1648 220 Q1563 132 1496 111 C1385 79 1263 131 1136 156 C1030 187 932 169 829 119Z') +
    locks('ink',
      'M377 269 C542 488 724 651 926 500 C769 535 757 438 657 340 C836 482 954 437 982 325 C801 476 638 141 490 26 Q409 40 303 69 C287 115 315 201 368 241 Q397 262 407 267 Q394 269 377 269Z',
      'M1044 249 C1288 244 1410 15 1648 220 C1517 14 1380 100 1244 135 C1337 98 1402 51 1437 -8 C1218 152 943 9 705 46 Q612 82 554 169 C554 261 661 241 822 302 Q957 337 1168 241 Q1104 259 1044 249Z') +
    locks('sky',
      'M567 281 C704 345 711 557 880 512 Q767 566 653 401 L682 417 Q617 306 567 281Z',
      'M843 203 C1037 235 1123 118 1227 135 Q1198 141 1080 209 L1118 178 Q930 241 843 203Z')
  const front = locks('#0e1332',
    'M254 160 C270 296 376 290 254 416 C330 295 213 326 254 160 M506 195 C506 335 699 333 721 563 C638 368 460 366 506 195Z',
    'M565 176 C555 262 599 319 712 382 C591 350 542 281 565 176 M818 250 C1030 377 1185 139 1390 243 C1202 184 971 432 818 250Z')
  return { back, front }
}


// 前后脚各有独立的踝轴。膝盖压低时，脚底的屏幕高度保持在地面上。
function legs({ stride: s, reach: k, weight }) {
  function leg(rear) {
    const ink = rear ? '#212751' : '#0e1332'
    const angle = (rear ? -72 : -33) * s
    const size = 1 + (rear ? 0.28 : 0.1) * s
    const ankleX = 459 * k + (rear ? 519 + 380 * s : 368 + 42 * s)
    const ankleY = 1010 - 72 * weight - (rear ? 193 : 153) * s
    const foot = art => group(`translate(${n(ankleX)} ${n(ankleY)}) rotate(${n(angle)}) scale(${n(size)})`, art)
    const ankle = dx => [ankleX + dx * size * Math.cos(angle * Math.PI / 180),
                         ankleY + dx * size * Math.sin(angle * Math.PI / 180)]
    const p = (x, y) => `${n(x)} ${n(y)}`
    const joint = (x, y, u, v, bend = 0) =>
      p(459 * k + mix(x, u - 459, s) - bend * weight, mix(y, v, s) - bend * weight * 0.45)
    const knee = (x, y, u, v) => joint(x, y, u, v, rear ? 56 : 99)
    const a = p(...ankle(-31)), b = p(...ankle(31))
    const calf = rear ?
      `M${joint(403, 554, 939, 629)} L${joint(510, 543, 989, 505)} Q${knee(520, 752, 1111, 641)} ${joint(520, 785, 1278, 743, 47)} L${b} L${a} Q${knee(434, 823, 1170, 792)} ${knee(422, 761, 1094, 732)}Z` :
      `M${joint(452, 539, 939, 561)} L${joint(524, 583, 972, 618)} L${knee(489, 808, 804, 613)} Q${joint(404, 940, 865, 729, 28)} ${b} L${a} Q${joint(376, 847, 737, 751, 87)} ${knee(395, 762, 715, 682)} Q${knee(402, 710, 707, 650)} ${knee(410, 689, 731, 605)}Z`
    const boot = rear ?
      'M-31 -2 L31 -2 L36 24 L32 62 H2 L-3 48 Q-29 68 -93 58 Q-99 43 -74 34 Q-47 24 -31 -2Z' :
      'M-31 -2 L31 -2 L37 25 L33 80 H2 L-1 61 Q-35 89 -108 78 Q-115 61 -91 52 Q-52 46 -31 -2Z'
    const shine = rear ? '' : path('#36427c',
      `M${joint(388, 871, 746, 667, 65)} L${joint(409, 875, 777, 681, 65)} Q${joint(371, 928, 805, 764, 44)} ${p(...ankle(-17))} Q${joint(367, 906, 783, 767, 54)} ${joint(388, 871, 746, 667, 65)}Z`)
    return path(ink, calf) + shine + foot(path(ink, boot))
  }
  return leg(true) + leg(false)
}

function skirt({ reach: k, sway, weight, beat }) {
  const fabric = (fill, a, b) => path(fill, curve(a, b, k, (x, y, ax, ay) => {
    const hem = clamp((ay - 540) / 438)
    const tip = clamp((ax - 520) / 410) * hem
    return [x + 18 * beat * tip - 42 * weight * hem, y - 66 * weight * hem + 0.7 * sway * tip]
  }))
  const lining = fabric('veil',
    'M384 552 Q283 812 249 923 Q278 966 300 997 Q479 876 779 1050 L871 813 L495 544Z',
    'M800 531 Q726 543 664 654 Q738 773 930 734 Q1224 672 1516 812 L1511 533 L1000 495Z')
  const shell = fabric('silk',
    'M393 466 L528 432 C629 638 880 657 942 843 C800 768 777 1005 580 903 C393 806 339 849 249 923 Q327 603 393 466Z',
    'M874 506 L977 407 C1213 495 1400 250 1662 457 C1409 368 1312 782 928 630 C791 577 703 585 664 654 Q702 529 874 506Z')
  const folds = fabric('fold',
    'M476 485 Q485 758 592 909 L504 868 Q454 726 476 485Z',
    'M950 464 Q1133 579 1391 519 L1333 550 Q1203 646 950 464Z') +
    fabric('azure',
      'M516 463 C655 730 807 691 942 843 C879 809 812 846 765 885 Q583 822 516 463Z',
      'M962 430 C1147 447 1300 445 1421 405 C1294 474 1179 500 1080 485 Q1005 464 962 430Z') +
    fabric('#52caff',
      'M516 463 Q614 789 765 885 Q605 807 516 463Z',
      'M968 436 Q1280 538 1421 405 Q1295 557 968 436Z')
  const hem = fabric('sky',
    'M476 773 C625 852 800 738 942 843 Q842 888 779 1050 Q652 901 476 773Z',
    'M1078 489 C1242 578 1495 352 1662 457 Q1537 581 1516 812 Q1329 599 1078 489Z')
  return { lining, silk: hem + shell + `<clipPath id="silhouette">${shell}</clipPath><g clip-path="url(#silhouette)">${folds}</g>` }
}


function torso({ reach: k, weight }) {
  const draw = (fill, a, b) => path(fill, curve(a, b, k))
  const shirt =
    draw('#fbd7c8', 'M392 234 L455 227 L481 334 L400 352Z', 'M709 287 L787 268 L847 372 L766 389Z') +
    draw('#fffefa',
      'M393 300 L392 271 Q435 285 469 266 L476 287 C559 293 572 331 558 389 L525 455 L395 455 L382 410 Q335 334 393 300Z',
      'M692 343 L767 335 Q790 313 810 289 L832 314 C865 312 905 337 945 398 L951 456 L861 508 L804 452 Q704 446 692 343Z') +
    draw('shade',
      'M372 363 Q394 417 450 410 L432 369 L555 355 L517 445 L395 455 L382 410Z',
      'M819 316 Q827 422 902 436 L859 406 L931 421 L870 510 L804 452 L739 419Z')
  const belt =
    draw('#11122e',
      'M385 426 Q447 438 512 399 L548 460 Q486 494 392 486Z',
      'M833 482 Q913 465 937 390 L998 407 Q958 503 884 541Z') +
    draw('sky',
      'M430 474 Q432 565 388 692 L374 698 L368 684 Q419 569 430 474Z',
      'M931 496 Q1061 592 1219 560 L1227 551 L1208 552 Q1059 564 931 496Z') +
    star(430 + 501 * k, 480 + 19 * k, 1.07, 1 - 44 * k, '#90edff')
  const bow = draw('#13132e',
    'M392 339 Q366 321 359 331 L366 355 L388 346 Q385 371 354 385 Q391 379 393 346 Q405 375 425 389 L417 368 Q402 357 398 345 L422 339 L419 322Z',
    'M765 380 Q753 384 732 386 L749 401 L762 387 Q750 417 719 422 Q754 428 768 389 Q801 441 871 429 L847 423 Q803 407 772 383 L789 355 L777 366Z')
  // 以原稿的手掌为锚点。手与随身道具共用位移，道具内部始终原样引用。
  const raise = 66 * weight
  const dx = 227 * k - 30 * weight
  const dy = -49 * k - raise
  const original = group(`translate(${n(dx)} ${n(dy)})`,
    prop.replace('rotate(146)', `rotate(${n(146 + 47 * k + 5 * weight)})`))
  const sleeve = (fill, a, b) => path(fill, curve(a, b, k, (x, y, ax) => {
    const f = clamp((373 - ax) / 119)
    return [x - f * 30 * weight, y - f * raise]
  }))
  const left =
    sleeve('#fffefa',
      'M393 300 C349 303 319 344 289 403 Q218 424 197 475 L159 508 L241 563 L262 523 Q339 521 363 466 Q387 430 382 410Z',
      'M751 336 C666 308 674 413 548 425 Q493 430 477 463 L415 468 L448 560 L502 549 Q581 582 665 511 Q761 469 768 419Z') +
    sleeve('shade',
      'M159 508 L205 523 L256 523 Q226 512 197 475 Q246 506 283 450 L279 474 Q361 425 372 363 Q408 493 262 523 L241 563Z',
      'M415 468 L465 524 L502 532 Q530 536 562 525 Q603 509 629 479 L621 500 Q717 465 768 404 Q674 617 502 549 L448 560Z')
  const fingers =
    draw('#ffe9db', 'M186 530 L213 543 L204 568 Q198 579 183 571 L174 566 Q165 558 176 539Z',
                    'M414 490 L445 503 L428 534 Q421 540 414 539 L398 521 Q394 509 402 500Z') +
    draw('#f4bcaa', 'M185 539 L180 551 L180 566 L175 562 L176 547Z',
                    'M406 498 L431 509 L437 506 L426 533 L414 536Z')
  const hand = group(`translate(${n(-30 * weight)} ${n(-raise)})`, fingers)
  const palm = group(`translate(${n(-30 * weight)} ${n(-raise)})`,
    draw('#ffceb9', 'M180 526 L197 565 L212 569 L229 550 L203 526Z', 'M411 512 L415 534 L429 543 L447 535 L436 498Z'))
  return palm + original + shirt + belt + left + bow + freeArm(k) + hand
}


// 袖口随手腕先向下松开，再掠过身体右侧。两幅中间姿势保留肘部的圆弧。
function freeArm(k) {
  const i = Math.min(2, Math.floor(k * 3))
  const f = k * 3 - i
  function arc(row) {
    const a = row[i], b = row[i + 1]
    const v = (b - (row[i - 1] ?? a)) / 2
    const w = ((row[i + 2] ?? b) - a) / 2
    return n(mix(a, b, ease(f)) + f * (1 - f) * ((1 - f) * v - f * w))
  }
  function sweep(...poses) {
    const values = poses.map(d => d.match(/-?\d+/g).map(Number))
    let j = 0
    return poses[0].replace(/-?\d+/g, () => {
      const x = arc(values.map(row => row[j]))
      j++
      return x
    })
  }
  const sleeve = sweep(
    'M535 313 Q575 330 583 374 Q596 441 544 450 Q510 455 452 383 L424 372 Q443 331 466 301 L493 328 Q523 339 533 339Z',
    'M626 311 Q669 327 697 402 Q730 464 616 526 Q596 546 561 552 L542 581 Q501 558 474 513 L507 491 Q567 400 579 389Z',
    'M721 315 Q782 315 821 392 Q842 454 939 473 Q956 477 976 463 L1010 461 Q1008 501 984 545 L951 531 Q781 571 703 382Z',
    'M826 385 Q863 320 926 330 Q977 333 1037 340 Q1100 298 1178 304 L1220 276 Q1241 292 1253 351 L1201 357 Q1117 454 826 385Z')
  const shade = sweep(
    'M424 372 L465 335 L454 360 Q486 393 515 391 L502 401 Q550 425 581 397 Q570 449 539 450 Q501 450 452 383Z',
    'M474 513 L517 515 L509 529 Q553 546 604 494 L587 496 Q674 459 682 399 Q715 484 610 529 Q580 555 561 552Z',
    'M984 545 L982 507 L966 519 Q920 516 886 489 L902 514 Q787 455 716 363 Q761 489 853 512 Q898 531 951 531Z',
    'M1253 351 L1226 340 L1201 357 Q1160 391 1048 376 L1067 357 Q980 392 839 392 Q914 432 1028 396 Q1148 416 1201 357Z')
  const wristX = arc([444, 510, 994, 1233])
  const wristY = arc([326, 544, 501, 313])
  const angle = arc([0, -82, -184, -216])
  const hand = group(`translate(${wristX} ${wristY}) rotate(${angle}) translate(-444 -326)`,
    path('#ffecdf', curve(
      'M435 347 L461 314 L441 307 L422 290 L389 288 L366 310 L369 315 L397 303 L410 308 L390 317 L392 326 L406 322 L419 329Z',
      'M435 347 L460 314 L442 305 L399 281 L367 271 L338 260 L342 268 L383 299 L386 302 L370 304 L377 311 L399 314 L422 337Z', k)) +
    path('#f4bcaa', curve('M396 298 L413 302 L419 313 L407 308 L397 303 L375 313Z',
                         'M369 283 L393 291 L404 303 L383 299 L356 280 L342 268Z', k)))
  return hand + path('#fffefa', sleeve) + `<clipPath id="cuff">${path('#fff', sleeve)}</clipPath><g clip-path="url(#cuff)">${path('shade', shade)}</g>`
}

function actor(pose) {
  const { reach: k, tilt, lift, beat, weight } = pose
  const locks = hair(pose)
  const cloth = skirt(pose)
  const x = 405 + 306 * k + tilt * 1.76, y = 150 + 59 * k - 4 * beat + weight * 9
  return locks.back + cloth.lining + legs(pose) + cloth.silk + torso(pose) +
    locks.front + portrait(x, y, tilt, lift)
}


// 镜头始终等比，推近时焦点落在双眼之间，拉远后留出起跳的高度。
function camera({ t, phase, reach: k, air, weight }, close) {
  if (close) return `${n(45 + 348 * k)} ${n(-53 + 58 * k)} 832 468`
  const approach = ramp(t, 0, 1.39) - ramp(t, 1.51, 2.21)
  const full = ramp(t, 1.52, 2.32) - ramp(t, 5.08, 6)
  const height = 752 - 302 * approach + 653 * full - 178 * air
  const cx = 423 - 20 * approach + 39 * full + 459 * k - 63 * air + 75 * Math.sin(2 * Math.PI * phase - Math.PI) * air
  const cy = 300 - 131 * approach + 242 * full - 14 * air - weight * 72
  const x = n(cx - height * 8 / 9), y = n(cy - height / 2)
  return `${x} ${y} ${n(height * 16 / 9)} ${n(height)}`
}

function sky({ air, reach: k, weight, t }) {
  const ground = 1090 - 72 * weight + 289 * air
  const x = 442 + 459 * k
  const halo = group(`translate(${n(x - 86 + 338 * ramp(t, 2.1, 4.63) - 338 * ramp(t, 4.72, 6))} ${n(139 + 75 * k)})`,
    '<circle r="375" stroke-width="1.6" stroke="white" opacity=".78" fill="none"/>' +
    '<circle r="397" stroke-width="0.85" stroke="#bacbeb" fill="none"/>' +
    star(-369, 68, 0.77) + star(310, -211, 0.46) + star(-249, -280, 0.43))
  let light = ''
  for (let i = 0; i < 19; i++) {
    const a = i * 4.2 + t * Math.PI / 3
    const dx = 137 * i - 1210 + 35 * Math.cos(a) + 230 * k
    const dy = (i * 353) % 1320 - 157 + Math.sin(a) * 22
    light += star(x + dx, dy, 0.37 + Math.cos(a) * 0.24)
  }
  const reflection = group(`translate(${n(x - 442)} ${n(ground - 1090)})`,
    path('#d0dffa', 'M-132 1109 L937 1072 L486 1102Z M718 1124 L1799 1098 L882 1133Z') +
    path('#aabde6', 'M243 1091 L615 1081 L333 1096Z M412 1072 L723 1058 L521 1076Z'))
  return `<rect x="-2000" y="-700" width="5300" height="2300" fill="url(#day)"/>
    ${halo}${light}
    <path fill="#f6f9ff" d="M-2000 ${n(ground - 70)} L3000 ${n(ground - 180)} V1900 H-2000Z"/>
    ${reflection}`
}

const gradients = defs.replace('</defs>', `<linearGradient id="day" x1=".39" y1=".1" x2=".58" y2=".86">
    <stop stop-color="#cad8f9"/><stop offset=".5" stop-color="#eaf1ff"/><stop offset="1" stop-color="#dfe7fc"/>
  </linearGradient></defs>`)

export function frame(time, close = false) {
  const pose = gesture(time % duration)
  return `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="1920" height="1080" viewBox="${camera(pose, close)}">
  <title>林羽 · 抬眸与腾空</title>
  ${gradients}
  ${sky(pose)}
  ${actor(pose)}
</svg>`
}
