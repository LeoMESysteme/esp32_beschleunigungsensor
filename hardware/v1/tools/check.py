from pathlib import Path
import xml.etree.ElementTree as ET
import re,csv,os,tempfile
T=Path(os.environ.get('PCB_V1_BUILD') or Path(tempfile.gettempdir())/'pcb-v1-build')
P=Path(os.environ.get('PCB_V1_OUTPUT', Path(__file__).resolve().parents[1]))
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
a = {
 'U1':'RPM_A RPM_B VBAT_ADC HEAD_CS SDA SCL TX RX SCK MISO MOSI V3 GND VBUS ADC_SCLK ADC_DOUT SD_CS',
 'P1':'ENC_3V3 GND PULSE_A PULSE_B - - -', 'P2':'- BAT_IN - GND - - -',
 'P4':'SENSOR_1 SENSOR_2 SENSOR_3 GND SENSOR_5 SENSOR_6 - -',
 'U2':'IOX_RST - EN_E EN_SD EN_HEAD GND ADC_A0 ADC_A1 ADC_PD EXC_EN - SCL SDA V3 V3 GND GND',
 'U3':'VBUCK SW2 GND SW1 BAT_PROT BAT_PROT GND VINA GND VBUCK GND',
 'D1':'BAT_RECT BAT_IN', 'F1':'BAT_RECT BAT_PROT', 'R1':'VBUCK V3',
 'U5':'- IN_A GND RPM_A V3', 'U6':'- IN_B GND RPM_B V3',
 'U7':'- SD_CS SD_SCK GND SD_DI SD_DO - SD_3V3 -',
 'U8':'V3 GND EN_HEAD - HEAD_3V3 HEAD_3V3', 'U9':'V3 GND EN_SD - SD_3V3 SD_3V3',
 'U12':'V3 GND GND - GND GND ADC_A1 ADC_A0 CAP_P CAP_N AINP AINN - - - - - - REFN REFP GND AVDD V3 V3 GND ADC_PD ADC_SCLK ADC_DOUT',
 'U13':'V3 GND EXC_EN - EXC_3V3 EXC_3V3',
 'R36':'HEAD_3V3 SENSOR_6', 'R40':'EXC_3V3 SENSOR_6', 'R41':'SENSOR_1 AINP',
 'R42':'SENSOR_2 AINN', 'R44':'SENSOR_6 REFP', 'R45':'GND REFN',
}
check('carrier', a)
check('vibration', {'J1':'V3 GND MOSI - MISO - SCK INT2 CS1 - INT1 GND - - - -',
 'U1':'MISO GND GND INT1 VS GND GND VS INT2 - - CS1 SCK MOSI',
 'R2':'VS V3','R1':'CS1 VS','C1':'VS GND','C2':'VS GND'})
with (P/'carrier'/'bom.csv').open(encoding='utf8') as file:
    records = {row['Reference']: row for row in csv.DictReader(file)}
for ref in ('R15', 'R29', 'R30'):
    assert records[ref]['Value or candidate'] == '82R', ref
assert {'P1','P2','P4','P5'} == {ref for ref in records if re.fullmatch(r'P[0-9]+', ref)}
spi_only = 'U8 D2 C8 C9 R14 R15 R29 R30 R31 R36'.split()
dms_only = 'U12 U13 R12 R13 R40 R41 R42 R44 R45 R46 C21 C22 C23 C24 C25 C26'.split()
for column, fit, omit in [('Assembly', spi_only, dms_only), ('DMS assembly', dms_only, spi_only)]:
    for ref in fit + ['P1','P2','P4','P5']:
        assert records[ref][column] == 'Fit', (column, ref)
    for ref in omit + ['R1','D8','D9','R20','R21','R22']:
        assert records[ref][column] == 'DNP', (column, ref)
html=(P/'layout.html').read_text('utf8')
for svg in re.findall(r'<svg .*?</svg>',html,re.S):
 node=ET.fromstring(svg)
 assert len(node)==9
 print(node.get('id'),len(node),'layer groups')
(T/'view.js').write_text(html.split('<script>')[1].split('</script>')[0],encoding='utf8')
ET.parse(P/'overview.svg')
for p in [P/'README.md',P/'fit.md',P.parents[1]/'docs/todo/modular-sensor-pcb.md']:
 if p.exists():
  for path in re.findall(r'\]\(([^)]+)\)',p.read_text('utf8')):
   if not path.startswith('http'):assert (p.parent/path.split('#')[0]).exists(),path

