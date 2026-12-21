// Map-frame labelling only. All valuation and GeoJSON geometry use pyproj on the server.
// Inverse Transverse Mercator series for WGS84 / UTM 36N over the Karabük view.
function frameLonLat(east,north){
 const a=6378137,f=1/298.257223563,e=f*(2-f),ep=e/(1-e),k=.9996;
 const q=(1-Math.sqrt(1-e))/(1+Math.sqrt(1-e));
 const mu=north/(k*a*(1-e/4-3*e**2/64-5*e**3/256));
 const phi=mu+(1.5*q-27*q**3/32)*Math.sin(2*mu)+(21*q**2/16-55*q**4/32)*Math.sin(4*mu)
  +151*q**3/96*Math.sin(6*mu)+1097*q**4/512*Math.sin(8*mu);
 const cos=Math.cos(phi),t=Math.tan(phi),T=t*t,C=ep*cos*cos,b=1-e*Math.sin(phi)**2;
 const d=(east-500000)*Math.sqrt(b)/(k*a);
 const lat=phi-t*b/(1-e)*(d*d/2-(5+3*T+10*C-4*C*C-9*ep)*d**4/24+
  (61+90*T+298*C+45*T*T-252*ep-3*C*C)*d**6/720);
 const lon=(d-(1+2*T+C)*d**3/6+(5-2*C+28*T-3*C*C+8*ep+24*T*T)*d**5/120)/cos;
 return [33+lon*180/Math.PI,lat*180/Math.PI];
}
function frameTicks(axis,rect,view,meta,geographic){
 const {left,right,top,bottom}=rect,{ox,oy,scale}=view;
 const lo=axis?bottom:left,hi=axis?top:right;
 const cross0=axis?left:top,cross1=axis?right:bottom;
 const at=(p,cross)=>{
  const x=meta.west+((axis?cross:p)-ox)*meta.step/scale;
  const y=meta.north-((axis?p:cross)-oy)*meta.step/scale;
  return geographic?frameLonLat(x,y)[axis]:(axis?y:x);
 };
 const min=Math.min(at(lo,cross0),at(lo,cross1));
 const max=Math.max(at(hi,cross0),at(hi,cross1));
 const spacing=geographic?122:(axis?110:100);
 const raw=(max-min)*spacing/Math.abs(hi-lo);
 const order=10**Math.floor(Math.log10(raw));
 const interval=[1,1.5,2,2.5,3,4,5,6,8,10].find(v=>v*order>=raw)*order;
 const digits=geographic?Math.max(1,Math.min(6,Math.ceil(-Math.log10(order))+(Number.isInteger(interval/order)?0:1))):0;
 const ticks=[];
 for(let n=Math.ceil(min/interval);n<=Math.floor(max/interval);n++){
  const value=n*interval;
  const label=geographic?value.toFixed(digits)+'°'+(axis?'N':'E'):String(Math.round(value));
  const points=[];
  for(let j=0;j<=8;j++){
   const cross=cross0+(cross1-cross0)*j/8;
   let p=lo+(hi-lo)*(value-at(lo,cross))/(at(hi,cross)-at(lo,cross));
   if(geographic){
    const correction=(at(p,cross)-value)/(at(p+1,cross)-at(p,cross));
    p-=correction;
   }
   points.push(axis?[cross,p]:[p,cross]);
  }
  ticks.push({label,points,value});
 }
 return ticks;
}
function drawFrame(w,h,rect){
 const {left,right,top,bottom}=rect;
 const geo=$('frameUnits').value==='degrees';
 const axes=[0,1].map(axis=>frameTicks(axis,rect,view,m,geo));
 ctx.save();
 if($('graticule').checked){
  ctx.save();ctx.beginPath();ctx.rect(left,top,right-left,bottom-top);ctx.clip();
  ctx.setLineDash([7,7]);ctx.beginPath();
  for(const {points} of axes.flat()){
   ctx.moveTo(...points[0]);
   for(const pt of points.slice(1))ctx.lineTo(...pt);
  }
  ctx.lineWidth=3;ctx.strokeStyle='rgba(255,255,255,.54)';ctx.stroke();
  ctx.lineWidth=1.4;ctx.strokeStyle='rgba(14,44,57,.54)';ctx.stroke();ctx.restore();
 }
 ctx.fillStyle='#f8faf9';ctx.fillRect(0,0,w,top);ctx.fillRect(0,bottom,w,h-bottom);
 ctx.fillRect(0,top,left,bottom-top);ctx.fillRect(right,top,w-right,bottom-top);
 ctx.strokeStyle='#355363';ctx.fillStyle='#163243';ctx.lineWidth=2;ctx.strokeRect(left,top,right-left,bottom-top);
 ctx.font='600 21px Arial';ctx.textAlign='center';ctx.textBaseline='middle';
 for(let axis=0;axis<2;axis++){
  for(const {label,points} of axes[axis]){
   for(const side of [0,1]){
    const [x,y]=points[side?8:0],sign=side?1:-1;
    const half=ctx.measureText(label).width/2+3;
    if(axis?(y-half<top||y+half>bottom):(x-half<left||x+half>right))continue;
    ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(x+(axis?sign*9:0),y+(axis?0:sign*9));ctx.stroke();
    ctx.save();ctx.translate(x+(axis?sign*25:0),y+(axis?0:sign*25));
    if(axis)ctx.rotate(side?Math.PI/2:-Math.PI/2);
    ctx.fillText(label,0,0);ctx.restore();
   }
  }
 }
 ctx.fillStyle='#163243';ctx.font='bold 20px Arial';
 ctx.fillText('N',left/2,12);ctx.fillText('↑',left/2,31);
 ctx.restore();
}
$('frameUnits').onchange=paint;
$('graticule').onchange=paint;
