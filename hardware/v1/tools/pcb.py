import gen as g
from gen import *
# Historical F2 input for outline-study/study.py. Rev A uses carrier_rev_a.EDGE below.
# every corner is exactly 90 degrees. Left: R5.5 quarter arcs about the case column axes (1.5, 1.5) and
# (1.5, 28.0) with tangent legs at x = 7.0 and y = 7.0 / 22.5. Right: legs at x = 47.5, R4 inside corners
# about (51.5, 2.4) and (51.5, 27.1), straight USB tab edges at y = 6.4 and 23.1 with sharp tips at x = 52.6.
# Points are (x, y) for lines and (mid x, mid y, end x, end y) for arcs; study.py reads this line.
edge=[(7,0),(47.5,0),(47.5,2.4),(48.671573,5.228427,51.5,6.4),(52.6,6.4),(52.6,23.1),(51.5,23.1),(48.671573,24.271573,47.5,27.1),(47.5,29.5),(7,29.5),(7,28),(5.389087,24.110913,1.5,22.5),(0,22.5),(0,7),(1.5,7),(5.389087,5.389087,7,1.5),(7,0)]
def coord(x,y):return dims(100+x,80+y)
LEGACY_BOTTOM={'DF40_Plug_12'}  # footprints that sit on the bottom side
# V1.1 layout rules (rework plan, package 4): solid In2, speed node spacing, no tracks under the
# IIS3DWB. The grid router cannot route the V1 placement with them yet, so they are opt-in.
V11=bool(os.environ.get('PCB_V11_LAYOUT'))
REV='V1.1' if V11 else 'V1'
# Finish (D6): black mask, white silkscreen, ENIG. The ME logo is bare gold-plated copper.
# Rectangles in pixels of the official 1000 px logo image (x1, x2, y1, y2); colour #00B5AF.
LOGO=[(160,237,284,599),(258,335,284,451),(356,433,284,599),(479,556,284,599),(578,836,284,357),(578,836,405,478),(578,836,526,599)]
# Side, left, top and width in mm. The carrier has it on both sides: beside P1 and below P2 on the underside.
LOGO_AT={'vibration':[('F',10.6,20.3,5.0)],'carrier':[('F',33.95,.45,4.8),('B',22.5,2.2,6.4)]}
# Carrier silkscreen as (side, x, y, rotation, height, text), placed clear of pads, parts and holes.
# P1: 3V, G, A, B. P4: hole number = M8 pin, with the wire colour. R1 must stay open with USB in use.
SILK=[
 ('F',17.2,3.1,0,0.8,'BAT'),('F',19.3,3.1,0,0.8,'+'),('F',20.55,3.1,0,0.8,'P2'),('F',21.8,3.1,0,0.8,'-'),
 ('F',26.7,9.3,0,0.8,'3V'),('F',27.4,7.85,0,0.8,'G'),('F',27.4,6.6,0,0.8,'A'),('F',27.4,5.35,0,0.8,'B'),
 ('F',21.73,9.6,0,0.8,'T'),('F',23.0,9.6,0,0.8,'R'),('F',24.27,9.6,0,0.8,'G'),('F',27.0,10.6,0,0.8,'P1'),
 ('F',23.3,13.4,0,0.8,'P5'),('F',29.8,21.0,90,0.8,'ADS1234'),('F',30.0,25.2,0,0.8,'DMS'),
 ('F',13.5,27.8,0,0.8,'REV A 2026-12'),('F',12.95,21.9,0,0.8,'ANT'),('F',17.9,13.3,0,0.8,'U8'),
 ('F',9.25,18.4,0,0.8,'D2'),('F',14.0,3.2,0,0.8,'F1'),('F',47.1,26.4,90,0.8,'L1'),('F',43.6,3.1,0,0.8,'VBUS'),
 ('F',9.6,21.1,0,0.8,'GND'),('B',30.0,27.7,0,1.0,'ESP32-S3 SENSOR CARRIER'),
 ('B',28.4,26.4,0,1.0,'REV A  2026-12'),('B',39.8,3.1,0,0.8,'BUILD:  [ ] SPI  [ ] DMS'),
 ('B',40.0,5.4,0,0.8,'S/N'),('B',29.9,25.2,0,0.8,'U7 SD NAND'),('B',21.6,9.4,0,0.8,'TX'),
 ('B',23.4,9.4,0,0.8,'RX'),('B',25.8,9.4,0,0.8,'GND'),('B',47.3,18.2,0,0.8,'R1 BAT ONLY: NO USB'),
 ('B',15.0,1.9,0,0.8,'U4 SENSOR'),('B',36.0,8.8,0,0.8,'U9 SD'),('B',30.5,7.2,0,0.8,'P1 RPM'),
 ('B',20.5,6.5,0,0.8,'P2 BAT'),('B',7.8,12.5,90,0.8,'U5 PULSE A'),('B',12.8,9.5,0,0.8,'D4'),
 ('B',15.95,6.8,0,0.8,'D5'),('B',12.9,17.0,0,0.8,'D6'),('F',9.4,8.4,0,0.8,'P4 M8'),('F',12.3,19.6,0,0.8,'1 BN'),
 ('F',12.3,17.6,0,0.8,'2 WH'),('F',12.3,15.4,0,0.8,'3 BU'),('F',12.3,13.3,0,0.8,'4 BK'),
 ('F',12.3,11.7,0,0.8,'5 GY'),('F',11.6,9.5,0,0.8,'6 PK'),('F',15.0,24.6,90,0.8,'U13'),
 ('B',12.7,21.0,0,0.8,'P4 M8'),('B',14.9,8.2,0,0.8,'6'),('B',20.05,16.3,0,0.8,'D7'),
 ('B',19.75,11.2,0,0.8,'U6'),
]
# Pin 1 dots of the ICs: side, x, y.
DOTS=[('F',28.04,13.55),('F',43.21,28.15),('F',17.95,15.75),('F',27.14,17.62),('F',16.05,24.9),('F',8.87,14.4),('B',15.95,3.25),('B',11.35,11.45),('B',18.3,11.45),('B',37.72,24.29),('B',36.95,9.75)]
def logo_keepout():
 for side,x,y,w in LOGO_AT[board]:obs.append(('-',x+w/2,y+w*316/676/2,w+.4,w*316/676+.4,0))
