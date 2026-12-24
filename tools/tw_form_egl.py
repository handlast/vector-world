# Diagnostic Mesa GLES3 readback of the preview GPU geometry plus GLSL; not a browser or native GPU timing.
import os,sys,ctypes as c, json, numpy as np
from PIL import Image
L=c.CDLL('libEGL.so.1');G=c.CDLL('libGLESv2.so.2')
P=c.c_void_p;I=c.c_int;U=c.c_uint;F=c.c_float;B=c.c_ubyte;S=c.c_char_p
def fn(d,name,rest,*args):
 f=getattr(d,name);f.restype=rest;f.argtypes=list(args);return f
def E(n,r,*a):return fn(L,'egl'+n,r,*a)
def gl(n,r,*a):return fn(G,'gl'+n,r,*a)
def ia(*a):return (I*len(a))(*a)
d=E('GetPlatformDisplay',P,U,P,P)(0x31DD,None,None); x,y=I(),I()
assert E('Initialize',U,P,P,P)(d,c.byref(x),c.byref(y))
cfg=P();num=I();assert E('ChooseConfig',U,P,P,P,I,P)(d,ia(0x3033,1,0x3040,64,0x3024,8,0x3023,8,0x3022,8,0x3025,24,0x3038),c.byref(cfg),1,c.byref(num)) and num.value
w,h=800,500
surf=E('CreatePbufferSurface',P,P,P,P)(d,cfg,ia(0x3057,w,0x3056,h,0x3038));ctx=E('CreateContext',P,P,P,P,P)(d,cfg,None,ia(0x3098,3,0x3038))
assert surf and ctx and E('MakeCurrent',U,P,P,P,P)(d,surf,surf,ctx)
print('GL renderer:',gl('GetString',S,U)(0x1F01))
scene=json.load(open(sys.argv[1] if len(sys.argv)>1 else 'egl-ab.json'))
def shader(kind,prefix,src):
 id=gl('CreateShader',U,U)(kind);s=S((prefix+src).encode())
 gl('ShaderSource',None,U,I,P,P)(id,1,c.byref(s),None);gl('CompileShader',None,U)(id);ok=I();gl('GetShaderiv',None,U,U,P)(id,0x8B81,c.byref(ok))
 if not ok.value:
  buf=c.create_string_buffer(8192);gl('GetShaderInfoLog',None,U,I,P,P)(id,8192,None,buf);raise Exception(buf.value)
 return id
def draw(q):
 defines=''.join('#define '+k+' '+str(v)+'\n' for k,v in q['defines'].items())
 v=shader(0x8B31,'#version 300 es\nprecision highp float; precision highp int;\n#define attribute in\n#define varying out\nin vec3 position, normal;uniform mat4 projectionMatrix,viewMatrix; uniform vec3 cameraPosition;\n'+defines,q['vertex'])
 f=shader(0x8B30,'#version 300 es\nprecision highp float; precision highp int;\n#define varying in\nout vec4 pc_fragColor;\n#define gl_FragColor pc_fragColor\nuniform vec3 cameraPosition;\n#define texture2D texture\n'+defines,q['fragment'])
 p=gl('CreateProgram',U)()
 for s in [v,f]:gl('AttachShader',None,U,U)(p,s)
 gl('LinkProgram',None,U)(p);ok=I();gl('GetProgramiv',None,U,U,P)(p,0x8B82,c.byref(ok))
 assert ok.value
 gl('UseProgram',None,U)(p)
 def loc(s):return gl('GetUniformLocation',I,U,S)(p,s.encode())
 for s,m in [('projectionMatrix',scene['P']),('viewMatrix',scene['V'])]:gl('UniformMatrix4fv',None,I,I,B,P)(loc(s),1,0,(F*16)(*m))
 gl('Uniform3f',None,I,F,F,F)(loc('cameraPosition'),*scene['cam'])
 for key,val in q['uniforms'].items():
  ix=loc(key)
  if ix<0:continue
  if key=='uFurnaceCount':gl('Uniform1i',None,I,I)(ix,val)
  elif isinstance(val,(float,int)):gl('Uniform1f',None,I,F)(ix,val)
  elif isinstance(val,list):gl('Uniform%df'%len(val),None,I,*([F]*len(val)))(ix,*val)
  elif isinstance(val,dict):
   tex=U();gl('GenTextures',None,I,P)(1,c.byref(tex));gl('BindTexture',None,U,U)(0xde1,tex.value)
   for tag,vv in [(0x2801,0x2600),(0x2800,0x2600),(0x2802,0x812f),(0x2803,0x812f)]:gl('TexParameteri',None,U,U,I)(0xde1,tag,vv)
   pixels=np.array(val['data'],dtype='B')
   gl('TexImage2D',None,U,I,I,I,I,I,U,U,P)(0xde1,0,0x1908,val['w'],val['h'],0,0x1908,0x1401,pixels.ctypes.data)
   gl('Uniform1i',None,I,I)(ix,0)
 def buffer(target,arr):
  b=U();gl('GenBuffers',None,I,P)(1,c.byref(b));gl('BindBuffer',None,U,U)(target,b.value);gl('BufferData',None,U,c.c_ssize_t,P,U)(target,arr.nbytes,arr.ctypes.data,0x88E4)
 for s,val in q['attrs'].items():
  i=gl('GetAttribLocation',I,U,S)(p,s.encode())
  if i<0:continue
  buffer(0x8892,np.array(val['data'],dtype='f'));gl('VertexAttribPointer',None,U,I,U,B,I,P)(i,val['dim'],0x1406,0,0,None);gl('EnableVertexAttribArray',None,U)(i);gl('VertexAttribDivisor',None,U,U)(i,int(val['inst']))
 buffer(0x8893,np.array(q['indices'],dtype='H'));gl('Viewport',None,I,I,I,I)(0,0,w,h)
 gl('Enable',None,U)(0x0B71);gl('Enable',None,U)(0x0B44);gl('ClearColor',None,F,F,F,F)(.094,.157,.22,1);gl('CullFace',None,U)(0x0404 if 'uOutlineExpand' in q['uniforms'] else 0x0405)
 gl('DrawElementsInstanced',None,U,I,U,P,I)(4,len(q['indices']),0x1403,None,q['n'])
for mode in ['A','B','restored']:
 gl('ClearColor',None,F,F,F,F)(.094,.157,.22,1);gl('Clear',None,U)(0x4100)
 for q in scene[mode]:draw(q)
 arr=np.zeros([h,w,4],dtype='B');gl('ReadPixels',None,I,I,I,I,U,U,P)(0,0,w,h,0x1908,0x1401,arr.ctypes.data);assert gl('GetError',U)()==0
 Image.fromarray(arr[::-1,:,:3]).save(scene['name']+'-'+mode+'.png')
