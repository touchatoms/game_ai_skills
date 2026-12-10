"""Generate a Photoshop JSX from a measured UI layout. Coordinates describe visible bounds."""
import argparse,json,math
from pathlib import Path
a=argparse.ArgumentParser(description=__doc__);a.add_argument('layout',type=Path);a.add_argument('output_psd',type=Path);a.add_argument('jsx',type=Path);args=a.parse_args()
cfg=json.loads(args.layout.read_text());out=args.output_psd.resolve()
if out.exists():raise FileExistsError(out)
if not all(isinstance(v,int) and v>0 for v in cfg['canvas']) or len(cfg['canvas'])!=2:raise ValueError('canvas')
for e in cfg['layers']:
    if not (len(e['box'])==4 and all(math.isfinite(v) for v in e['box']) and min(e['box'][2:])>0 and e['group'] and e['name']):raise ValueError(e)
    if ('file' in e)==('text' in e):raise ValueError('每层应有 file 或 text 之一')
    if 'file' in e:
        p=(args.layout.resolve().parent/e['file']).resolve()
        if not p.is_file():raise FileNotFoundError(p)
        e['file']=str(p)
    elif not (e.get('font') and e.get('size',0)>0 and e.get('color')):raise ValueError('文字需指定字体、字号和颜色')
script=r"""(function(cfg,out){
var old=app.displayDialogs,unit=app.preferences.rulerUnits,type=app.preferences.typeUnits,doc=null;try{
if(File(out).exists)throw Error('Output exists');app.displayDialogs=DialogModes.NO;app.preferences.rulerUnits=Units.PIXELS;app.preferences.typeUnits=TypeUnits.POINTS;
doc=app.documents.add(cfg.canvas[0],cfg.canvas[1],72,'UI',NewDocumentMode.RGB,DocumentFill.TRANSPARENT);var blank=doc.activeLayer,g=null,last='';
function bounds(l){var a=l.bounds;return [a[0].as('px'),a[1].as('px'),a[2].as('px')-a[0].as('px'),a[3].as('px')-a[1].as('px')];}
for(var i=0;i<cfg.layers.length;i++){var e=cfg.layers[i],b=e.box,l,t,v;if(e.group!=last){g=doc.layerSets.add();g.name=e.group;last=e.group;}
if(e.file){
var place=new ActionDescriptor();place.putPath(charIDToTypeID('null'),File(e.file));
executeAction(charIDToTypeID('Plc '),place,DialogModes.NO);
l=doc.activeLayer;if(l.kind!=LayerKind.SMARTOBJECT)throw Error('Expected embedded smart object: '+e.file);
l.move(g,ElementPlacement.INSIDE);v=bounds(l);var sx=100*b[2]/v[2],sy=100*b[3]/v[3];if(e.fit!='stretch')sx=sy=Math.min(sx,sy);l.resize(sx,sy,AnchorPosition.TOPLEFT);}
else{l=g.artLayers.add();l.kind=LayerKind.TEXT;t=l.textItem;t.contents=e.text;t.font=e.font;t.size=UnitValue(e.size,'pt');t.justification=Justification.LEFT;t.position=[b[0],b[1]+b[3]];var c=new SolidColor();c.rgb.hexValue=e.color.replace('#','');t.color=c;v=bounds(l);t.size=UnitValue(e.size*b[3]/v[3],'pt');v=bounds(l);t.horizontalScale=100*b[2]/v[2];}
l.name=e.name;v=bounds(l);l.translate(UnitValue(b[0]+(b[2]-v[2])/2-v[0],'px'),UnitValue(b[1]+(b[3]-v[3])/2-v[1],'px'));}
blank.remove();var opt=new PhotoshopSaveOptions();opt.layers=true;opt.maximizeCompatibility=true;doc.saveAs(File(out),opt,true,Extension.LOWERCASE);
}finally{if(doc)doc.close(SaveOptions.DONOTSAVECHANGES);app.preferences.rulerUnits=unit;app.preferences.typeUnits=type;app.displayDialogs=old;}
})("""
args.jsx.write_text(script+json.dumps(cfg,ensure_ascii=False)+','+json.dumps(str(out),ensure_ascii=False)+');',encoding='utf-8')
