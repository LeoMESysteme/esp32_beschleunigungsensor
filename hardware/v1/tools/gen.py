from pathlib import Path
import math,sys,uuid,os,re,json,subprocess,csv,tempfile
import pcbnew as pcb
T=Path(os.environ.get('PCB_V1_BUILD') or Path(tempfile.gettempdir())/'pcb-v1-build')
T.mkdir(parents=True,exist_ok=True)
K=Path(sys.executable).parents[1]/'share/kicad'
out=Path(__file__).resolve().parents[1]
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
def add(ref,val,foot,x,y,nets,pins='',angle=0,dnp=False):
 ns=nets.split()
 ps=pins.split() if pins else [str(i+1) for i in range(len(ns))]
 assert len(ns)==len(ps)==len(fp[foot][2]),ref
 parts[ref]=(val,foot,x,y,ns,ps,angle,dnp)
def r(i,v,x,y,a,b,ang=0,dnp=False,foot='R0603'):add('R'+str(i),v,foot,x,y,a+' '+b,'',ang,dnp)
def c(i,v,x,y,a,b='GND',ang=0):add('C'+str(i),v,'C0603',x,y,a+' '+b,'',ang)
def tp(i,x,y,net):add('TP'+str(i),net,'Probe',x,y,net)
def design():
 for i,y in enumerate([4.75,24.75]):add('H'+str(i+1),'M2.5','Hole',9.75,y,'-')
 # J1 (D3): SPI with INT1, I2C, a second interrupt and chip select. Odd contacts form the row
 # towards the IIS3DWB and carry the sensor signals; the other row carries GND and the
 # contacts this daughterboard leaves open. Contacts 13-16 are the retention tabs.
 pins='3V3 GND SDI SDA SDO SCL SCK INT2 CS CS2 INT1 GND MP1 MP2 MP3 MP4'
 if board=='vibration':add('J1','SENSOR','DF40_Plug_12',14.8,14.8,'V3 GND MOSI - MISO - SCK INT2 CS1 - INT1 GND - - - -',pins,90)
 else:add('J1','SENSOR','DF40_Rcpt_12',14.8,14.8,'V3 GND MOSI SDA MISO SCL SCK INT2 CS1 CS2_S INT1 GND - - - -',pins,90)
 if board=='vibration':
  add('U1','IIS3DWBTR','LGA14',10.4,10.5,'MISO GND GND INT1 VS GND GND VS INT2 - - CS1 SCK MOSI','SDO RES RES INT1 VDDIO GND GND VDD INT2 RES RES CS SPC SDI')
  c(1,'100n',10.25,12.95,'VS')
  c(2,'100n',13.15,10.25,'VS',ang=90)
  r(1,'10k',13.5,7.55,'CS1','VS')
  r(2,'4R7',14.5,19.25,'VS','V3')
  c(3,'1u',10.2,15,'VS')
  tp(1,11,18,'GND');tp(2,9,18,'VS')
  return
 add('U1','XIAO ESP32S3','XIAO',42.983,14.75,'RPM_A IRQ STRAP CS1_IO SDA SCL TX RX SCK_IO MISO MOSI_IO V3 GND VBUS','D0_IO1 D1_IO2 D2_IO3 D3_IO4 D4_IO5 D5_IO6 D6_TX D7_RX D8_IO7 D9_IO8 D10_IO9 3V3 GND 5V')
 add('J2','FRONT END','Port_2x06',20,15,'V3 GND SDA SCL DRDY CS2 GND GND SCK MOSI MISO VMEAS','VLOG GND SDA SCL DRDY CS2 GND GND SCK SDI SDO VSW')
 add('J3','SPEED','Speed_5',1.85,14.75,'J3_1 J3_2 J3_3 J3_4 J3_5','P1 P2 P3 P4 P5')
 add('J4','DEBUG','UART_3',30,27,'TX RX GND','TX RX GND')
 add('U2','TCA9536DGKR','VSSOP8',26.15,15.2,'EN_M EN_E - GND - SCL SDA V3','P0 P1 P2 GND P3 SCL SDA VCC')
 c(1,'100n',27.72,12.65,'V3')
 for i,x,y,vin,en,rail,vo in [(3,25.15,21,'V3','EN_M','SW_M','VMEAS'),(4,20.5,5,'VIN_E','EN_E','SW_E','ENC_RAW')]:
  add('U'+str(i),'TPS22919DCKR','SC70_6',x,y,f'{vin} GND {en} - {rail} {rail}','VIN GND ON NC QOD VOUT')
  c(2*i-4,'1u',x-1.6,y-2.25,vin)
  c(2*i-3,'1u',x+1.6,y-(2.55 if i==4 else 2.25),rail)
  r(i-2,'2k7 1%',x-1.65,y+2.25,en,'GND')
  r(i,'0R',x+1.7,y+(3 if i==4 else 2.25),rail,vo,foot='R0805')
 r(5,'0R',36.5,27.55,'VBUS','V5',foot='R0805')
 r(6,'22R',38.9,25.45,'SCK','SCK_IO')
 r(7,'22R',42.3,25.45,'MOSI','MOSI_IO')
 r(8,'22R',43.9,3.95,'CS1','CS1_IO')
 r(9,'22R DNP',45.15,1.8,'CS2','STRAP',dnp=True)
 r(10,'10k',40.75,3.95,'V3','CS1')
 r(11,'10k',30.35,20.65,'CS2','V3')
 r(12,'4k7',30.75,11.05,'V3','SDA')
 r(13,'4k7',30.75,12.65,'V3','SCL')
 r(14,'OPEN',37.4,2.0,'INT1','IRQ',dnp=True,foot='Bridge')
 r(15,'OPEN',40.5,2.15,'DRDY','IRQ',dnp=True,foot='Bridge')
 # J1 INT2 and CS2 have no free XIAO pin: bridges share IRQ (D1) and CS2 (D2 through R9).
 r(34,'OPEN',34.1,3.85,'INT2','IRQ',dnp=True,foot='Bridge')
 r(35,'OPEN',11.3,20.6,'CS2_S','CS2',dnp=True,foot='Bridge')
 r(33,'0R',34.1,2.0,'RPM_B','IRQ')  # Default speed track B; fitted part instead of a no-paste bridge (V1.1 plan R10)
 for i,(link,func) in enumerate([(16,'ENC_RAW'),(22,'GND'),(23,'PULSE_A'),(24,'PULSE_B'),(25,'AUX')]):
  y=10.75+2*i
  r(link,'0R DNP' if i in (0,4) else '0R',8.35,y,'J3_'+str(i+1),func,dnp=i in (0,4))
  add('D'+str(i+3),['5V TVS TBD','TVS TBD','PESD24VS1UA','PESD24VS1UA','TVS TBD'][i],'SOD323',4.98,y,'J3_'+str(i+1)+' GND','K A',dnp=i in (0,1,4))
 r(17,'10k',11.35,12.75,'PULSE_A','MID_A')
 r(18,'10k',25.55,8.65,'MID_A','BASE_A')
 r(19,'10k',25.55,6.85,'GND','BASE_A')
 add('Q1','MMBT3904','SOT23',24.1,11.25,'BASE_A GND RPM_A','B E C')
 r(20,'10k',27.72,11.05,'V3','RPM_A')
 r(21,'4k7 DNP',14.25,3.8,'ENC_RAW','PU_A',dnp=True)
 add('D2','1N4148W','SOD123',14.8,6.05,'PULSE_A PU_A','K A',dnp=True)
 c(6,'100p',24.15,5.15,'BASE_A')
 c(7,'4u7',45.35,25.38,'V3')
 r(26,'10k',11.35,16.75,'PULSE_B','MID_B')
 r(27,'10k',28.65,9.1,'MID_B','BASE_B')
 r(28,'10k',26,1.9,'GND','BASE_B')
 add('Q2','MMBT3904','SOT23',29.88,5.9,'BASE_B GND RPM_B','B E C')
 r(29,'10k',30.55,2.25,'V3','RPM_B')
 r(30,'4k7 DNP',14.25,25.8,'ENC_RAW','PU_B',dnp=True)
 add('D8','1N4148W','SOD123',14.8,23.5,'PULSE_B PU_B','K A',dnp=True)
 c(8,'100p',26.75,4.35,'BASE_B',ang=90)
 r(31,'0R',14.7,8.15,'V5','VIN_E')
 r(32,'0R DNP',11.5,8.15,'V3','VIN_E',dnp=True)
 tp(13,11.3,18.75,'AUX');tp(14,31.25,9.1,'RPM_B')
 for i,(net,x,y) in enumerate([('SCK',35,25.3),('MISO',36.65,25.3),('MOSI',40.4,27.7),('CS1',42.7,1.65),('SDA',31.4,18.3),('SCL',29.9,18.3),('GND',33.8,27.25),('VMEAS',29.6,23.5),('RPM_A',31.15,15.2),('V3',44.3,27.75),('VBUS',38.95,27.65),('INT1',18.9,21)],1):tp(i,x,y,net)