def setup():
 global seg,obs,nets
 seg=[];obs=[];nets={s:i+1 for i,s in enumerate(sorted(set(n for p in parts.values() for n in p[4] if n!='-')))}
 for n,i in nets.items():seg.append(f'(net {i} "/{n}")')
 path=carrier_rev_a.EDGE if board=='carrier' else [(7.1,1.6),(17,1.6),(17,27.9),(7.1,27.9),(7.1,1.6)]
 for a,b in zip(path,path[1:]):
  mid='(mid '+coord(*b[:2])+')' if len(b)==4 else ''
  seg.append(f'(gr_{"arc" if mid else "line"} (start {coord(*a[-2:])}) {mid} (end {coord(*b[-2:])}) (stroke (width 0.05) (type default)) (layer "Edge.Cuts"))')
 if board!='carrier':logo_keepout()
 if board=='carrier':
  # Edge obstacles match the modified F2W profile; allow the right end's large corner arcs.
  obs.extend([('-', 3.5, 14.75, 7.2, 31, 1), ('-', 31, 0, 49, .24, 1),
              ('-', 31, 29.5, 49, .24, 1), ('-', 54.55, 14.75, .3, 31, 1),
              ('-', 27.2, 29.5, 38.6, 1.55, 1),
              ('-', 51.65, .35, 7.0, 2.55, 1), ('-', 54, 2.8, 2, 7.15, 1),
              ('-', 51.65, 29.15, 7.0, 2.55, 1), ('-', 54, 26.7, 2, 7.15, 1),
              ('-', 53, 1.5, 9.7, 9.7, 5), ('-', 53, 28, 9.7, 9.7, 5),
              ('-', 44.75, 4.75, 5.5, 5.5, 9), ('-', 44.75, 24.75, 5.5, 5.5, 9)])
  x,y,w,h=carrier_rev_a.SLOT;a,r=(w-h)/2,h/2
  for s in (-1,1):
   seg.append(f'(gr_line (start {coord(x-a,y+s*r)}) (end {coord(x+a,y+s*r)}) (stroke (width 0.05) (type default)) (layer "Edge.Cuts"))')
   seg.append(f'(gr_arc (start {coord(x+s*a,y-s*r)}) (mid {coord(x+s*(a+r),y)}) (end {coord(x+s*a,y+s*r)}) (stroke (width 0.05) (type default)) (layer "Edge.Cuts"))')
  obs.append(('-',x,y,w+.24,h+.24,1))
 else:
  obs.extend(([('-',10.4,10.5,3.0,2.5,8),('-',10.4,10.5,1.0,.6,0)] if V11 else [('-',10.4,10.5,3.0,2.5,7)])+[('-',7.1,14.75,.4,27,1),('-',17,14.75,.4,27,1),('-',12,1.6,10,.4,1),('-',12,27.9,10,.4,1)])
 for ref,(v,f,x,y,ns,ps,ang,dn) in parts.items():
  bottom=ref in carrier_rev_a.BOTTOM if board=='carrier' else f in LEGACY_BOTTOM
  w,h,pads=fp[f];hole=f=='Hole';tht=len(pads[0])>4
  atr='through_hole' if tht else 'smd'
  if hole or f=='Probe':atr='exclude_from_pos_files'
  attr='(attr '+atr+')'
  def draw(l,dx,dy):
   return f'(fp_rect (start {dims(-dx,-dy)}) (end {dims(dx,dy)}) (stroke (width {0.05 if l=="CrtYd" else 0.1}) (type default)) (fill none) (layer "F.{l}"))'
  features=draw('CrtYd',w/2,h/2)+draw('Fab',w/2-.175,h/2-.175)
  if hole:features=f'(fp_circle (center 0 0) (end 2.5 0) (stroke (width 0.1) (type default)) (fill none) (layer "F.Fab"))'
  if f in ('XIAO','XIAO_S3','PicoBlade5','PicoBlade6','SD_NAND','QFN16_RGT','WSON10_DSK','SC70_5','USON10_DQA','TSSOP28','DF40_Rcpt_12','DF40_Plug_12','Port_2x06','LGA14','Speed_5','UART_3','SC70_6','VSSOP8','SOD323','SOD123','SOT23'):
   u,z=pads[0][:2];features+=f'(fp_circle (center {dims(u,z)}) (end {dims(u+.21,z)}) (stroke (width 0.09) (type default)) (fill solid) (layer "F.Fab"))'
  def props(ref,val):
   return f'(property "Reference" "{ref}" (at 0 0 {ang}) (layer "F.Fab") (effects (font (size 0.5 0.5) (thickness 0.08)))) (property "Value" "{val}" (at 0 {h/2+1} {ang}) (layer "F.Fab") (hide yes) (effects (font (size 0.6 0.6) (thickness 0.1))))'
  mod=f'(footprint "V1:{f}" (layer "F.Cu") (uuid "{uid("pcb"+ref)}") (at {coord(x,y)} {ang}) '+props(ref,v)+f'(path "/{uid(ref)}") (sheetname "/") (sheetfile "{board}.kicad_sch") '+attr+features
  lib=f'(footprint "{f}" (version 20240108) (generator "pcbnew") (layer "F.Cu") '+props('REF**',f).replace(f'0 0 {ang})','0 0 0)').replace(f' {ang}) (layer',' 0) (layer')+attr+features
  for i,pad in enumerate(pads):
   dx,dy,pw,ph=pad[:4];n=ns[i]
   px,py,ww,hh=(x+dy,y-dx,ph,pw) if ang==90 else (x-dx,y-dy,pw,ph) if ang==180 else (x+dx,y+dy,pw,ph)
   # The plug is flipped to B.Cu after loading (see save): mirror x and mark it as a B pad.
   if bottom:obs.append((n,2*x-px,py,ww,hh,10))
   else:obs.append((n,px,py,5.2 if hole else ww,5.2 if hole else hh,5 if hole else int(tht)))
   num='' if hole else str(i+1)
   kind='np_thru_hole circle' if hole else ('thru_hole rect' if i==0 else 'thru_hole circle') if tht else 'smd circle' if f=='Probe' else 'smd rect'
   thermal = f in ('WSON10_DSK','QFN16_RGT') and i==len(pads)-1
   layer='(drill '+str(pad[4])+') (layers "*.Cu" "*.Mask")' if tht else '(layers "F.Cu" "F.Mask")' if thermal or f in ('Probe','Bridge') else '(layers "F.Cu" "F.Paste" "F.Mask")'
   pn=f'(net {nets[n]} "/{n}")' if n!='-' else ''
   if n=='-' and not hole:
    nc=f'unconnected-({ref}-{ps[i]}-Pad{i+1})';code=len(nets)+1;nets[nc]=code;seg.insert(0,f'(net {code} "{nc}")');pn=f'(net {code} "{nc}")'
   def pd(a,net):return f'(pad "{num}" {kind} (at {dims(dx,dy)} {a}) (size {dims(pw,ph)}) {layer} {net})'
   mod+=pd(ang,pn);lib+=pd(0,'')
  if f in ('WSON10_DSK','QFN16_RGT'):
   w_p,h_p=((.48,.81) if f=='WSON10_DSK' else (.68,.68))
   for xs in (-1,1):
    for ys in (-1,1):
     dx,dy=(xs*.3,ys*.5) if f=='WSON10_DSK' else (xs*.42,ys*.42)
     def paste(a):
      return f'(pad "" smd rect (at {dims(dx,dy)} {a}) (size {dims(w_p,h_p)}) (layers "F.Paste"))'
     mod+=paste(ang);lib+=paste(0)
  if f in ('XIAO_S3','SC70_5','SD_NAND','QFN16_RGT','USON10_DQA','WSON10_DSK','TSSOP28'):
   mod=mod.replace('(thickness 0.08)', '(thickness 0.1)')
  if dn:mod=mod.replace('(attr smd)','(attr smd dnp)')
  seg.append(mod+')');write('V1.pretty/'+f+'.kicad_mod',lib+')')
 def silk(x,y,s,z=.8,l='F.SilkS'):
  seg.append(f'(gr_text "{s}" (at {coord(x,y)} 0) (layer "{l}") (effects (font (size {z} {z}) (thickness 0.12))))')
 if board=='carrier':
  for side,x,y,rot,h,text in SILK:
   # Underside text is mirrored and turned, so that it reads upright like the logo.
   mirror=' (justify mirror)' if side=='B' else ''
   seg.append(f'(gr_text "{text}" (at {coord(x,y)} {(rot+180)%360 if mirror else rot}) (layer "{side}.SilkS") (effects (font (size {h} {h}) (thickness {.12 if h<.95 else .15})){mirror}))')
  for side,x,y in DOTS:seg.append(f'(gr_circle (center {coord(x,y)}) (end {coord(x+.1,y)}) (stroke (width 0.12) (type default)) (fill yes) (layer "{side}.SilkS"))')
  silk(41,14.7,'XIAO  /  USB >',.9)
 else:
  silk(8.7,20.85,'VIB');silk(8.7,22.05,REV)
 for side,x0,y0,w in LOGO_AT[board]:
  k=w/676
  for a,b,c,d in LOGO:
   if side=='B':c,d=883-d,883-c  # upright when the board is turned over about its long axis
   for l in ['Cu','Mask']:
    seg.append(f'(gr_rect (start {coord(x0+(a-160)*k,y0+(c-284)*k)}) (end {coord(x0+(b+1-160)*k,y0+(d+1-284)*k)}) (stroke (width 0) (type solid)) (fill solid) (layer "{side}.{l}"))')
 if board=='carrier':return
 # Pin 1 dots of the daughterboard; its J1 plug sits on the bottom side, so that dot is on B.SilkS.
 for x,y,l in [(12.65,15.8,'B'),(8.45,9.15,'F')]:
  seg.append(f'(gr_circle (center {coord(x,y)}) (end {coord(x+.16,y)}) (stroke (width 0.12) (type default)) (fill yes) (layer "{l}.SilkS"))')
