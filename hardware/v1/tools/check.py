from pathlib import Path
import xml.etree.ElementTree as ET
import re,csv,os,tempfile
T=Path(os.environ.get('PCB_V1_BUILD') or Path(tempfile.gettempdir())/'pcb-v1-build')
P=Path(__file__).resolve().parents[1]
def check(name,expected):
 f=P/name
 sch=(f/(name+'.kicad_sch')).read_text('utf8')
 uuids=re.findall(r'\(uuid "(.*?)"\)',sch)
 assert len(uuids)==len(set(uuids))
 refs=re.findall(r'\(instances \(project .*?\(reference "(.*?)"',sch)
 assert len(refs)==len(set(refs))
 doc=ET.parse(T/(name+'.xml'))
 assert set(refs)=={c.get('ref') for c in doc.findall('.//components/comp')}
 bom={r['Reference']:r for r in csv.DictReader(open(f/'bom.csv',encoding='utf8'))}
 assert set(refs)==set(bom)
 pins={(n.get('ref'),int(n.get('pin'))): net.get('name').lstrip('/') for net in doc.findall('.//nets/net') for n in net}
 for ref,seq in expected.items():
  for i,s in enumerate(seq.split(),1):
   if s=='-':assert pins[ref,i].startswith('unconnected-')
   else: assert pins[ref,i]==s,(ref,i,s,pins[ref,i])
 print(name,len(refs),'unique refs,',len(uuids),'unique UUIDs,',len(pins),'pins;',len(expected),'pinouts checked')
 return pins
j='V3 GND MOSI SDA MISO SCL SCK INT2 CS1 CS2_S INT1 GND - - - -'
jv='V3 GND MOSI - MISO - SCK INT2 CS1 - INT1 GND - - - -'
a={'U1':'RPM_A IRQ STRAP CS1_IO SDA SCL TX RX SCK_IO MISO MOSI_IO V3 GND VBUS','U2':'EN_M EN_E - GND - SCL SDA V3','U3':'V3 GND EN_M - SW_M SW_M','U4':'VIN_E GND EN_E - SW_E SW_E','J1':j,'J2':'V3 GND SDA SCL DRDY CS2 GND GND SCK MOSI MISO VMEAS','J3':'J3_1 J3_2 J3_3 J3_4 J3_5','J4':'TX RX GND','R33':'RPM_B IRQ','R34':'INT2 IRQ','R35':'CS2_S CS2','R14':'INT1 IRQ','R15':'DRDY IRQ','R6':'SCK SCK_IO','R7':'MOSI MOSI_IO','R8':'CS1 CS1_IO','R9':'CS2 STRAP','R31':'V5 VIN_E','R32':'V3 VIN_E','R3':'SW_M VMEAS','R4':'SW_E ENC_RAW','R5':'VBUS V5','Q1':'BASE_A GND RPM_A','Q2':'BASE_B GND RPM_B'}
for i,(r,net) in enumerate([(16,'ENC_RAW'),(22,'GND'),(23,'PULSE_A'),(24,'PULSE_B'),(25,'AUX')],1):
 a['D'+str(i+2)]=f'J3_{i} GND';a['R'+str(r)]=f'J3_{i} {net}'
carrier=check('carrier',a)
vibration=check('vibration',{'J1':jv,'U1':'MISO GND GND INT1 VS GND GND VS INT2 - - CS1 SCK MOSI','R2':'VS V3','R1':'CS1 VS','C1':'VS GND','C2':'VS GND'})
# Every contact the daughterboard uses carries the same net on both boards.
for i in range(1,13):assert vibration['J1',i].startswith('unconnected-') or carrier['J1',i]==vibration['J1',i],i
html=(P/'layout.html').read_text('utf8')
for svg in re.findall(r'<svg .*?</svg>',html,re.S):
 node=ET.fromstring(svg)
 assert len(node)==7
 print(node.get('id'),len(node),'layer groups')
(T/'view.js').write_text(html.split('<script>')[1].split('</script>')[0],encoding='utf8')
ET.parse(P/'overview.svg')
for p in [P/'README.md',P/'fit.md',P.parents[1]/'docs/todo/modular-sensor-pcb.md']:
 if p.exists():
  for path in re.findall(r'\]\(([^)]+)\)',p.read_text('utf8')):
   if not path.startswith('http'):assert (p.parent/path.split('#')[0]).exists(),path