def schematic():
 forms={}; labels=[]; symbols=[]
 def ef(sz=1.27,just='',hide=False):return f'(effects (font (size {sz} {sz})) '+(f'(justify {just})' if just else '')+(' (hide yes)' if hide else '')+')'
 def prop(n,v,x,y,h=False):return f'(property "{n}" "{v}" (at {dims(x,y)} 0) {ef(hide=h)})'
 def txt(x,y,t,z=1.45):labels.append(f'(text "{t}" (exclude_from_sim no) (at {x} {y} 0) {ef(z,"left")} (uuid "{uid(t+str(x))}"))')
 def group(x,y,w,h,t):
  labels.append(f'(rectangle (start {x} {y}) (end {x+w} {y+h}) (stroke (width 0.254) (type default) (color 39 104 118 1)) (fill (type none)) (uuid "{uid(t+"box")}"))')
  txt(x+4,y+6,t,1.96)
 def place(ref,x,y):
  x=round(x/1.27)*1.27;y=round(y/1.27)*1.27
  assert ref not in done,ref
  v,f,_,_,ns,ps,_,dn=parts[ref]; n=len(ns)
  short=ref[0] in 'RCD'; mw=2.54 if short else 10.16 if n>1 else 1.27
  sy=max(1.27,math.ceil(n/2)*1.27)
  nm={'R':'Resistor','C':'Capacitor','D':'Diode','T':'Test','H':'Mount'}.get(ref[0],f)
  supplylink=(ref in ('R5','R31') and board=='carrier') or (ref=='R2' and board=='vibration')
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
   if f=='SC70_6':kind=['power_in','power_in','input','passive','passive','power_out'][i]
   if f=='VSSOP8':kind=['bidirectional']*3+['power_in','bidirectional','input','bidirectional','power_in'];kind=kind[i]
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
  if pre=='D':body=line([(-2.54,0),(2.54,0)])+line([(-1.27,-1.27),(-1.27,1.27)])+line([(-1.27,0),(1.27,1.27),(1.27,-1.27),(-1.27,0)])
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
  txt(15,17,'01    /    MODULAR SENSOR NODE     +     CARRIER',3.3)
  txt(305,17,'V1.0   /   ENGINEERING DRAFT     •     USB ONLY',1.8)
  group(15,26,118,110,'A    /    Host and sensor bus')
  place('U1',47,57);place('J1',104,57)
  col(43,83,'R6 R7 R8 R10');col(102,83,'R9 R11 R14 R15');col(73,83,'R34 R35')
  group(138,26,128,110,'B    /    Auxiliary measurement card')
  place('J2',170,57);place('U2',232,57)
  col(169,82,'R12 R13 C1');col(231,82,'R1 R2 C7')
  txt(143,119,'V3 = always-on logic.   VMEAS = switched analog domain.')
  txt(143,126,'Keep MISO high-Z when idle.   Reserve 0x41 for U2.')
  group(271,26,133,110,'C    /    Switched supplies')
  for x,i in [(303,3),(370,4)]:
   place('U'+str(i),x,53);col(x,74,f'C{2*i-4} C{2*i-3} R{i}')
  place('R5',303,114);txt(342,114,'Encoder supply link in section E.')
  txt(276,127,'R5 measures the VBUS branch only.   R16 open by default.')
  group(409,26,169,110,'D    /    Service, probe points and boot options')
  place('J4',438,52);place('H1',487,52);place('H2',527,52)
  for i in range(14):place('TP'+str(i+1),433+i%4*41,74+i//4*16)
  group(15,145,263,141,'E    /    Cable entry   /   5-way, proposed bench mapping only')
  place('J3',48,188)
  col(109,166,'D3 D4 D5 D6 D7',15)
  col(171,166,'R16 R22 R23 R24 R25',15)
  col(238,166,'R31 R32 R33',19)
  txt(22,245,'Each contact has an ESD footprint and a removable series link. Leave the supply and AUX open until the harness is defined.')
  txt(22,255,'Select R31 for switched 5 V or R32 for switched 3.3 V. Never fit both. D3, D4 and D7 depend on the final cable map.')
  txt(22,265,'R33 soldered selects track B on D1. R14 selects INT1. R15 selects DRDY. Close exactly one bridge.')
  txt(22,275,'J3 pin numbers belong to this board. No encoder pinout is confirmed. Do not connect field wiring.')
  group(285,145,293,141,'F    /    Two independent, inverting speed channels    /    common ground')
  for y,k in [(182,0),(246,1)]:
   txt(290,y-18,('A    /    D0, GPIO1' if k==0 else 'B    /    D1, GPIO2 via R33'),1.8)
   place('Q'+str(k+1),317,y+5)
   for j,x in enumerate([376,431,485,542]):
    place('R'+str(17+k*9+j),x,y-6)
   place('C'+str(6+k*2),376,y+13);place('R'+str(21+k*9),431,y+13);place('D'+str(2+k*6),485,y+13)
   txt(293,y+28,'Open collector option: fit R21 and D2.' if k==0 else 'Open collector option: fit R30 and D8.')
  group(15,295,563,53,'G    /    Operating conditions and release checks')
  txt(22,311,'Use timer wake. Acquire vibration, speed A/B and load together. Poll the load card over I2C while D1 serves track B. Keep R9 open until GPIO3 boot checks.')
  txt(22,321,'POWER    /    Clear P0 and P1 latches before setting outputs. P0 feeds VMEAS. P1 enables the optional encoder path. USB only. No high voltage on U4.')
  txt(22,331,'RADIO    /    Wio-SX1262 mounts on the XIAO. Confirm NSS at reset. Keep SPI users on one driver.')
  txt(22,341,'MOUNT    /    Stationary bearing housing. Confirm shock range before selecting IIS3DWB. Check enclosure opening and plug access.')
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
 title=f'(title_block (title "Sensor node  /  {board.upper()}") (rev "V1.0 DRAFT") (comment 1 "Review only - no fabrication release"))'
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
  writer=csv.writer(csvf,lineterminator='\n');writer.writerow(['Reference','Value or candidate','Footprint','Assembly','X mm','Y mm','Angle deg'])
  for ref,(v,f,x,y,ns,ps,a,dn) in parts.items():writer.writerow([ref,v,f,'DNP' if dn else 'Mechanical' if f in ('Hole','Probe') else 'Bridge' if f=='Bridge' else 'Fit',round(x,4),round(y,4),a])
if __name__=='__main__':
 for name in ['carrier','vibration']:
  init(name)












