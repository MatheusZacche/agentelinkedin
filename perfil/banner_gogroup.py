# Recria o banner oficial do Gogroup em 1584x396 com traço limpo.
# Sobe 2x a altura final, troca cada pixel pela cor mais próxima da paleta
# (azul, off-white, preto) e reduz com antialias.
import sys
from PIL import Image, ImageFilter
src=Image.open(sys.argv[1]).convert("RGB")
W,H=1584,396; K=3
big_h=H*K; s=big_h/src.height
big=src.resize((round(src.width*s),big_h),Image.BICUBIC).filter(ImageFilter.GaussianBlur(0.8*K))
left=(big.width-W*K)//2
big=big.crop((left,0,left+W*K,big_h))
pal=Image.new("P",(1,1))
cols=[(0,69,181),(250,245,241),(10,10,10)]
pal.putpalette(sum(cols,())+(0,0,0)*(256-len(cols)))
q=big.quantize(palette=pal,dither=Image.Dither.NONE).convert("RGB")
q.resize((W,H),Image.LANCZOS).save(sys.argv[2],quality=95)
