from pathlib import Path
import re, json, os, tempfile
d=Path(os.environ.get('PCB_V1_BUILD') or Path(tempfile.gettempdir())/'pcb-v1-build')
out=Path(__file__).resolve().parents[1]
imgs=[]
for name,box in [('carrier','6.75 0 50 31.5'),('vibration','7 1.5 12 28.5')]:
 layers=[]
 for i,layer in enumerate(('In1.Cu','In2.Cu','B.Cu','F.Cu','F.Silkscreen','F.Fab','B.Silkscreen','B.Fab','Edge.Cuts')):
  s=(d/(name+'-'+layer+'.svg')).read_text()
  assert 'viewBox="0.0000 0.0000 55.9816 31.9786"' in s
  g=s[s.index('<g '):s.rindex('</svg>')].strip()
  for a,b in {'#C83434':'#ff9675','#4D7FC4':'#60beff','#AFAFAF':'#f1f5f8','#585D84':'#c1efff','#ECECEC':'#14232e','#FFFFFF':'#14232e','#CE7D2C':'#ddb167','#D0D2CD':'#edf5ff'}.items():g=g.replace(a,b)
  layers.append(f'<g data-layer="{i}">'+g+'</g>')
 imgs.append(f'<svg id="{name}" xmlns="http://www.w3.org/2000/svg" viewBox="{box}">'+'\n'.join(layers)+'</svg>')
html='''<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sensor node · V1 layout review</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;padding:24px clamp(14px,4vw,70px);max-width:1600px;font:15px/1.5 "Segoe UI",sans-serif;background:#f3f6f7;color:#152f3c}
header,nav,footer,.group{display:flex;align-items:center;gap:8px;flex-wrap:wrap}header,nav,footer{justify-content:space-between}h1{font-size:clamp(22px,3vw,32px);line-height:1.2;letter-spacing:-.7px;margin:6px 0 10px}
small{font-weight:700;letter-spacing:1.6px;color:#0c746f}a{color:#006c67;text-decoration-thickness:1px;text-underline-offset:4px;padding:4px}
button{color:inherit;background:white;border:1px solid #c1cfd4;border-radius:6px;padding:7px 12px;cursor:pointer;font:600 14px "Segoe UI",sans-serif}
button:hover{border-color:#00877a}button[aria-pressed=true]{color:white;background:#096c65;border-color:#096c65}
nav{margin:18px 0 10px}#panel{border-radius:11px;background:#14232e;color:#eef6fa;overflow:hidden}
#layers{padding:14px 18px;gap:18px;border-bottom:1px solid #3a4b55;font-size:14px}
label{cursor:pointer;white-space:nowrap}input{accent-color:var(--ink);vertical-align:-2px;margin-right:6px}
#window{height:clamp(335px,60vh,850px);overflow:auto;background:radial-gradient(#253844 .8px,transparent 1px) 0 0/19px 19px}
svg{display:block;width:100%;height:100%;padding:17px}
[hidden]{display:none!important}footer{margin:12px 0 18px;color:#435d69;font-size:14px}#info{font-weight:600}
aside{border-left:3px solid #b46530;background:#fff9ee;padding:10px 16px;font-size:14px}#scale{font-variant-numeric:tabular-nums}
</style>
<header><div><small>ENGINEERING DRAFT &nbsp; / &nbsp; V1.0</small><h1>Modular sensor node</h1></div>
<div class="group"><a href="overview.svg">Assembly</a><a id="circuit">Schematic PDF</a><a id="bom">BOM</a><a id="step">STEP</a></div></header>
<nav><div class="group"><button id="base">Carrier</button><button id="card">Legacy vibration card</button></div>
<div class="group"><button id="less" aria-label="Zoom out">−</button><button id="scale" title="Fit to window">100%</button><button id="more" aria-label="Zoom in">+</button></div></nav>
<div id="panel"><div id="layers" class="group"></div><div id="window">'''+''.join(imgs)+'''</div></div>
<footer><span id="info"></span><span>Top view · All layers share the same orientation · Select the zoom percentage to fit</span></footer>
<aside><strong>Review only.</strong> P4 is wired for either SPI or a strain gauge, according to assembly variant. The legacy vibration card does not mate with this carrier.</aside>
<script>
const el=id=>document.getElementById(id);
const layers=['L2 · GND','L3 · Signal + GND','L4 · Bottom','L1 · Top','Top silk','Top outlines','Bottom silk','Bottom outlines'];
const inks=['#7fc87f','#ddb167','#60beff','#ff9675','#f2eda1','#f1f5f8','#f6bbda','#c1efff'];
layers.forEach((s,i)=>{
 const lab=document.createElement('label'), box=document.createElement('input');
 box.type='checkbox';box.checked=i===3||i===4;
 lab.style.setProperty('--ink',inks[i]);lab.style.color=inks[i];lab.append(box,s);el('layers').append(lab);
 box.onchange=()=>document.querySelectorAll('[data-layer="'+i+'"]').forEach(g=>g.style.display=box.checked?'':'none');
 box.onchange();
});
let z=1;
function zoom(v){
 z=Math.min(5,Math.max(1,v));
 document.querySelectorAll('svg').forEach(svg=>svg.style.width=svg.style.height=z*100+'%');
 el('scale').textContent=z*100+'%';el('less').disabled=z===1;el('more').disabled=z===5;
}
function show(isBase){
 const name=isBase?'carrier':'vibration';
 el('base').setAttribute('aria-pressed',isBase);el('card').setAttribute('aria-pressed',!isBase);
 for(const svg of document.querySelectorAll('svg'))svg.toggleAttribute('hidden',svg.id!==name);
 document.querySelectorAll('#layers label').forEach((lab,i)=>{
  lab.hidden=!el(name).querySelector('[data-layer="'+i+'"] :is(path,circle,rect,polygon,polyline,text)');
 });
 el('info').textContent=(isBase?'Carrier   /   47.50 × 29.50 mm':'IIS3DWB card   /   9.90 × 26.30 mm')+'   ·   1.60 mm FR4';
 el('circuit').href=name+'/'+name+'.pdf';el('step').href=name+'/'+name+'.step';el('bom').href=name+'/bom.csv';zoom(1);
}
el('base').onclick=()=>show(true);el('card').onclick=()=>show(false);
el('more').onclick=()=>zoom(z+.5);el('less').onclick=()=>zoom(z-.5);el('scale').onclick=()=>zoom(1);
show(true);
</script></html>'''
(out/'layout.html').write_text(re.sub(r'[ \t]+\n','\n',html)+'\n',encoding='utf-8',newline='\n')

