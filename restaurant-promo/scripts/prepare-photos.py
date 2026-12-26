# usage (from restaurant-promo/): python3 scripts/prepare-photos.py <steak.jpg> <octopus.jpg>
# background only: extends the wood table above the steak photo; no food pixel is changed
from PIL import Image, ImageFilter, ImageOps
import sys, numpy as np
src, octo = sys.argv[1:3]   # steak photo, octopus photo
im=ImageOps.exif_transpose(Image.open(src)).convert('RGB'); W,H=im.size
G=np.array([38,20,16],float); EXT=1000; B=230
strip=im.crop((0,0,W,B)); flip=ImageOps.flip(strip)
top=Image.new('RGB',(W,EXT)); y=EXT; k=0
while y>0:
    y-=B; top.paste(flip if k%2==0 else strip,(0,y)); k+=1
soft=top.filter(ImageFilter.GaussianBlur(14)); t=np.asarray(top,float); s=np.asarray(soft,float)
d=(EXT-np.arange(EXT))/EXT            # 0 at the photo edge, 1 at the top
b=np.clip(d/0.12,0,1)[:,None,None]    # blur in quickly so repeats don't read
f=np.clip(d/0.62,0,1); f=(f*f*(3-2*f)*0.86)[:,None,None]
out=(t*(1-b)+s*b)*(1-f)+G*f
full=Image.new('RGB',(W,EXT+H)); full.paste(Image.fromarray(out.clip(0,255).astype('uint8')),(0,0)); full.paste(im,(0,EXT))
full.save('assets/steak-tall.jpg',quality=94,subsampling=0); print(full.size)
ImageOps.exif_transpose(Image.open(octo)).convert('RGB').save('assets/octopus.jpg',quality=95,subsampling=0)