def route(args):
 data='\n'.join(' '.join(map(str,p)) for p in obs)
 (T/(board+'.in')).write_text(data)
 # Preserve the reviewed hand edits at U3, U12 and the speed input.
 # Format: net layer x1 y1 x2 y2 width, or net V x y. Coordinates in tenths of mm.
 if board == 'carrier' and not args:
  copper=Path(__file__).with_name('carrier_rev_a.routes').read_text()
 else:
  routes=subprocess.run([str(T/'route.exe')]+args,input=data,capture_output=True,text=True,check=True)
  print(board,routes.stderr)
  if 'FAIL' in routes.stderr:sys.exit(f'{board}: router left nets unconnected, board file not written')
  copper=routes.stdout
 for line in copper.splitlines():
  n,l,*p=line.split();x,y=map(lambda a:float(a)/10,p[:2])
  if l=='V':seg.append(f'(via (at {coord(x,y)}) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net {nets[n]}))')
  else:
   seg.append(f'(segment (start {coord(x,y)}) (end {coord(int(p[2])/10,int(p[3])/10)}) (width {p[4]}) (layer "{l}.Cu") (net {nets[n]}))')
def keepout(name,layers,pts):
 seg.append(f'(zone (net 0) (net_name "") (layers {" ".join(chr(34)+l+chr(34) for l in layers)}) (name "{name}") (hatch edge 0.5) (connect_pads (clearance 0)) (min_thickness 0.25) (keepout (tracks not_allowed) (vias not_allowed) (pads allowed) (copperpour allowed) (footprints allowed)) (fill (thermal_gap 0.5) (thermal_bridge_width 0.5)) (polygon (pts '+' '.join(f'(xy {coord(x,y)})' for x,y in pts)+')))')
