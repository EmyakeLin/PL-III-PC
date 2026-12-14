// Stage space is in metres. +Z points towards the training prism. All angles
// use degrees. Wrist goals are shoulder-relative. Ankles stay in stage space.
// Reuse planted ankle positions across beats. A raised rear heel rolls
// around the same toe. Travel and airtime are authored separately.
const lead=[.135,.086,.558], rear=[-.161,.086,-.323], raised=[-.178,.153,-.298];
const set = {
  hip: [.031,.921,-.006], pelvis: [1,-12,-6], torso: [-2,-12,5], head: [6,-11,8],
  right: [-.213,-.45,.163], left: [.101,-.501,-.079], blade: [143,-27,37],
  front: [.017,.086,.162], back: [-.081,.086,-.113], wind: .19, focus: 0, contact: 0,
};
const low = {
  ...set, hip:[-.048,.736,.015], pelvis:[3,-18,-4], torso:[15,-39,7], head:[-9,28,-12],
  right:[-.287,-.18,-.365], left:[.082,-.109,.438], blade:[-67,0,49],
  back:rear, front:lead, wind:.51, focus:1,
};
const drive = {
  ...low, hip:[.022,.712,.289], pelvis:[5,11,2], torso:[24,27,6], head:[-23,-37,-7],
  right:[-.005,.072,.534], left:[.241,-.121,-.461], blade:[96,-29,0],
  back:raised, wind:.96, contact:1,
};
const high = {
  ...low, hip:[-.034,.803,.117], pelvis:[-3,-11,4], torso:[-12,-21,-5], head:[17,9,9],
  right:[-.282,.387,.083], left:[.191,-.152,.439], blade:[-48,0,48],
  wind:.49,
};
const recoil = {
  ...high, hip:[-.015,.755,.076], torso:[-24,-39,18], head:[-6,31,4],
  right:[-.358,.107,.019], left:[.212,-.083,-.196], blade:[-42,0,72],
  wind:.61,
};
const finish = {
  ...drive, hip:[.069,.702,.412], pelvis:[2,24,-4], torso:[15,44,-9], head:[-9,-53,7],
  right:[.26,-.336,.32], left:[.119,-.067,-.487], blade:[109,-7,-31],
  front:[.116,.086,.761], back:[-.136,.16,-.11], wind:.48, contact:0,
};

export const poses = {
  set, low, high, drive, recoil, finish,
  sight: {...set, hip:[-.035,.866,-.058],pelvis:[0,-17,-4],head:[4,17,-6], torso:[4,-31,3],
    right:[-.23,-.177,.383],left:[.153,-.394,-.243],blade:[12,0,49],back:rear,wind:.34,focus:1},
  draw: {...low, hip:[-.025,.761,.018], right:[-.122,-.22,-.163],
    left:[.016,-.04,.382], blade:[-36,-20,60], wind:.32},
  cut: {...drive, torso:[18,12,10], head:[-17,-18,-8],
    right:[-.143,-.006,.52], blade:[76,8,35]},
  plunge: {...high,hip:[.021,.817,.207],pelvis:[0,16,0],torso:[8,27,-5],head:[-1,-37,7],
    right:[-.095,.062,.526],left:[.18,-.254,-.399],blade:[83,-17,0],
    back:raised,wind:.77,contact:1},
  cross: {...drive, torso:[11,47,-10], head:[-16,-50,6], contact:0,
    right:[.371,-.219,.311], blade:[51,45,-36], wind:.81},
  lift: {...high, torso:[-4,16,-12], head:[10,-11,7],
    right:[.027,.262,.441], blade:[39,0,-21], wind:.64},
  fall: {...finish, hip:[.023,.683,.315],front:lead,back:raised,torso:[29,21,-7],head:[-19,-24,9],
    right:[.132,-.28,.417],blade:[88,-12,6],wind:.88},
  brace: {...high, torso:[8,-4,10], head:[-6,7,-10],
    right:[.08,-.124,.428],left:[-.17,-.12,.287],blade:[6,0,-38],wind:.35},
  recover: {...low, hip:[-.06,.715,.033], torso:[26,-16,-8], head:[-13,9,13],
    right:[-.238,-.284,.221],left:[.154,-.122,-.312],blade:[96,0,28],wind:.24},
  slip: {...low,hip:[.26,.657,.018],torso:[25,28,-29], head:[-24,-22,17],
    right:[-.353,-.117,-.22],left:[.292,.13,-.314],blade:[-79,0,43],
    front:[.417,.086,.39],back:rear,wind:.84},
  pivot: {...low, hip:[.133,.781,.118], torso:[4,-56,20], head:[-2,44,-12],
    right:[-.37,.111,.193],left:[.376,-.111,.272],blade:[37,20,67],
    wind:.56},
  sweep: {...drive,torso:[11,36,7],head:[-10,-32,-8],right:[-.04,.301,.433],
    left:[.35,.065,-.344],blade:[69,-28,5],wind:.77},
  echo: {...drive,hip:[-.022,.709,.265],torso:[29,-12,14],head:[-22,11,-12],
    right:[.21,.041,.488],left:[.025,.22,-.406],blade:[85,18,6],wind:.67},
  suspend: {...high,hip:[-.03,1.233,.292],torso:[-11,-42,8],head:[25,29,-13],
    right:[-.323,.389,.026],left:[.183,-.218,.379],blade:[-42,0,31],
    back:[-.18,.646,-.244],front:[.086,.802,.549],wind:.52},
  descend: {...drive,hip:[.021,.856,.361],torso:[24,-13,13],head:[-27,3,-10],
    right:[.017,.194,.436],left:[.36,-.138,-.356],blade:[56,3,11],wind:1,
    back:[-.14,.484,-.209],front:[.116,.086,.696]},
  rest: {...set,hip:[.038,.884,.496],pelvis:[1,4,2],torso:[1,8,-4],head:[3,-14,5],
    right:[-.218,-.42,.234],left:[.165,-.466,-.141],blade:[118,6,46],
    front:finish.front,back:[-.109,.086,.277],wind:.18},
};

// Interpolate control goals and solve the limbs afterwards. Blending the
// joint positions directly would change limb lengths on every wide arc.
export function blend(a,b,u) {
  const p = {};
  for (const key of Object.keys(set)) {
    const from = a[key], to = b[key];
    p[key] = Array.isArray(from) ? from.map((v,i)=>v+(to[i]-v)*u) : from+(to-from)*u;
  }
  // When the hands sweep from back to front, a straight chord through
  // the chest would collapse the elbow. Preserve most of the reach.
  if(u>0 && u<1) for(const key of ['right','left']) {
    const length=Math.hypot(...p[key]);
    const radius=Math.hypot(...a[key])*(1-u)+Math.hypot(...b[key])*u;
    const gain=1+.67*(radius-length)/Math.max(.18,length);
    p[key]=p[key].map(value=>value*gain);
  }
  // Swinging feet lift off the floor. Matching contact points stay fixed.
  for(const key of ['front','back']) {
    const [x,y,z]=a[key], [xx,yy,zz]=b[key];
    if(Math.max(y,yy)<.21 && Math.hypot(x-xx,z-zz)>.095) {
      p[key][1]+=.119*Math.sin(Math.PI*u);
    }
  }
  return p;
}
