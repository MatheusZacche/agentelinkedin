import sys, math, random
from PIL import Image, ImageDraw, ImageFont, ImageFilter
W,H=1584,396; S=2
img=Image.new("RGB",(W*S,H*S))
d=ImageDraw.Draw(img)
c1=(9,26,48); c2=(18,58,92)
for x in range(W*S):
    t=x/(W*S)
    col=tuple(int(c1[i]+(c2[i]-c1[i])*t) for i in range(3))
    d.line([(x,0),(x,H*S)],fill=col)
# grid de pontos sutil
ov=Image.new("RGBA",img.size,(0,0,0,0)); od=ImageDraw.Draw(ov)
for gx in range(0,W*S,44*S):
    for gy in range(0,H*S,44*S):
        od.ellipse([gx-2,gy-2,gx+2,gy+2],fill=(255,255,255,22))
# rota: fornecedor -> CD
pts=[(60,345),(300,315),(540,355),(780,320),(1020,352),(1260,322),(1500,340)]
pts=[(x*S,y*S) for x,y in pts]
def bez(p0,p1,n=40):
    mx=(p0[0]+p1[0])/2
    out=[]
    for i in range(n+1):
        t=i/n
        a=(1-t)**3; b=3*(1-t)**2*t; c=3*(1-t)*t**2; e=t**3
        q1=(mx,p0[1]); q2=(mx,p1[1])
        out.append((a*p0[0]+b*q1[0]+c*q2[0]+e*p1[0], a*p0[1]+b*q1[1]+c*q2[1]+e*p1[1]))
    return out
path=[]
for i in range(len(pts)-1): path+=bez(pts[i],pts[i+1])
# tracejado
acc=0; on=True; seg=14*S
for i in range(len(path)-1):
    p,q=path[i],path[i+1]
    L=math.dist(p,q); 
    if on: od.line([p,q],fill=(242,163,58,120),width=3*S)
    acc+=L
    if acc>seg: acc=0; on=not on
for i,(x,y) in enumerate(pts):
    r=(9 if i==len(pts)-1 else 6)*S
    od.ellipse([x-r-6*S,y-r-6*S,x+r+6*S,y+r+6*S],fill=(242,163,58,35))
    od.ellipse([x-r,y-r,x+r,y+r],fill=(242,163,58,200))
img=Image.alpha_composite(img.convert("RGBA"),ov)
d=ImageDraw.Draw(img)
F="C:/Windows/Fonts/"
fb=ImageFont.truetype(F+"segoeuib.ttf",62*S)
fl=ImageFont.truetype(F+"segoeuil.ttf",30*S)
fs=ImageFont.truetype(F+"seguisb.ttf",22*S)
right=1480*S
def rt(y,txt,font,fill):
    w=d.textlength(txt,font=font); d.text((right-w,y),txt,font=font,fill=fill)
rt(70*S,"Transporte e logística com dados",fb,(255,255,255))
rt(152*S,"Do fornecedor ao CD: coleta, trânsito e recebimento",fl,(205,220,235))
# barra de destaque
d.rectangle([right-90*S,206*S,right,210*S],fill=(242,163,58))
rt(222*S,"zacche.matheus@gmail.com",fs,(242,163,58))
img=img.convert("RGB").resize((W,H),Image.LANCZOS)
img.save(sys.argv[1],quality=95)
