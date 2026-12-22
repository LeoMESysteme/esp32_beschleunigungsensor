from pathlib import Path
import math,sys,uuid,os,re,json,subprocess,csv,tempfile
import pcbnew as pcb
import carrier_rev_a
apply_placement = True
T=Path(os.environ.get('PCB_V1_BUILD') or Path(tempfile.gettempdir())/'pcb-v1-build')
T.mkdir(parents=True,exist_ok=True)
K=Path(sys.executable).parents[1]/'share/kicad'
out=Path(os.environ['PCB_V1_OUTPUT']) if 'PCB_V1_OUTPUT' in os.environ else Path(__file__).resolve().parents[1]
def uid(s):return str(uuid.uuid5(uuid.NAMESPACE_URL,'local:v1:'+board+s))
def dims(x,y):return f'{x:.5f} {y:.5f}'
def rows(n,x,y,w,h):return [(side*x,i*y,w,h) for side in (-1,1) for i in [side*(-j+(n-1)/2) for j in (range(n) if side==-1 else range(n))]]
def header(n,m=2,d=1.27):
 return [((i%m-(m-1)/2)*d,(i//m-(n-1)/2)*d,.92,.92,.56) for i in range(n*m)]
def two(x,w,h):return [(-x,0,w,h),(x,0,w,h)]
fp={'R0603':(2.85,1.4,two(.825,.85,.95)),'C0603':(3,1.5,two(.775,.9,.95)),
'Link':(2.85,1.4,two(.825,.85,.95)),'R0805':(3.55,1.85,two(1.025,1.1,1.4)),
'SC70_6':(3,2.5,rows(3,.95,.65,.65,.4)),'VSSOP8':(6.4,3.55,rows(4,2.1125,.65,1.625,.5)),
'SOT23':(3.9,3.45,[(-.9375,-.95,1.475,.6),(-.9375,.95,1.475,.6),(.9375,0,1.475,.6)]),
'SMA':(6.7,3.25,two(2.15,1.8,1.8)),'SOD123':(4.4,2.15,two(1.65,.9,1.0)),
'LGA14':(3.6,3.1,[(-1.1625,y,.625,.32) for y in (-.75,-.25,.25,.75)]+[(x,.9125,.32,.625) for x in (-.5,0,.5)]+[(1.1625,y,.625,.32) for y in (.75,.25,-.25,-.75)]+[(x,-.9125,.32,.625) for x in (.5,0,-.5)]),
'Stack_2x04':(3,5.6,header(4)),'Port_2x06':(3,8.15,header(6)),
'Speed_3':(6.6,2.65,[(-2,0,1.45,1.45,.85),(0,0,1.45,1.45,.85),(2,0,1.45,1.45,.85)]),
'UART_3':(4.35,1.85,[(-1.27,0,.95,.95,.56),(0,0,.95,.95,.56),(1.27,0,.95,.95,.56)]),
'Probe':(1.3,1.3,[(0,0,.85,.85)]),'Hole':(5.1,5.1,[(0,0,2.6,2.6,2.6)]),
'XIAO':(21.3,19.5,[(7.62-i*2.54,(1 if i<2 else 1)*sign*[7.355,7.99,8.08,8.08,8.08,8.08,8.08][i],2 if i==0 else 1.95,[1.8,2.55,2.75,2.75,2.75,2.75,2.75][i]) for sign in (-1,1) for i in (range(7) if sign<0 else reversed(range(7)))])}
# Hirose DF40 at 1.5 mm stacking height, 12 contacts and 4 retention tabs, pads from the
# recommended PCB patterns (DF40 catalogue p. 8 and 14). Contact i sits in column i//2 and row i%2.
# Receptacle DF40B-12DS-0.4V on the carrier: 0.2 x 0.7 mm pads, rows 2.38 mm apart inside,
# retention tabs 1.2 mm beyond the last contact with 0.4 x 0.7 mm pads (as in the KiCad 10
# footprint Hirose_DF40B-12DS-0.4V_2x06-1MP_P0.4mm, which also matches every other pad here). Plug DF40C-12DP-0.4V on the daughterboard underside: 0.23 x 0.66 mm pads,
# rows 2.05 mm apart inside, 0.35 mm corner tabs 0.3 mm beyond the last contact. The plug pads are
# mirrored in y here because the footprint is flipped to the bottom side at 90 degrees, so that
# contact i lands above receptacle contact i.
def df40(row,pw,ph,tab,tw,s=1):
 return [((i//2-2.5)*.4,s*(row if i%2 else -row),pw,ph) for i in range(12)]+[(x,s*y,tw,ph) for x in (-tab,tab) for y in (-row,row)]
fp['DF40_Rcpt_12']=(5.4,4.0,df40(1.54,.2,.7,2.2,.4))
fp['DF40_Plug_12']=(4.3,3.4,df40(1.355,.23,.66,1.475,.35,-1))
fp['Speed_5']=(2.65,10.6,[(0,i*2,1.4,1.4,.85) for i in range(-2,3)])
fp['SOD323']=(3.25,1.7,two(1.05,.60,.45))
fp['Bridge']=(2.15,1.45,two(.49,.78,.95))
carrier_rev_a.footprints(fp, rows, two)

def add(ref,val,foot,x,y,nets,pins='',angle=0,dnp=False):
 ns=nets.split()
 ps=pins.split() if pins else [str(i+1) for i in range(len(ns))]
 assert len(ns)==len(ps)==len(fp[foot][2]),ref
 parts[ref]=(val,foot,x,y,ns,ps,angle,dnp)
def r(i,v,x,y,a,b,ang=0,dnp=False,foot='R0603'):add('R'+str(i),v,foot,x,y,a+' '+b,'',ang,dnp)
def c(i,v,x,y,a,b='GND',ang=0):add('C'+str(i),v,'C0603',x,y,a+' '+b,'',ang)
def tp(i,x,y,net):add('TP'+str(i),net,'Probe',x,y,net)
def design():
 global groups
 if board=='carrier':
  groups=carrier_rev_a.design(sys.modules[__name__])
  return
 for i,y in enumerate([4.75,24.75]):add('H'+str(i+1),'M2.5','Hole',9.75,y,'-')
 # J1 (D3): SPI with INT1, I2C, a second interrupt and chip select. Odd contacts form the row
 # towards the IIS3DWB and carry the sensor signals; the other row carries GND and the
 # contacts this daughterboard leaves open. Contacts 13-16 are the retention tabs.
 pins='3V3 GND SDI SDA SDO SCL SCK INT2 CS CS2 INT1 GND MP1 MP2 MP3 MP4'
 if board=='vibration':add('J1','SENSOR','DF40_Plug_12',14.8,14.8,'V3 GND MOSI - MISO - SCK INT2 CS1 - INT1 GND - - - -',pins,90)
 if board=='vibration':
  add('U1','IIS3DWBTR','LGA14',10.4,10.5,'MISO GND GND INT1 VS GND GND VS INT2 - - CS1 SCK MOSI','SDO RES RES INT1 VDDIO GND GND VDD INT2 RES RES CS SPC SDI')
  c(1,'100n',10.25,12.95,'VS')
  c(2,'100n',13.15,10.25,'VS',ang=90)
  r(1,'10k',13.5,7.55,'CS1','VS')
  r(2,'4R7',14.5,19.25,'VS','V3')
  c(3,'1u',10.2,15,'VS')
  tp(1,11,18,'GND');tp(2,9,18,'VS')
  return


def schematic():
 forms={}; labels=[]; symbols=[]
 def ef(sz=1.27,just='',hide=False):return f'(effects (font (size {sz} {sz})) '+(f'(justify {just})' if just else '')+(' (hide yes)' if hide else '')+')'
 def prop(n,v,x,y,h=False):return f'(property "{n}" "{v}" (at {dims(x,y)} 0) {ef(hide=h)})'
 def txt(x,y,t,z=1.45):labels.append(f'(text "{t}" (exclude_from_sim no) (at {x} {y} 0) {ef(z,"left")} (uuid "{uid(t+str(x)+(":"+str(y) if board=="carrier" else ""))}"))')
 def group(x,y,w,h,t):
  labels.append(f'(rectangle (start {x} {y}) (end {x+w} {y+h}) (stroke (width 0.254) (type default) (color 39 104 118 1)) (fill (type none)) (uuid "{uid(t+"box")}"))')
  txt(x+4,y+6,t,1.96)
 def place(ref,x,y):
  x=round(x/1.27)*1.27;y=round(y/1.27)*1.27
  assert ref not in done,ref
  v,f,_,_,ns,ps,_,dn=parts[ref]; n=len(ns)
  short=ref[0] in 'RCDFL' and n==2; mw=2.54 if short else 10.16 if n>1 else 1.27
  sy=max(1.27,math.ceil(n/2)*1.27)
  nm={'R':'Resistor','C':'Capacitor','D':'Diode','T':'Test','H':'Mount'}.get(ref[0],f)
  supplylink=ref=='R2' and board=='vibration'
  if board=='carrier' and not short and n>1: nm=ref+'_'+f
  if supplylink:nm='Feed_'+('L' if board=='vibration' else 'R')
  pre=ref.rstrip('0123456789')
  if ref[0]=='H':n=0
  pp=[];ins=[]
  for i,name in enumerate(ps[:n]):
   side=-1 if i<(n+1)//2 else 1
   px=side*(mw+2.54);py=sy-1.27-2.54*(i if side<0 else n-1-i)
   kind='passive'
   if supplylink:kind='power_out' if i==int(board=='carrier') else 'power_in'
   if f=='XIAO':kind=['input','input','bidirectional','output','bidirectional','output','output','input','output','input','output','power_out','power_out','power_out'][i]
   if f=='XIAO_S3':kind=['input','input','input','output','bidirectional','output','output','input','output','input','output','power_out','power_out','power_out','output','input','output'][i]
   if f=='SC70_6':kind=['power_in','power_in','input','passive','passive','power_out'][i]
   if f=='VSSOP8':kind=['power_in','bidirectional','bidirectional','power_in','input','bidirectional','bidirectional','power_in'][i]
   if f=='WSON10_DSK':kind=['power_out','passive','power_in','passive','passive','input','input','passive','power_in','input','passive'][i]
   if f=='SC70_5':kind=['passive','input','power_in','output','power_in'][i]
   if f=='QFN16_RGT':kind=(['input']+['bidirectional']*4+['power_in']+['bidirectional']*4+['open_collector','input','bidirectional','power_in','power_in','input','passive'])[i]
   if f=='SD_NAND':kind=['bidirectional','input','input','power_in','input','tri_state','bidirectional','power_in','passive'][i]
   if f=='TSSOP28':kind=(['power_in','power_in','input','output','power_in','power_in','input','input','passive','passive']+['input']*10+['power_in','passive','input','input','input','input','input','output'])[i]
   if f=='LGA14':kind=['tri_state','input','input','output','power_in','power_in','power_in','power_in','output','passive','passive','input','input','input'][i]
   if f=='DF40_Plug_12' and i in (0,1):kind='power_out'
   pp.append(f'(pin {kind} line (at {dims(px,py)} {0 if side<0 else 180}) (length 2.54) (name "{name}" {ef(1.02)}) (number "{i+1}" {ef(1.02)}))')
   ins.append(f'(pin "{i+1}" (uuid "{uid(ref+":"+name+str(i))}"))')
   xx=x+px; yy=y-py; ex=xx+side*(2.54 if short else 3.81);key=ref+'-'+str(i)
   if ns[i]=='-':
    labels.append(f'(no_connect (at {dims(xx,yy)}) (uuid "{uid(key+"NC")}"))');continue
   labels.append(f'(wire (pts (xy {dims(xx,yy)}) (xy {dims(ex,yy)})) (stroke (width 0) (type default)) (uuid "{uid(key+"w")}"))')
   labels.append(f'(label "{ns[i]}" (at {dims(ex,yy)} {180 if side<0 else 0}) {ef(1.16,"right bottom" if side<0 else "left bottom")} (uuid "{uid(key+"l")}"))')
  def line(s):return '(polyline (pts '+''.join(f'(xy {a} {b})' for a,b in s)+') (stroke (width 0.254) (type default)) (fill (type none)))'
  body=f'(rectangle (start {-mw} {sy}) (end {mw} {-sy}) (stroke (width 0.254) (type default)) (fill (type background)))'
  if pre=='C':body=''.join(line([(s*2.54,0),(s*.508,0)])+line([(s*.508,1.5),(s*.508,-1.5)]) for s in (-1,1))
  if pre=='D' and short:body=line([(-2.54,0),(2.54,0)])+line([(-1.27,-1.27),(-1.27,1.27)])+line([(-1.27,0),(1.27,1.27),(1.27,-1.27),(-1.27,0)])
  if n<=1:body='(circle (center 0 0) (radius 1.27) (stroke (width 0.254) (type default)) (fill (type none)))'
  hide='(pin_numbers hide) (pin_names (offset 0.5) hide)' if short or n<=1 else '(pin_names (offset 0.7))'
  forms[nm]=f'(symbol "V1:{nm}" {hide} (exclude_from_sim no) (in_bom yes) (on_board yes) '+prop('Reference',pre,0,sy+5.08)+prop('Value',nm,0,sy+2.54)+prop('Footprint','',0,0,True)+prop('Datasheet','',0,0,True)+f' (symbol "{nm}_0_1" {body}) (symbol "{nm}_1_1" '+''.join(pp)+'))'
  props=prop("Reference",ref,x,y-sy-(1.9 if short or n<=1 else 4.7))+prop("Value",v,x,y+sy+2.1 if short or n<=1 else y-sy-2.1)+prop("Footprint","V1:"+f,x,y,True)+prop("Datasheet","",x,y,True)
  symbols.append(f'(symbol (lib_id "V1:{nm}") (at {dims(x,y)} 0) (unit 1) (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp {"yes" if dn else "no"}) (uuid "{uid(ref)}") {props} '+''.join(ins)+f' (instances (project "{board}" (path "/{root}" (reference "{ref}") (unit 1)))))')
  done.add(ref)
 done=set()
 def col(x,y,names,p=13):
  for i,ref in enumerate(names.split()):place(ref,x,y+i*p)
 if board=='carrier':
  txt(15,17,'ESP32-S3    /    SENSOR CARRIER',3.3)
  txt(450,17,'REV A    /    PROTOTYPE     +     USB    /    SPI',2.2)
  def panel(index,title):
   nonlocal bx,by
   bx,by=15+(index%4)*142,25+(index//4)*170
   group(bx,by,138,163,chr(65+index)+'    /    '+title)
  def row(y,refs):
   names=refs.split()
   for ref,x in zip(names,{1:[70],2:[35,103],3:[23,69,115]}[len(names)]):
    place(ref,bx+x,by+y)
  def note(y,t,size=1.5):txt(bx+5,by+y,t,size)
  bx=by=0
  panel(0,'XIAO ESP32-S3   /   UART')
  row(35,'U1 P5')
  note(58,'Service header P5 uses 3.3 V logic. Cross TX and RX.')
  note(69,'Bottom contacts on U1',1.8)
  note(78,'TP5    GPIO39    ADC_SCLK     /     TP4    GPIO40    ADC_DOUT')
  note(86,'TP3    GPIO41    SD_CS')
  note(100,'Carrier test points',1.8)
  row(113,'TP1 TP2 TP3')
  row(130,'TP4 TP5')
  note(146,'TP5 on the carrier is GND for an optional M8 flange bond.')
  note(154,'TP4 on the carrier measures battery voltage after F1.')
  panel(1,'Battery input   /   3.3 V converter')
  row(29,'P2 D1')
  row(49,'F1 C1 C2')
  row(72,'U3 L1')
  row(94,'R2 C5 R1')
  row(110,'C3 C4')
  row(127,'R3 R4 C6')
  note(144,'R1 open for USB. Disconnect battery before connecting USB.')
  note(154,'Verify reverse current and GPIO3 boot behavior before fitting R1.')
  panel(2,'I2C   /   Power control')
  row(34,'U2 C7')
  row(59,'R5 R6 R7')
  row(79,'R8 R9 R10')
  row(99,'R12 R13')
  note(116,'Set output latches low before enabling outputs.',1.7)
  note(128,'U2.P1    speed supply      U2.P2    SD NAND      U2.P3    SPI supply')
  note(140,'DMS only    /    U2.P4 and U2.P5 select the ADC input.')
  note(151,'U2.P6 controls PDWN. U2.P7 enables the bridge supply.')
  panel(3,'M8   /   Shared port and SPI option')
  row(29,'P4 D2')
  row(55,'U8 C8')
  row(77,'C9 R31 R36')
  row(95,'R30 R15')
  row(113,'R29 R14')
  note(131,'R14 is a link. Fit 33R at the external MISO source.')
  note(142,'Solder the M8 leads to P4 by number. See the table in H.')
  note(153,'For DMS retain P4 and TP5 in this section.')
  panel(4,'Speed   /   Schmitt inputs A and B')
  row(25,'P1 U4')
  row(43,'C14 R22')
  row(61,'U5 U6')
  for i,pair in enumerate(['D4 R16 R18','D5 R17 R19','D6 C10 C12','D7 C11 C13']):
   row(77+13*i,pair)
  row(131,'D8 D9')
  row(147,'R20 R21')
  panel(5,'SD NAND   /   Shared SPI bus')
  row(30,'U7 U9')
  row(53,'C15 C16')
  row(74,'R23 R24 R25')
  row(95,'R26 R27 R28')
  note(115,'Bus sequence',1.8)
  note(126,'Power both SPI loads before clocking. Hold both selects high.')
  note(137,'Select one slave at a time. Check MISO release between transfers.')
  note(148,'Quiesce SPI before removing power from either device.')
  panel(6,'DMS option   /   Bridge ADC')
  row(38,'U12 U13')
  row(68,'R40 C26')
  row(85,'R41 C22 R42')
  row(102,'R44 C23 R45')
  row(119,'R46 C24 C25')
  row(136,'C21')
  note(153,'AIN1, gain 128, 10 SPS. Verify bridge offset and span.')
  panel(7,'M8 harness   /   Mounting')
  for i,values in enumerate([('P4','Binder','IIS3DWB','DMS'),
     ('1','Brown','MOSI','+Ud'),('2','White','CS','-Ud'),
     ('3','Blue','SCK','Open'),('4','Black','GND','-Us'),
     ('5','Grey','MISO','Open'),('6','Pink','3.3 V','+Us')]):
   for x,value in zip([6,30,70,110],values):txt(bx+x,by+21+i*10,value,1.8)
  note(96,'Use one sensor population per assembly.',1.8)
  note(106,'Always fit P4. Never fit R36 and R40 together.')
  note(116,'DMS leaves contacts 3 and 5 open.')
  row(138,'H1 H2')
  note(155,'Confirm clearances with the enclosure and harness fitted.')
  txt(17,374,'SPI    /    Fit section D. Leave section G and R12, R13 open. This is the default population.',1.9)
  txt(17,384,'DMS    /    Fit section G, R12 and R13. Omit U8, D2, C8, C9, R14, R15, R29, R30, R31 and R36.',1.9)
  txt(245,384,'Label P1 and P2 at both ends. Battery positive lands on ground if swapped.',1.9)
  txt(17,394,'SPEED    /    Default input is 5 V push-pull. The USB-powered open-collector option adds R22, R20, R21, D8 and D9.',1.9)
 else:
  txt(16,18,'02    /    VIBRATION CARD     +     IIS3DWB',3)
  group(15,27,135,81,'A    /    Sensor and stack')
  place('U1',51,62);place('J1',116,62)
  place('R1',52,91);place('R2',115,91)
  group(155,27,126,81,'B    /    Local bypass and probes')
  col(187,49,'C1 C2 C3',19);col(246,49,'TP1 TP2',19)
  txt(161,99,'C1 at pin 5.   C2 at pin 8.   VS follows the unswitched V3 rail.')
  group(15,114,266,47,'C    /    Installation')
  place('H1',38,138);place('H2',72,138)
  txt(95,133,'Clamp through H1 and H2 with matched rigid spacers. Confirm pin 1 on both boards.')
  txt(95,141,'Keep INT1 low or floating at startup. Pins 10 and 11 are soldered and open.')
  txt(95,149,'Check supply rise, axis orientation and vibration transfer before calibration.')
 assert done==set(parts),set(parts)-done
 lib='\n'.join(forms.values())
 write('V1.kicad_sym','(kicad_symbol_lib (version 20231120) (generator "kicad_symbol_editor")\n'+lib.replace('"V1:','"')+')')
 revision='A PROTOTYPE' if board=='carrier' else 'V1.0 DRAFT'
 title=f'(title_block (title "Sensor node  /  {board.upper()}") (rev "{revision}") (comment 1 "Review only - no fabrication release"))'
 write(board+'.kicad_sch',f'(kicad_sch (version 20231120) (generator "eeschema") (uuid "{root}") (paper "{"A2" if board=="carrier" else "A4"}") {title}\n(lib_symbols {lib})\n'+'\n'.join(labels+symbols)+'\n(sheet_instances (path "/" (page "1"))))')


def write(file,s): (folder/file).write_text(s+'\n',encoding='utf8')
def init(name):
 global board,folder,root,parts
 board=name; folder=out/board;root=uid('root');parts={}
 (folder/'V1.pretty').mkdir(parents=True,exist_ok=True)
 design()
 for f,s in [('fp','V1.pretty'),('sym','V1.kicad_sym')]:
  write(f+'-lib-table',f'({f}_lib_table (version 7) (lib (name "V1")(type "KiCad")(uri "\${{KIPRJMOD}}/{s}")(options "")(descr "Sensor node V1")))'.replace('\\$','$'))
 pr=json.loads((K/'template/kicad.kicad_pro').read_text())
 pr['meta']['filename']=board+'.kicad_pro'
 pr['board']['design_settings'].update(meta={'version':2},rules=dict(min_clearance=.15,min_copper_edge_clearance=.25,min_hole_clearance=.2,min_hole_to_hole=.25,min_track_width=.15,min_via_annular_width=.12,min_via_diameter=.6,min_through_hole_diameter=.3))
 pr['net_settings']=dict(classes=[dict(name='Default',clearance=.15,track_width=.16,via_diameter=.6,via_drill=.3)],meta=dict(version=3))
 pr['sheets']=[[root,board]]
 write(board+'.kicad_pro',json.dumps(pr,indent=2))
 schematic()
 with open(folder/'bom.csv','w',encoding='utf-8',newline='') as csvf:
  writer=csv.writer(csvf,lineterminator='\n');writer.writerow(['Reference','Value or candidate','Footprint','Assembly','X mm','Y mm','Angle deg']+(['Side','DMS assembly'] if board=='carrier' else []))
  for ref,(v,f,x,y,ns,ps,a,dn) in parts.items():
   assembly='DNP' if dn else 'Mechanical' if f in ('Hole','Probe') else 'Bridge' if f=='Bridge' else 'Fit'
   record=[ref,v,f,assembly,round(x,4),round(y,4),a]
   if board=='carrier':
    dms=assembly
    if ref in groups['M8 sensor port / DMS option'] or ref in ('R12','R13'):dms='Fit'
    if ref in groups['M8 sensor port / SPI option'] and ref not in ('P4','TP5'):dms='DNP'
    record.extend(['B' if ref in carrier_rev_a.BOTTOM else 'F',dms])
   writer.writerow(record)
if __name__=='__main__':
 for name in sys.argv[1:] or ['carrier','vibration']:
  init(name)
