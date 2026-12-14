// Layout units are independent of the output resolution. A pen draws into
// the current coordinate system, including nested joints and camera rolls.
export function pen(c) {
  c.lineCap = c.lineJoin = 'round';
  function path(d,fill,stroke,width=1.8) {
    const shape=typeof d==='string' ? new Path2D(d) : d;
    if (fill) {c.fillStyle=fill;c.fill(shape);}
    if (stroke) {c.strokeStyle=stroke;c.lineWidth=width;c.stroke(shape);}
    return shape;
  }
  function line(d,color,width=1.5) {return path(d,null,color,width);}
  function round(x,y,w,h,fill,angle=0) {
    c.beginPath();
    c.ellipse(x,y,w,h,angle,0,Math.PI*2);
    c.fillStyle=fill;
    c.fill();
  }
  function gradient(g,colors) {
    colors.forEach((entry,i)=>{
      const [stop,color]=Array.isArray(entry)?entry:[i/(colors.length-1),entry];
      g.addColorStop(stop,color);
    });
    return g;
  }
  const wash=(x,y,u,v,...colors)=>gradient(c.createLinearGradient(x,y,u,v),colors);
  const glow=(x,y,r,...colors)=>gradient(c.createRadialGradient(x,y,0,x,y,r),colors);
  function star(x,y,r,color,aspect=.36) {
    c.save();
    c.translate(x,y);c.scale(r*aspect,r);
    path('M0 -1 Q.054 -.09 1 0 Q.054 .09 0 1 Q-.054 .09 -1 0 Q-.054 -.09 0 -1',color);
    c.restore();
  }
  // Ribbon centreline and width vary separately. The normal at each sample
  // keeps a tapered point even where a lock curves back on itself.
  function ribbon(points,width,fill) {
    const [x,y,a,b,d,e,f,g]=points;
    const top=[],bottom=[];
    for(let i=0;i<=36;i++) {
      const u=i/36,v=1-u;
      const px=v**3*x+3*v*v*u*a+3*v*u*u*d+u**3*f;
      const py=v**3*y+3*v*v*u*b+3*v*u*u*e+u**3*g;
      const dx=(a-x)*v*v+2*(d-a)*u*v+(f-d)*u*u;
      const dy=(b-y)*v*v+2*(e-b)*u*v+(g-e)*u*u;
      const r=width*(.68+.53*Math.sin(Math.PI*u))*(1-u**2.1)/Math.max(.01,Math.hypot(dx,dy));
      top.push([px-dy*r,py+dx*r]);
      bottom.push([px+dy*r,py-dx*r]);
    }
    const p=new Path2D();
    top.concat(bottom.reverse()).forEach(([xx,yy],i)=>i ? p.lineTo(xx,yy) : p.moveTo(xx,yy));
    p.closePath();
    return path(p,fill);
  }
  return {c,path,line,round,wash,glow,star,ribbon};
}
