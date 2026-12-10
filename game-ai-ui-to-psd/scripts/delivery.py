"""Export ordinary 8-bit RGB Photoshop UI layers; verify files against the saved PSD."""
import argparse, hashlib, json, re, shutil, zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from psd_tools import PSDImage
from psd_tools.api.layers import PixelLayer
from psd_tools.constants import BlendMode, ColorMode

CATS=['背景','按钮','图标','玩法入口','文字']
def check(ok,why):
    if not ok: raise ValueError(why)
def read(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def dump(p,x): p.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')
def walk(group,base=()):
    for i,l in enumerate(group):
        if not l.visible: continue
        path=(*base,f'{i}-{l.name}')
        check(l.opacity==255 and l.blend_mode in ([BlendMode.NORMAL,BlendMode.PASS_THROUGH] if l.is_group() else [BlendMode.NORMAL]) and not (l.has_mask() or l.has_vector_mask() or l.has_effects() or l.clipping) and getattr(l,'fill_opacity',255)==255,'需要隔离渲染图层或分组 '+l.name)
        if l.is_group(): yield from walk(l,path)
        else:
            check(l.kind in ('pixel','type','smartobject'),'需要 Photoshop 渲染 '+l.name)
            yield '/'.join(path),l
def load(p):
    d=PSDImage.open(p)
    check(d.color_mode==ColorMode.RGB and d.depth==8,'脚本仅处理 8 位 RGB')
    return d,dict(walk(d))
def raster(l):
    im=l.topil()
    check(im is not None,'缺少预渲染像素 '+l.name)
    return im.convert('RGBA')
def classify(k,l,over):
    if l.kind=='type':return '文字'
    if k in over: return over[k]
    name=k.split('/')[0].split('-',1)[1]
    return next((c for c in CATS[:-1] if c in name),None)
def checkdir(root,rel):
    p=(root/rel).resolve()
    check(p.is_relative_to(root.resolve()),'文件越界')
    return p
COMPONENT_ZIP='组件拆分素材包.zip'
ORIGINALS_DIR = '高清散图全集'
SPRITES_DIR = '原尺寸散图全集'
def component_sources(folder,notes):
    check(folder.is_dir() and notes.is_file(),'缺少组件原件目录或拆解说明')
    files={f'素材/{f.relative_to(folder).as_posix()}':f for f in sorted(folder.rglob('*'))
           if f.is_file() and f.suffix.lower()=='.png'}
    check(files,'组件目录没有 PNG')
    files['拆解说明.md']=notes
    return files
def check_components(z,hashes):
    check(sorted(z.namelist())==sorted(hashes),'组件包文件缺失、重复或多余')
    for k,h in hashes.items():
        check(hashlib.sha256(z.read(k)).hexdigest()==h,'组件内容不符 '+k)
def verify_master(layers, hashes):
    originals = {digest for name, digest in hashes.items() if name.startswith('素材/')}
    embedded = set()
    for layer in layers.values():
        if layer.kind == 'type':
            continue
        check(layer.kind == 'smartobject', '高清版组件需为智能对象 '+layer.name)
        obj = layer.smart_object
        check(obj.kind == 'data', '需嵌入素材 '+layer.name)
        embedded.add(hashlib.sha256(obj.data).hexdigest())
    check(embedded == originals, '智能对象嵌入内容与本轮组件 PNG 原件不一致')

def build_sprite_psd(root, manifest):
    doc = PSDImage.new('RGBA', tuple(manifest['canvas']), color=(0, 0, 0, 0))
    for entry in manifest['layers']:
        path = checkdir(root, entry['file'])
        with Image.open(path) as image:
            layer = PixelLayer.frompil(image.convert('RGBA'), doc,
                                       top=entry['y'], left=entry['x'])
            layer.name = path.stem
    doc.save(root / manifest['spritePSD'])

def verify_sprite_psd(root, manifest):
    doc = PSDImage.open(checkdir(root, manifest['spritePSD']))
    entries = manifest['layers']
    check(list(doc.size) == manifest['canvas'] and len(doc) == len(entries), '复拼版画布或层数不符')
    for layer, entry in zip(doc, entries):
        path = checkdir(root, entry['file'])
        check(layer.kind == 'pixel' and layer.visible and layer.name == path.stem, '复拼图层不符 '+path.name)
        check((layer.left, layer.top) == (entry['x'], entry['y']), '复拼图层位置不符 '+path.name)
        with Image.open(path) as image:
            pixels = raster(layer)
            check(pixels.size == image.size and pixels.tobytes() == image.convert('RGBA').tobytes(),
                  '复拼图层像素不符 '+path.name)

def verify(root,report):
    m=read(root/'切图坐标.json');psd,ls=load(checkdir(root,m['psd']));size=(psd.width,psd.height)
    check(list(size)==m['canvas'],'画布不符')
    if 'componentHashes' in m:
        with zipfile.ZipFile(root/COMPONENT_ZIP) as z:check_components(z,m['componentHashes'])
    if 'originalsDir' in m:
        folder = checkdir(root, m['originalsDir'])
        expected = {k.removeprefix('素材/'): h for k, h in m['componentHashes'].items() if k.startswith('素材/')}
        actual = {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in folder.rglob('*') if p.is_file()}
        check(actual == expected, '高清散图全集与原始组件文件或内容不一致')
    if 'spritePSD' in m:
        verify_master(ls, m['componentHashes'])
        verify_sprite_psd(root, m)
    can=Image.new('RGBA',size);no=can.copy();seen=[];files=set()
    for z,e in enumerate(m['layers']):
        p=checkdir(root,e['file']);check(p not in files and z==e['z'],'文件或层序重复');files.add(p)
        with Image.open(p) as f: im=f.convert('RGBA')
        if len(e['sources'])>1 or 'spritePSD' not in m and e['category']=='背景' and z==0:
            target=Image.new('RGBA',size);box=(0,0,*size)
            for k in e['sources']:
                l=ls[k];target.alpha_composite(raster(l),(l.left,l.top))
        else:
            l=ls[e['sources'][0]];target=raster(l);box=l.bbox
        check(tuple(box)==(e['x'],e['y'],e['x']+e['w'],e['y']+e['h']),'位置不符 '+e['file'])
        check(im.size==target.size and im.tobytes()==target.tobytes(),'切图像素不符 '+e['file'])
        istext=any(ls[k].kind=='type' for k in e['sources'])
        check(istext==(e['category']=='文字') and (not istext or (len(e['sources'])==1 and e['text']==ls[e['sources'][0]].text)),'文字不符')
        seen.extend(e['sources']);can.alpha_composite(im,(e['x'],e['y']))
        if not istext:no.alpha_composite(im,(e['x'],e['y']))
    check(seen==list(ls),'漏层、重层或叠放次序不同')
    check(files=={p.resolve() for p in checkdir(root,m.get('spritesDir','散图')).rglob('*.png')},'有未登记散图')
    report.mkdir(parents=True,exist_ok=True);can.save(report/'坐标复拼.png');no.save(report/'隐藏文字.png')
    ref=psd.topil();check(ref is not None,'PSD 无合成预览，需在 Photoshop 另存并启用兼容性')
    def compare(im):
        bg=Image.new('RGBA',size,'#777777');bg.alpha_composite(im.convert('RGBA'));return np.array(bg.convert('RGB'),dtype=np.int16)
    delta=np.abs(compare(can)-compare(ref)); Image.fromarray(np.minimum(delta*12,255).astype('uint8')).save(report/'差异放大12倍.png')
    result=dict(sprites=len(files),visiblePSDLeaves=len(ls),texts=sum(l.kind=='type' for l in ls.values()),meanChannelError=float(delta.mean()),maxChannelError=int(delta.max()),pixelFractionOver2=float((delta.max(axis=2)>2).mean()))
    dump(report/'逐层检查.json',result);return result
def export(p,root,over,components=None,notes=None):
    originals=component_sources(components,notes) if components is not None else {}
    psd,ls=load(p);tasks=[(k,l,classify(k,l,over)) for k,l in ls.items()]
    check(all(c in CATS for k,l,c in tasks),'分类不完整。运行 list，将混合组中各层的 id 映射到分类 JSON。')
    check(not root.exists() and not root.with_suffix('.zip').exists(),'请使用新的交付目录名称')
    sprite_name = '原尺寸切图复拼.psd'
    if originals:
        check(p.name != sprite_name, '请给高清智能对象 PSD 使用不同的文件名')
        verify_master(ls, {k: hashlib.sha256(f.read_bytes()).hexdigest() for k, f in originals.items()})
    root.mkdir(parents=True);shutil.copy2(p,root/p.name);entries=[]
    sprites_dir = SPRITES_DIR if originals else '散图'
    def put(cat,im,x,y,keys,name,extra):
        z=len(entries);rel=f'{sprites_dir}/{cat}/{z:03d}-'+re.sub(r'[\\/:*?"<>|\x00-\x1f]','_',name)[:90]+'.png';f=root/rel;f.parent.mkdir(exist_ok=True,parents=True);im.save(f)
        entries.append(dict(z=z,category=cat,file=rel,x=x,y=y,w=im.width,h=im.height,sources=keys,**extra))
    bg=Image.new('RGBA',(psd.width,psd.height));ks=[]
    while not originals and tasks and tasks[0][2]=='背景':
        k,l,_=tasks.pop(0);bg.alpha_composite(raster(l),(l.left,l.top));ks.append(k)
    if ks:put('背景',bg,0,0,ks,'场景',{})
    for k,l,c in tasks:put(c,raster(l),l.left,l.top,[k],l.name,{'text':l.text} if l.kind=='type' else {})
    meta={}
    if originals:
        with zipfile.ZipFile(root/COMPONENT_ZIP,'x',zipfile.ZIP_DEFLATED) as z:
            for k,f in originals.items():z.write(f,k)
        meta['componentHashes']={k:hashlib.sha256(f.read_bytes()).hexdigest() for k,f in originals.items()}
    manifest = dict(**meta, canvas=[psd.width, psd.height], origin='左上', order='z 由小到大', psd=p.name, layers=entries)
    if originals:
        for key, source in originals.items():
            if key.startswith('素材/'):
                target = root / ORIGINALS_DIR / key.removeprefix('素材/')
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
        manifest['originalsDir'] = ORIGINALS_DIR
        manifest['spritesDir'] = sprites_dir
        manifest['spritePSD'] = sprite_name
        build_sprite_psd(root, manifest)
    dump(root/'切图坐标.json', manifest)
    result=verify(root,root/'验收')
    archive=root.with_suffix('.zip')
    with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
        for f in root.rglob('*'):
            if f.is_file():z.write(f,f.relative_to(root.parent))
    with zipfile.ZipFile(archive) as z:check(z.testzip() is None,'ZIP 校验失败')
    return result
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);s=ap.add_subparsers(dest='cmd',required=True)
    a=s.add_parser('list');a.add_argument('psd',type=Path)
    a=s.add_parser('export');a.add_argument('psd',type=Path);a.add_argument('out',type=Path);a.add_argument('--categories',type=Path)
    scope=a.add_mutually_exclusive_group(required=True)
    scope.add_argument('--components',type=Path,help='本轮逐件生成的原始 PNG 目录')
    scope.add_argument('--psd-only',action='store_true',help='仅导出已有 PSD')
    a.add_argument('--notes',type=Path,help='拆解说明 Markdown')
    a=s.add_parser('verify');a.add_argument('folder',type=Path);a.add_argument('report',type=Path)
    a=ap.parse_args()
    if a.cmd=='list':
        print(json.dumps([{'id':k,'name':l.name,'kind':l.kind,'category':classify(k,l,{})} for k,l in load(a.psd)[1].items()],ensure_ascii=False,indent=2))
    elif a.cmd=='export':
        if bool(a.components)!=bool(a.notes):ap.error('--components 与 --notes 需配套使用')
        print(export(a.psd,a.out,read(a.categories) if a.categories else {},a.components,a.notes))
    else:print(verify(a.folder,a.report))
