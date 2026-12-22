"""Scale sketch of the external sensor head. Millimetres; s px per mm. Run: python sensorkopf.py sensorkopf.svg"""
import math,sys
s=17; o=[]
def R(x,y,w,h,f,st='#333',sw=1.5,extra=''): o.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{f}" stroke="{st}" stroke-width="{sw}" {extra}/>')
def T(x,y,t,z=17,a='start',c='#222',b='normal'): o.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{z}" text-anchor="{a}" fill="{c}" font-weight="{b}">{t}</text>')
def L(x1,y1,x2,y2,c='#555',w=1.2,d=''): o.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{c}" stroke-width="{w}" stroke-dasharray="{d}"/>')
METAL='#c3c9d1'; MAG='#7c8796'; POT='#f1dfae'; PCB='#2f7d4f'; CHIP='#222'; CAB='#3a3f47'
AF=19.05; HB=6.86
def section(cx,base,af,H,floor,pocket,bore,zc,title,sub):
    """head on the magnet base; base = y px of the machine surface"""
    X=lambda x:cx+x*s; Z=lambda z:base-z*s
    R(X(-21),Z(0),42*s,16,'#9aa3ad'); T(X(-20.3),Z(0)+34,'Machine (steel)',15,c='#444')
    R(X(-AF/2),Z(HB),AF*s,HB*s,METAL); R(X(-6.6),Z(3.6),13.2*s,3.6*s,MAG)
    T(X(0),Z(1.4),'Magnet',15,'middle','#fff')
    b=HB
    R(X(-af/2),Z(b+H),af*s,H*s,METAL)
    R(X(-pocket/2),Z(b+H),pocket*s,(H-floor)*s,POT)
    R(X(-2.4),Z(b+4.5),4.8*s,4.5*s,'#e9edf1','#333',1.2,'stroke-dasharray="5 3"')
    R(X(-2.4),Z(b+3.6),4.8*s,3.6*s,METAL); T(X(0),Z(b+1.3),'10-32',14,'middle')
    pr=pocket/2-.5
    R(X(-pr),Z(b+floor+1.0),2*pr*s,1.0*s,PCB); R(X(-1.25),Z(b+floor+1.9),2.5*s,.9*s,CHIP)
    # cable
    x0=pocket/2-1.6
    R(X(x0),Z(b+zc+bore/2),(20.5-x0)*s,bore*s,CAB)
    for i,c in enumerate(('#8d5a35','#fff','#2a62c9','#e58fb0')):
        yy=Z(b+zc+(i-1.5)*.55); o.append(f'<path d="M{X(x0):.1f},{yy:.1f} C{X(x0-1.5):.1f},{yy:.1f} {X(x0-.8-i*.25):.1f},{Z(b+floor+1.05):.1f} {X(x0-2.2-i*.55):.1f},{Z(b+floor+1.05):.1f}" fill="none" stroke="{c}" stroke-width="4"/>')
    T(cx,Z(b+H)-52,title,20,'middle',b='bold'); T(cx,Z(b+H)-26,sub,16,'middle','#444')
    # height dims
    def dim(z1,z2,t,xx):
        L(X(xx),Z(z1),X(xx),Z(z2),'#1f4e9c',1.6)
        for z in (z1,z2): L(X(xx)-6,Z(z),X(xx)+6,Z(z),'#1f4e9c',1.6)
        T(X(xx)-9,(Z(z1)+Z(z2))/2+6,t,16,'end','#1f4e9c')
    dim(0,HB,'6.9',-13.6); dim(HB,HB+H,f'{H:g}',-13.6)
W,Ht=1500,1040
base=530
section(390,base,22,13,5.5,16,5.6,5.5+1.0+3.1,'A  Planned cable, Ø 5.6','Head 13 mm high, 22 mm across flats')
section(1130,base,22,10.5,5.5,16,3.0,5.5+1.0+1.7,'B  Thin cable, Ø 3','Head 10.5 mm high, 22 mm across flats')
T(390+18.8*s,base-6.86*s-9.6*s-60,'Cable',15,'end')
# top view
cx,cy=390,795
def hexa(af): 
    r=af/math.sqrt(3); return ' '.join(f'{cx+r*s*math.cos(math.radians(30+60*k)):.1f},{cy+r*s*math.sin(math.radians(30+60*k)):.1f}' for k in range(6))
o.append(f'<polygon points="{hexa(22)}" fill="{METAL}" stroke="#333" stroke-width="1.5"/>')
o.append(f'<circle cx="{cx}" cy="{cy}" r="{8*s}" fill="{POT}" stroke="#333"/><circle cx="{cx}" cy="{cy}" r="{7.5*s}" fill="{PCB}" stroke="#1d5534"/>')
R(cx-1.5*s,cy-1.25*s,3*s,2.5*s,CHIP); T(cx,cy+5,'IIS3DWB',10.5,'middle','#fff')
for i,c in enumerate(('#8d5a35','#fff','#2a62c9','#222','#9a9a9a','#e58fb0')):
    y=cy+(i-2.5)*1.9*s; o.append(f'<circle cx="{cx+4.0*s}" cy="{y:.1f}" r="9" fill="#d8b46a"/>')
    o.append(f'<path d="M{cx+4.0*s:.1f},{y:.1f} C{cx+5.5*s:.1f},{y:.1f} {cx+5.6*s:.1f},{cy+(i-2.5)*8:.1f} {cx+6.6*s:.1f},{cy+(i-2.5)*8:.1f}" fill="none" stroke="{c}" stroke-width="5"/>')
R(cx+6.4*s,cy-2.8*s,14.1*s,5.6*s,CAB); T(cx+14.5*s,cy+5,'exit to the side',15,'middle','#fff')
T(cx-21*s,cy-7.5*s,'From above (A)',18,b='bold')
# legend
lx=800; ly=640
for i,(c,t) in enumerate(((METAL,'Metal: own head above, bought magnetic base below'),(MAG,'Magnet (depth estimated, to be measured)'),(PCB,'Sensor board Ø 15, glued flat to the floor'),(CHIP,'IIS3DWB, exactly above the axis of the screw'),(POT,'Potting compound (hard)'),(CAB,'Cable, in a slot that is open at the top'))):
    R(lx,ly+i*38,28,22,c); T(lx+42,ly+17+i*38,t,17)
T(lx,ly+262,'True to scale, in mm. The head can be unscrewed from the base',16,c='#444'); T(lx,ly+286,'and can also be screwed directly to the machine.',16,c='#444')
svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{Ht}" viewBox="0 0 {W} {Ht}" font-family="Segoe UI, Arial, sans-serif"><title>Two proposed sensor heads on the magnetic base</title><desc>True to scale. Both heads are 22 mm across flats and sit on a magnetic base of 6.9 mm height. With the planned cable of 5.6 mm the head is 13 mm high, with a thin cable of 3 mm it is 10.5 mm high. The sensor board is glued flat to the floor, the IIS3DWB sits above the axis of the screw.</desc><rect width="100%" height="100%" fill="#fff"/>'+''.join(o)+'</svg>'
open(sys.argv[1],'w',encoding='utf8',newline='\n').write(svg)
g=9.81
for n,H,pk in (('A',13,7.5),('B',10.5,5)):
    v=.866*22**2*H-math.pi*64*pk; m=v*2.7e-3+math.pi*64*pk*1.2e-3+.5; mb=(.866*AF**2*HB)*7.7e-3
    print(n,'head g',round(m,1),'magnet base g (solid steel)',round(mb,1),'lift-off g',round(54/((m+mb)*1e-3)/g),'slip g mu .15',round(54*.15/((m+mb)*1e-3)/g))