def layer(n,t,extra=''):return f'(layer "{n}" (type "{t}"){extra})'
def diel(i,t,typ):return f'(layer "dielectric {i}" (type "{typ}") (color "FR4 natural") (thickness {t}) (material "FR4") (epsilon_r 4.5) (loss_tangent 0.02))'
STACKUP='(stackup '+' '.join([layer('F.SilkS','Top Silk Screen',' (color "White")'),layer('F.Paste','Top Solder Paste'),
 layer('F.Mask','Top Solder Mask',' (color "Black") (thickness 0.01)'),layer('F.Cu','copper',' (thickness 0.035)'),diel(1,0.2,'prepreg'),
 layer('In1.Cu','copper',' (thickness 0.035)'),diel(2,1.04,'core'),layer('In2.Cu','copper',' (thickness 0.035)'),diel(3,0.2,'prepreg'),
 layer('B.Cu','copper',' (thickness 0.035)'),layer('B.Mask','Bottom Solder Mask',' (color "Black") (thickness 0.01)'),layer('B.Paste','Bottom Solder Paste'),
 layer('B.SilkS','Bottom Silk Screen',' (color "White")'),'(copper_finish "ENIG") (dielectric_constraints no))'])
def save():
 if board=='carrier':
  for x,y in [(44.75,4.75),(44.75,24.75)]:
   keepout('Boss keepout',['B.Cu'],[(x+2.75*math.cos(i*math.pi/8),y+2.75*math.sin(i*math.pi/8)) for i in range(16)])
 elif V11:
  keepout('No tracks under IIS3DWB',['B.Cu'],[(8.9,9.25),(11.9,9.25),(11.9,11.75),(8.9,11.75)])
  keepout('No tracks between IIS3DWB pads',['F.Cu'],[(9.9,10.2),(10.9,10.2),(10.9,10.8),(9.9,10.8)])
 for l in ['In1.Cu','In2.Cu']:
  seg.append(f'(zone (net {nets["GND"]}) (net_name "/GND") (layer "{l}") (hatch edge 0.5) (connect_pads yes (clearance 0.2)) (min_thickness 0.2) (fill yes (thermal_gap 0.3) (thermal_bridge_width 0.3)) (polygon (pts (xy 99 79) (xy 155 79) (xy 155 111) (xy 99 111))))')
 pre='''(kicad_pcb (version 20240108) (generator "pcbnew") (general (thickness 1.6)) (paper "A4")
 (layers (0 "F.Cu" signal) (1 "In1.Cu" power) (2 "In2.Cu" signal) (31 "B.Cu" signal)
 (32 "B.Adhes" user) (33 "F.Adhes" user) (34 "B.Paste" user) (35 "F.Paste" user)
 (36 "B.SilkS" user) (37 "F.SilkS" user) (38 "B.Mask" user) (39 "F.Mask" user)
 (40 "Dwgs.User" user) (41 "Cmts.User" user) (42 "Eco1.User" user) (43 "Eco2.User" user)
 (44 "Edge.Cuts" user) (45 "Margin" user) (46 "B.CrtYd" user) (47 "F.CrtYd" user)
 (48 "B.Fab" user) (49 "F.Fab" user))
 (setup '''+STACKUP+''' (pad_to_mask_clearance 0) (aux_axis_origin 100 80) (grid_origin 100 80))'''
 file=board+'.kicad_pcb';write(file,pre+'\n'+'\n'.join(seg)+')')
 path=str((folder/file).absolute())
 b=pcb.LoadBoard(path)
 for f in b.GetFootprints():
  bottom=f.GetReference() in carrier_rev_a.BOTTOM if board=='carrier' else str(f.GetFPID().GetLibItemName()) in LEGACY_BOTTOM
  if bottom:f.Flip(f.GetPosition(),True)
 pcb.ZONE_FILLER(b).Fill(b.Zones())
 pcb.SaveBoard(path,b)
 print('pads',len(b.GetPads()),'segments+vias',len(b.GetTracks()))
if __name__=='__main__':
 board_args=sys.argv[1:]
 selected=board_args.pop(0).split(',') if board_args and board_args[0] in ('carrier','vibration','carrier,vibration') else ['vibration','carrier']
 for board in selected:
  g.init(board);folder=g.folder;parts=g.parts
  setup()
  args='75 VS GND SCK V3 INT1 MOSI INT2 CS1 MISO'.split() if board=='vibration' else board_args
  if os.environ.get('PCB_V1_PLACEMENT_ONLY')!='1':route(args)
  save()
