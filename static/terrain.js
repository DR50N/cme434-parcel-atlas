// Karabük • independent WebGL 2 surface viewer. No network access or third-party code.
// The scene is projected in metres, EPSG:32636. Local u goes east and v goes south.
// The 30 m Copernicus DSM provides geometry, never a predictor or a parcel boundary.
// See data/display/NOTICE.md for the surface, imagery and attribution terms.
(() => {
  "use strict";
  const SIDE = 96000, LEFT = 421000, TOP = 4608000, SIZE = 3200, PITCH = 30;
  const GRID_COLUMNS = 563, GRID_ROWS = 550;
  const rad = Math.PI / 180;
  const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);
  const header = `#version 300 es
    precision highp float;
    precision highp int;
    precision highp sampler2D;
    precision highp usampler2D;
    precision highp isampler2D;
  `;
  // Row strips share their vertices. The nearest 30 m centre is (15,15).
  // The same diagonal and sampling step are used by the analytical ray picker.
  const projection = `
    uniform sampler2D reliefMap;
    uniform vec3 focus;
    uniform vec4 angles;
    uniform vec2 frame;
    uniform float exaggeration;
    uniform int stride;
    float heightAt(ivec2 ij) {
      vec2 pair = texelFetch(reliefMap,clamp(ij*stride,ivec2(0),ivec2(3199)),0).rg;
      return dot(pair,vec2(6528.0,25.5));
    }
    float surface(vec2 pos) {
      vec2 ij=(pos-15.)/(30.*float(stride));
      ivec2 origin=ivec2(floor(ij));
      vec2 f=fract(ij);
      float b=heightAt(origin+ivec2(1,0)), c=heightAt(origin+ivec2(0,1));
      if (f.x+f.y<=1.) return (1.-f.x-f.y)*heightAt(origin)+b*f.x+c*f.y;
      return (f.x+f.y-1.)*heightAt(origin+1)+b*(1.-f.y)+c*(1.-f.x);
    }
    vec4 project(vec2 pos, float z) {
      vec2 delta=pos-focus.xy;
      float right=dot(delta,angles.xy);
      float forward=dot(delta,vec2(angles.y,-angles.x));
      float up=(z-focus.z)*exaggeration;
      return vec4(frame*vec2(right,forward*angles.z+up*angles.w),
                  (forward*angles.w-up*angles.z)/200000.,1.);
    }
  `;
  const vertex = header + projection + `
    uniform ivec2 start;
    uniform int pass;
    layout (location=0) in vec3 wall;
    out vec2 ground;
    out float edge;
    void main() {
      edge=0.;
      if (pass==1) {
        ground=wall.xy;
        edge=wall.z;
        gl_Position=project(ground,edge<0.5 ? surface(ground) : 0.);
      } else if (pass==2) {
        // A cartographic drop shadow beneath the cut surface, outside the map.
        ground=vec2(float(gl_VertexID&1),float(gl_VertexID>>1))*110000.-7000.;
        gl_Position=project(ground,-1.);
      } else {
        ivec2 ij = start + ivec2(gl_VertexID>>1,gl_InstanceID+(gl_VertexID&1));
        ground=vec2(ij*stride)*30.+15.;
        gl_Position=project(ground,heightAt(ij));
      }
    }
  `;
  const fragment = header + `
    in vec2 ground;
    in float edge;
    uniform int pass;
    uniform int mode;
    uniform float opacity;
    uniform float exaggeration;
    uniform float cellPixels;
    uniform vec3 swatches[14];
    uniform vec3 background;
    uniform sampler2D reliefMap;
    uniform sampler2D boundaryMap;
    uniform sampler2D sentinel;
    uniform sampler2D detail;
    uniform vec3 crop;
    uniform highp usampler2D classes;
    uniform highp isampler2D course;
    out vec4 outColor;
    void main() {
      vec2 uv=ground/96000.;
      if (pass==2) {
        float shade=textureLod(boundaryMap,uv-vec2(.004,.008),5.2).r;
        float wide=textureLod(boundaryMap,uv-vec2(.004,.015),6.7).r;
        outColor=vec4(background*(1.-.32*shade-.25*wide),1.);
        return;
      }
      if (pass==1) {
        // Translucency is deliberately avoided. This plinth is not geology.
        outColor=vec4(mix(vec3(.47,.55,.56),vec3(.16,.24,.27),edge),1.);
        return;
      }
      if (any(lessThan(ground,vec2(0.))) || any(greaterThanEqual(ground,vec2(96000.)))) discard;
      if (texelFetch(boundaryMap,ivec2(floor(ground/30.)),0).r<.5) discard;
      // Height occupies rg. Interpolated and mipmapped slopes occupy ba.
      vec2 slope=(texture(reliefMap,uv).ba*255.-128.)/128.;
      vec3 normal=normalize(vec3(-slope*(1.42+.16*exaggeration),1.));
      float light=dot(normal,normalize(vec3(-.65,-.47,.67)));
      float lum=clamp(.71+.46*light,.49,1.17);
      vec3 rgb=texture(sentinel,uv).rgb;
      if(crop.z>0.) {
        vec2 xy=(ground-crop.xy)/crop.z;
        vec2 margin=min(xy,1.-xy);
        // Cross-fade only the two resolutions of the same optical image.
        // The 160 m model classes below are never part of this operation.
        float blend=smoothstep(0.,.018,min(margin.x,margin.y));
        rgb=mix(rgb,texture(detail,xy).rgb,blend);
      }
      rgb=pow(rgb,vec3(.84));
      vec3 colour;
      vec2 local=ground-vec2(2360.,3840.);
      if (mode==0 || mode==1) {
        // Price and coverage use raw discrete UTM classes, independent of the mesh LOD.
        vec2 cell=local/160.;
        vec2 footprint=max(fwidth(cell),vec2(.00001));
        ivec2 at=ivec2(floor(cell));
        uint value=0u;
        if (all(greaterThanEqual(at,ivec2(0))) && all(lessThan(at,ivec2(563,550))))
          value=texelFetch(classes,at,0).r;
        uint index=value&7u;
        float luma=dot(rgb,vec3(.2126,.7152,.0722));
        colour=mix(rgb,vec3(luma),.36)*1.07;
        if (index!=0u && (value&16u)==0u && opacity>0.) {
          int id=mode==0 ? int(index)-1 : 7+int((value&8u)!=0u);
          colour=mix(colour,swatches[id],opacity);
          // Delineate real cell edges only when the projected cells are legible.
          vec2 s=min(fract(cell),1.-fract(cell))/footprint;
          float line=(1.-smoothstep(.12,1.0,min(s.x,s.y)))*smoothstep(22.,50.,cellPixels);
          colour=mix(colour,vec3(.08,.16,.19),.38*line);
        }
      } else if (mode==2) {
        colour=vec3(.81,.855,.82);
      } else if (mode==3) {
        ivec2 at=ivec2(floor(local/80.));
        int dm=texelFetch(course,clamp(at,ivec2(0),ivec2(1124,1099)),0).r;
        colour=swatches[9+clamp(dm/4000,0,4)];
      } else {
        colour=rgb;
        lum=mix(1.,lum,.62);
      }
      outColor=vec4(clamp(colour*lum,0.,1.),1.);
    }
  `;

  function shaderProgram(gl) {
    const program=gl.createProgram();
    if (!program) throw Error("Unable to allocate the 3D program.");
    try {
      for (const [type, source] of [[gl.VERTEX_SHADER, vertex],[gl.FRAGMENT_SHADER, fragment]]) {
        const shader=gl.createShader(type);
        if (!shader) throw Error("Unable to allocate a terrain shader.");
        try {
          gl.shaderSource(shader,source);
          gl.compileShader(shader);
          if (!gl.getShaderParameter(shader,gl.COMPILE_STATUS)) {
            throw Error("3D shader compilation failed. "+gl.getShaderInfoLog(shader));
          }
          gl.attachShader(program,shader);
        } finally { gl.deleteShader(shader); }
      }
      gl.linkProgram(program);
      if (!gl.getProgramParameter(program,gl.LINK_STATUS)) {
        throw Error("3D rendering is unavailable. "+gl.getProgramInfoLog(program));
      }
      return program;
    } catch (e) {
      gl.deleteProgram(program);
      throw e;
    }
  }

  function colours(...groups) {
    const rows=groups.flat();
    if (rows.length!==14 || rows.some(col=>!/^#[a-f0-9]{6}$/i.test(col))) {
      throw Error("Invalid terrain legend.");
    }
    return new Float32Array(rows.flatMap(s=>s.slice(1).match(/../g).map(v=>parseInt(v,16)/255)));
  }

  // Pack unsigned decimetres without precision loss in the first two channels.
  // A blend of local and broader gradients lights the surface at different scales.
  // Only the lighting derivatives are smoothed. Elevations remain unaltered.
  function makeSurface(height) {
    const data=new Uint8Array(4*height.length);
    let low=Infinity, high=-Infinity;
    for (let i=0;i<height.length;i++) {
      const h=height[i], j=i*4;
      if (h<0) throw Error("Incomplete elevation data in this view.");
      high=Math.max(high,h);
      low=Math.min(low,h);
      data[j]=h>>8;
      data[j+1]=h&255;
      if (i<7*SIZE || i>=(SIZE-7)*SIZE || i%SIZE<7 || i%SIZE>SIZE-8) {
        data[j+2]=data[j+3]=128;
        continue;
      }
      const dx=(height[i+1]-height[i-1])*.44+(height[i+3]-height[i-3])*.12+(height[i+7]-height[i-7])*(.2/7);
      const dy=(height[i+SIZE]-height[i-SIZE])*.44+(height[i+3*SIZE]-height[i-3*SIZE])*.12+
               (height[i+7*SIZE]-height[i-7*SIZE])*(.2/7);
      data[j+2]=clamp(Math.round(128+128*dx/600),0,255);
      data[j+3]=clamp(Math.round(128+128*dy/600),0,255);
    }
    return {data,low:low/10-1,high:high/10+1};
  }

  // Extrude the perimeter of the mask to zero for a clean sectional edge.
  // The side material has no attributed depth, height scale or geological content.
  function walls(mask) {
    const result=[];
    const edge=(u,v,w,h)=>{
      result.push(u,v,0, u+w,v+h,0, u,v,1, u,v,1, u+w,v+h,0, u+w,v+h,1);
    };
    for (let i=SIZE+1; i<mask.length-SIZE-1; ++i) {
      if (!mask[i]) continue;
      if (mask[i-1] && mask[i+1] && mask[i-SIZE] && mask[i+SIZE]) continue;
      const x=i%SIZE*PITCH, y=Math.floor(i/SIZE)*PITCH;
      if (!mask[i-1]) edge(x,y,0,PITCH);
      if (!mask[i+1]) edge(x+PITCH,y,0,PITCH);
      if (!mask[i-SIZE]) edge(x,y,PITCH,0);
      if (!mask[i+SIZE]) edge(x,y+PITCH,PITCH,0);
    }
    if (!result.length) throw Error("The provincial mask is missing.");
    return new Float32Array(result);
  }

  function array(value, type, length) {
    if (!(value instanceof type) || value.length!==length) throw Error("A map array is unavailable or misaligned.");
    return value;
  }

  globalThis.TerrainModel=class TerrainModel {
    constructor(canvas,input) {
      this.canvas=canvas;
      this.mask=array(input.mask,Uint8Array,SIZE*SIZE);
      this.height=array(input.height,Int16Array,SIZE*SIZE);
      const swatches=colours(input.palette,input.support,input.relief);
      const course=array(input.course,Int16Array,1125*1100);
      if (!input.colours?.width || input.colours.width!==input.colours.height) {
        throw Error("Terrain image not ready.");
      }
      const gl=canvas.getContext("webgl2",{alpha:false,depth:true,antialias:false,preserveDrawingBuffer:false});
      if (!gl || gl.isContextLost() || gl.getParameter(gl.MAX_TEXTURE_SIZE)<SIZE) {
        throw Error("3D requires WebGL 2 and support for 3200-pixel textures.");
      }
      this.gl=gl;
      this.textures=[];
      this.locations=new Map();
      this.available=false;
      try {
        this.program=shaderProgram(gl);
        gl.useProgram(this.program);
        this.paper=[.085,.155,.205];
        gl.uniform3fv(this.loc("background"),this.paper);
        gl.uniform3fv(this.loc("swatches[0]"),swatches);
        const field=makeSurface(this.height);
        this.low=field.low;
        this.high=field.high;
        this.texture("reliefMap",gl.RGBA8,gl.RGBA,gl.UNSIGNED_BYTE,SIZE,SIZE,field.data,true);
        const alpha=new Uint8Array(this.mask.length);
        for (let i=0;i<alpha.length;i++) if (this.mask[i]) alpha[i]=255;
        this.texture("boundaryMap",gl.R8,gl.RED,gl.UNSIGNED_BYTE,SIZE,SIZE,alpha,true);
        this.texture("sentinel",gl.RGBA8,gl.RGBA,gl.UNSIGNED_BYTE,0,0,input.colours,true);
        this.texture("course",gl.R16I,gl.RED_INTEGER,gl.SHORT,1125,1100,course,false);
        this.detailUnit=this.textures.length;
        this.texture("detail",gl.RGBA8,gl.RGBA,gl.UNSIGNED_BYTE,1,1,null,true);
        this.setDetail(null);
        this.gridUnit=this.textures.length;
        this.texture("classes",gl.R8UI,gl.RED_INTEGER,gl.UNSIGNED_BYTE,GRID_COLUMNS,GRID_ROWS,null,false);
        const sides=walls(this.mask);
        this.wallCount=sides.length/3;
        this.edges=gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER,this.edges);
        gl.bufferData(gl.ARRAY_BUFFER,sides,gl.STATIC_DRAW);
        gl.vertexAttribPointer(0,3,gl.FLOAT,false,0,0);
        gl.clearColor(...this.paper,1);
        gl.enable(gl.DEPTH_TEST);
        gl.depthFunc(gl.LEQUAL);
        this.check();
      } catch (e) {
        this.dispose();
        throw e;
      }
    }

    check() {
      if (!this.gl || this.gl.isContextLost() || this.gl.getError()!==this.gl.NO_ERROR) {
        throw Error("Terrain graphics are unavailable. Switch to the 2D map.");
      }
    }

    loc(name) {
      if (!this.locations.has(name)) this.locations.set(name,this.gl.getUniformLocation(this.program,name));
      return this.locations.get(name);
    }

    texture(name,internal,format,type,width,height,data,mipmap) {
      const gl=this.gl, unit=this.textures.length;
      const id=gl.createTexture();
      if (!id) throw Error("Terrain texture unavailable.");
      this.textures.push(id);
      gl.activeTexture(gl.TEXTURE0+unit);
      gl.bindTexture(gl.TEXTURE_2D,id);
      gl.pixelStorei(gl.UNPACK_ALIGNMENT,1);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL,false);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,mipmap?gl.LINEAR:gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,mipmap?gl.LINEAR_MIPMAP_LINEAR:gl.NEAREST);
      if (width) gl.texImage2D(gl.TEXTURE_2D,0,internal,width,height,0,format,type,data);
      else gl.texImage2D(gl.TEXTURE_2D,0,internal,format,type,data);
      if (mipmap) gl.generateMipmap(gl.TEXTURE_2D);
      gl.uniform1i(this.loc(name),unit);
      this.check();
    }

    updateGrid(bytes) {
      array(bytes,Uint8Array,GRID_ROWS*GRID_COLUMNS);
      const gl=this.gl;
      this.check();
      gl.activeTexture(gl.TEXTURE0+this.gridUnit);
      gl.bindTexture(gl.TEXTURE_2D,this.textures[this.gridUnit]);
      gl.texSubImage2D(gl.TEXTURE_2D,0,0,0,GRID_COLUMNS,GRID_ROWS,gl.RED_INTEGER,gl.UNSIGNED_BYTE,bytes);
      this.check();
      this.available=true;
    }

    // Optional full-resolution optical crop, in absolute grid coordinates.
    // Call draw() after changing the image. The caller may close an ImageBitmap
    // once setDetail returns. No analytical state is read or changed here.
    setDetail(image,west,north,side) {
      this.check();
      const gl=this.gl;
      gl.useProgram(this.program);
      gl.uniform3f(this.loc("crop"),0,0,0);
      gl.activeTexture(gl.TEXTURE0+this.detailUnit);
      gl.bindTexture(gl.TEXTURE_2D,this.textures[this.detailUnit]);
      if (!image) {
        gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,null);
        return;
      }
      const width=image.naturalWidth||image.width, height=image.naturalHeight||image.height;
      if (![west,north,side].every(Number.isFinite) || side<=0 || !width || width!==height ||
          width>gl.getParameter(gl.MAX_TEXTURE_SIZE)) {
        throw Error("The local terrain image has invalid dimensions.");
      }
      gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,gl.RGBA,gl.UNSIGNED_BYTE,image);
      gl.generateMipmap(gl.TEXTURE_2D);
      this.check();
      gl.uniform3f(this.loc("crop"),west-LEFT,TOP-north,side);
    }

    draw(camera) {
      const {x,y,span,bearing,tilt,exaggeration,opacity,layer}=camera;
      const mode={unit:0,index:0,support:1,lisa:2,terrain:3,satellite:4}[layer];
      if (![x,y,span,bearing,tilt,exaggeration,opacity,mode].every(Number.isFinite) ||
          span<=0 || tilt<0 || tilt>75 || exaggeration<1 || exaggeration>4) {
        throw Error("Invalid terrain view.");
      }
      if (mode<2 && !this.available) throw Error("Load the active model grid before drawing valuations.");
      const gl=this.gl, canvas=this.canvas;
      if (!gl || gl.isContextLost()) throw Error("3D was interrupted. Switch back to the 2D map.");
      const {width:w,height:h}=canvas.getBoundingClientRect();
      if (!(w>0 && h>0)) return;
      // Supersample the screen, not the analytical grid. Bound framebuffer memory.
      const ratio=Math.min(2,Math.sqrt(2400000/(w*h)));
      const targetWidth=Math.max(1,Math.round(w*ratio)), targetHeight=Math.max(1,Math.round(h*ratio));
      if (canvas.width!==targetWidth || canvas.height!==targetHeight) {
        canvas.width=targetWidth; canvas.height=targetHeight;
      }

      const cb=Math.cos(bearing*rad), sb=Math.sin(bearing*rad);
      const ct=Math.cos(tilt*rad), st=Math.sin(tilt*rad);
      const px=Math.min(w,h)/span;
      const cx=x-LEFT, cy=TOP-y;
      // Crop the mesh to the visible footprint plus the largest possible vertical displacement.
      // This step decimates the geometry only. Per-fragment material grids are always native.
      const halfWidth=w/(2*px);
      const halfDepth=(h/(2*px)+st*exaggeration*(this.high-this.low))/ct;
      const dx=Math.abs(cb)*halfWidth+Math.abs(sb)*halfDepth;
      const dy=Math.abs(sb)*halfWidth+Math.abs(cb)*halfDepth;
      const limits=[Math.max(0,cx-dx),Math.max(0,cy-dy),Math.min(SIDE,cx+dx),Math.min(SIDE,cy+dy)];
      const area=Math.max(0,limits[2]-limits[0])*Math.max(0,limits[3]-limits[1]);
      const budget=w<650 ? 112000 : 230400;
      const stride=Math.max(1,Math.ceil(Math.sqrt(area/budget)/PITCH));
      this.meshStep=PITCH*stride;
      this.step=stride;
      const cz=this.elevation(cx,cy);
      this.view={cx,cy,cz,w,h,px,cb,sb,ct,st,exaggeration};
      const [i,j,r,b]=limits.map((m,k)=>k<2?Math.floor((m-15)/this.meshStep)-1:Math.ceil((m-15)/this.meshStep)+1);
      gl.viewport(0,0,gl.drawingBufferWidth,gl.drawingBufferHeight);
      gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
      gl.useProgram(this.program);
      gl.uniform3f(this.loc("focus"),cx,cy,cz);
      gl.uniform4f(this.loc("angles"),cb,sb,ct,st);
      gl.uniform2f(this.loc("frame"),2*px/w,2*px/h);
      gl.uniform1f(this.loc("exaggeration"),exaggeration);
      gl.uniform1f(this.loc("opacity"),clamp(opacity,0,1));
      gl.uniform1f(this.loc("cellPixels"),px*160);
      gl.uniform1i(this.loc("stride"),stride);
      gl.uniform1i(this.loc("mode"),mode);
      gl.uniform2i(this.loc("start"),i,j);
      const pass=this.loc("pass");
      if (tilt>1) {
        gl.uniform1i(pass,2);
        gl.drawArrays(gl.TRIANGLE_STRIP,0,4);
        gl.enableVertexAttribArray(0);
        gl.uniform1i(pass,1);
        gl.drawArrays(gl.TRIANGLES,0,this.wallCount);
        gl.disableVertexAttribArray(0);
      }
      gl.uniform1i(pass,0);
      if (r>i && b>j) gl.drawArraysInstanced(gl.TRIANGLE_STRIP,0,2*(r-i+1),b-j);
    }

    inside(u,v) {
      return u>=0 && v>=0 && u<SIDE && v<SIDE &&
        !!this.mask[Math.floor(v/PITCH)*SIZE+Math.floor(u/PITCH)];
    }

    // Barycentric evaluation of the *displayed* triangle, not an independent DEM read.
    elevation(u,v) {
      const x=(u-15)/this.meshStep, y=(v-15)/this.meshStep, stride=this.step;
      const i=Math.floor(x), j=Math.floor(y), fx=x-i, fy=y-j;
      const a=clamp(i*stride,0,SIZE-1), b=clamp((i+1)*stride,0,SIZE-1);
      const c=clamp(j*stride,0,SIZE-1)*SIZE, d=clamp((j+1)*stride,0,SIZE-1)*SIZE;
      const h=this.height;
      if (fx+fy<=1) return ((1-fx-fy)*h[c+a]+fx*h[c+b]+fy*h[d+a])/10;
      return ((fx+fy-1)*h[d+b]+(1-fy)*h[c+b]+(1-fx)*h[d+a])/10;
    }

    project(x,y) {
      const u=x-LEFT, v=TOP-y;
      if (!this.view || !this.inside(u,v)) return null;
      const {cx,cy,cz,w,h,px,cb,sb,ct,st,exaggeration}=this.view;
      const right=(u-cx)*cb+(v-cy)*sb;
      const forward=(u-cx)*sb-(v-cy)*cb;
      const sx=w/2+px*right;
      const sy=h/2-px*(ct*forward+st*exaggeration*(this.elevation(u,v)-cz));
      if (sx<0 || sy<0 || sx>w || sy>h) return null;
      return {x:sx,y:sy};
    }

    pick(sx,sy) {
      if (!this.view) return null;
      const {cx,cy,cz,w,h,px,cb,sb,ct,st,exaggeration}=this.view;
      if (sx<0 || sy<0 || sx>w || sy>h || !Number.isFinite(sx+sy)) return null;
      // Inverse orthographic ray. Split exactly at each column, row and triangle
      // diagonal crossing. Within a triangle, ray minus surface is linear.
      const right=(sx-w/2)/px, up=(h/2-sy)/px;
      const f=(up-st*exaggeration*(this.high-cz))/ct;
      const length=st*exaggeration*(this.high-this.low)/ct;
      const u=cx+cb*right+sb*f, v=cy+sb*right-cb*f;
      const du=sb*length, dv=-cb*length;
      const cuts=[1], pitch=this.meshStep;
      function split(a,d) {
        const low=Math.min(a,a+d), high=Math.max(a,a+d);
        for (let i=Math.floor(low)+1;i<high;i++) cuts.push((i-a)/d);
      }
      split((u-15)/pitch,du/pitch);
      split((v-15)/pitch,dv/pitch);
      split((u+v-30)/pitch,(du+dv)/pitch);
      // Also split at the 30 m mask edges so a vertical cut face is never
      // interpreted as a point on the terrain behind it.
      split(u/PITCH,du/PITCH);
      split(v/PITCH,dv/PITCH);
      cuts.sort((a,b)=>a-b);
      let t0=0, d0=this.high-this.elevation(u,v);
      for (const t1 of cuts) {
        const d1=this.high+t1*(this.low-this.high)-this.elevation(u+t1*du,v+t1*dv);
        const mid=(t0+t1)/2;
        if (t1>t0 && d0<0 && this.inside(u+mid*du,v+mid*dv)) return null;
        if (d0>=0 && d1<=0) {
          const t=d1===d0 ? t0 : t0+(t1-t0)*d0/(d0-d1);
          const x=u+t*du, y=v+t*dv;
          if (this.inside(x,y)) return {x:LEFT+x,y:TOP-y,z:this.elevation(x,y)};
        }
        t0=t1;
        d0=d1;
      }
      return null;
    }

    dispose() {
      if (!this.gl) return;
      const gl=this.gl;
      if (!gl.isContextLost()) {
        gl.useProgram(null);
        if (this.program) gl.deleteProgram(this.program);
        for (const t of this.textures) gl.deleteTexture(t);
        if (this.edges) gl.deleteBuffer(this.edges);
      }
      this.gl=this.mask=this.height=this.view=this.program=this.edges=null;
      this.textures.length=0;
    }
  };
})();
