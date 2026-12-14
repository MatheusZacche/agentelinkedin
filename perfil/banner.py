# Gera perfil/banner.png (1584x396) a partir de perfil/banner-foto.png
from PIL import Image, ImageDraw, ImageFont, ImageOps
W,H=1584,396
src=ImageOps.mirror(Image.open("perfil/banner-foto.png").convert("RGB"))
s=W/src.width; src=src.resize((W,round(src.height*s)),Image.LANCZOS)
top=int(src.height*0.20); img=src.crop((0,top,W,top+H))
# overlay escuro da esquerda pra direita
ov=Image.new("RGBA",(W,H)); d=ImageDraw.Draw(ov)
for x in range(W):
    t=x/W
    a=int(225*(1-(t/0.72)**2)) if t<0.72 else 0
    d.line([(x,0),(x,H)],fill=(6,18,36,max(a,0)))
img=Image.alpha_composite(img.convert("RGBA"),ov)
d=ImageDraw.Draw(img)
F="C:/Windows/Fonts/"
fb=ImageFont.truetype(F+"segoeuib.ttf",48)
fl=ImageFont.truetype(F+"segoeuisl.ttf",25)
fs=ImageFont.truetype(F+"seguisb.ttf",19)
x0=420
d.text((x0,62),"Transporte e logística",font=fb,fill=(255,255,255))
d.text((x0,118),"com dados",font=fb,fill=(242,163,58))
d.text((x0,190),"Do fornecedor ao CD, com automação",font=fl,fill=(214,224,236))
d.rectangle([x0,240,x0+56,243],fill=(242,163,58))
d.text((x0,254),"zacche.matheus@gmail.com",font=fs,fill=(225,232,240))
img.convert("RGB").save("perfil/banner.png",quality=95)
