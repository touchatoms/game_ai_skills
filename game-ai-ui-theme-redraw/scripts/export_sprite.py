"""Export one ordinary sprite to its source canvas. Requires Pillow."""
import argparse
from pathlib import Path
from PIL import Image, ImageOps

p = argparse.ArgumentParser(description=__doc__)
for key in ('source', 'master', 'output'):
    p.add_argument(key, type=Path)
p.add_argument('--background', action='store_true')
a = p.parse_args()
if a.output.name != a.source.name or a.output.resolve() in (a.source.resolve(), a.master.resolve()):
    p.error('Use the original filename in a separate output directory.')
ext = a.source.suffix.lower()
if ext not in ('.png', '.jpg', '.jpeg'):
    p.error('This helper supports PNG and JPEG.')
with Image.open(a.source) as raw, Image.open(a.master) as gen:
    if a.background or ext != '.png':
        if gen.convert('RGBA').getchannel('A').getextrema()[0] < 255:
            p.error('Background master must be opaque.')
        out = ImageOps.fit(gen.convert('RGB'), raw.size, method=Image.Resampling.LANCZOS)
    else:
        sprite = gen.convert('RGBA')
        alpha = sprite.getchannel('A')
        if alpha.getextrema()[0] != 0 or not alpha.getbbox():
            p.error('Supply an isolated master with genuine transparent pixels.')
        ref = raw.convert('RGBA').getchannel('A')
        box = ref.getbbox()
        if not box:
            p.error('Empty source alpha, cannot infer placement.')
        sprite = sprite.crop(alpha.getbbox()).convert('RGBa')
        w,h = box[2]-box[0],box[3]-box[1]
        sprite = ImageOps.contain(sprite,(w,h),Image.Resampling.LANCZOS).convert('RGBA')
        def center(mask):
            # Alpha-weighted pixel centers via floating point row/column means.
            def axis(im):
                weights = list(im.resize((im.width,1),Image.Resampling.BOX).getdata())
                return sum((k+0.5)*v for k,v in enumerate(weights))/sum(weights)
            f = mask.convert('F')
            return axis(f), axis(f.transpose(Image.Transpose.TRANSPOSE))
        rx,ry = center(ref)
        sx,sy = center(sprite.getchannel('A'))
        x = max(box[0],min(box[2]-sprite.width,round(rx-sx)))
        y = max(box[1],min(box[3]-sprite.height,round(ry-sy)))
        out = Image.new('RGBA',raw.size)
        out.alpha_composite(sprite,(x,y))
a.output.parent.mkdir(parents=True,exist_ok=True)
out.save(a.output, **({'quality':97,'subsampling':0} if ext != '.png' else {}))
