# -*- coding: utf-8 -*-
"""그림을 휘어서 움직이는 캐릭터(해파리, 떠다니는 망토). numpy와 cv2가 있어야 한다.
눈을 뺀 그림 한 장을 물결치듯 휘고 눈은 코드로 그린다. 잠과 망토의 기쁨처럼 모양이 크게 바뀌는 자세는 전용 그림으로 바뀐다.
그림은 '캐릭터 그림' 폴더에 있다(투명도를 미리 곱한 320×320 RGBA)."""
import math,os
import numpy as np,cv2
D=os.path.join(os.path.dirname(os.path.abspath(__file__)),'캐릭터 그림');cv2.setNumThreads(1);S=math.sin;TAU=math.tau
def ss(x,a,b): u=np.clip((x-a)/(b-a),0,1);return u*u*(3-2*u)
CH={ # 눈 가운데, 눈 간격, 눈 반지름(가로, 세로), 눈 색, 화면에서의 크기, 몸 가운데
 'cloak':dict(eye=(.312,.293),gap=.047,r=(.0175,.037),col=(120,255,205),size=1.0,mid=(.44,.47)),
 'jelly':dict(eye=(.5,.25),gap=.092,r=(.034,.052),col=(95,235,255),size=.93,mid=(.5,.45))}
POSE={ # 물결 크기, 물결 빠르기(회/초), 떠 있는 높이, 위아래 흔들림(크기, 빠르기), 밝기
 'idle':(1.,.55,.075,.018,.42,1.),'walk':(1.35,1.15,.07,.022,1.1,1.),'happy':(1.7,1.9,.10,.02,1.2,1.06),'work':(.9,.8,.085,.014,.8,1.),
 'alert':(1.5,2.3,.10,.01,2.,1.08),'drag':(1.25,1.3,.04,.0,1.,1.),'sleep':(.55,.24,-.015,.007,.24,.72)}
class Base:
    def __init__(s,name,src=None):
        s.n=name;s.c=CH[name];a=np.load(os.path.join(D,name+'.npy'));s.src=cv2.resize(a,(src,src),interpolation=cv2.INTER_AREA) if src else a
        s.N=s.src.shape[0];s.ph=0.;s.bob=0.;s.t=0.;s.pose='idle';s.pt=0.;s.v=np.array(POSE['idle'],float);s.x=np.array([0,0,0,1,1.]);s.turn=1.
    def step(s,pose,dt,face=1):
        if pose!=s.pose:s.pose=pose;s.pt=0.
        s.t+=dt;s.pt+=dt;k=min(1,7*dt);s.v+=(np.array(POSE[pose])-s.v)*k;s.ph+=TAU*s.v[1]*dt;s.bob+=TAU*s.v[4]*dt
        t=s.pt;x=[0,0,0,1,1.];s.flip=0.;s.spin=1.                        # 옆, 위, 기울기(도), 가로, 세로
        e=min(1,t/.25)
        if pose=='idle':x=[.012*S(s.t*.9),0,2.5*S(s.t*.8),1,1]
        elif pose=='walk':x=[.02*S(s.t*4),0,-13+4*S(s.t*5),1.03,.98]
        elif pose=='happy':
            T=1.05;u=(t%T)/T
            y=4*(u/.6)*(1-u/.6) if u<.6 else 0;w=u/.6
            if u<.6:
                q=w*w*(3-2*w)
                x=[0,.13*y,0,1-.05*y,1+.08*y] if s.n!='jelly' else [0,.17*y,8*S(w*TAU),1-.13*S(w*TAU),1+.16*S(w*TAU)]
            else:b=math.exp(-5*(u-.6)*T)*math.cos((u-.6)*T*16);x=[0,0,8*S(t*9)*math.exp(-3*(u-.6)*T),1+.10*b,1-.12*b]
        elif pose=='work':x=[.05*S(s.t*2.1),.022*math.cos(s.t*4.2),8*S(s.t*2.1+.6),1,1]
        elif pose=='alert':
            T=1.2;u=t%T
            if u<.38:w=u/.38;x=[0,.15*S(math.pi*w),0,1-.07*S(math.pi*w),1+.12*S(math.pi*w)]
            else:q=math.exp(-3.2*(u-.38));x=[.03*S(u*58)*q,0,5*S(u*52)*q,1+.05*q*S(u*20),1-.05*q*S(u*20)]
        elif pose=='drag':x=[.03*S(s.t*5.4),0,13*S(s.t*5.4+.6),.95,1.07]
        elif pose=='sleep':b=S(s.bob);x=[0,0,5+1.5*S(s.t*.7),1.04+.02*b,.93+.03*b]
        s.x+=(np.array(x)-s.x)*min(1,(22 if pose in('happy','alert') else 9)*dt);s.turn+=(face-s.turn)*min(1,9*dt)
    def field(s,u,v):
        A=s.v[0];p=s.ph
        if s.n=='cloak':
            X,Y=u-.255,v-.40;r=np.hypot(X,Y)+1e-6;w=np.clip((r-.12)/.50,0,1)**1.25*ss(v+.35*np.maximum(u-.3,0),.40,.52)
            f=np.sin(p-8*r)+.35*np.sin(1.7*p-13*r+1);dx=-Y/r*.062*A*w*f;dy=X/r*.062*A*w*f
            h=ss(u,.44,.68)*(1-ss(v,.20,.26));dy=dy+.045*A*h*np.sin(p-3*h);dx=dx+.02*A*h*np.cos(p-3*h)
        else:
            d=u-.5;q=np.sin(p);rim=ss(v,.18,.46)*(1-ss(v,.47,.62)*.8);dx=d*(-.13*A*q)*rim;dy=-.028*A*q*np.cos(d*5)*ss(v,.05,.3)*(1-ss(v,.5,.9))
            w=np.clip((v-.46)/.42,0,1);side=np.tanh(d*7);A=min(A,1.25)
            dx=dx+w**1.15*(.05*A*np.sin(p-3.6*w+d*5)+side*.03*A*np.sin(p-1.6-2*w));dy=dy+.04*A*w*np.sin(p-1.2-2*w)
        return dx,dy
    def face(s,look):
        c=s.c;N=s.N;im=s.src.copy();x0,y0=c['eye'];x0+=look[0]*.0035;y0+=look[1]*.003;g=c['gap'];rx,ry=c['r'];p=s.pose;t=s.t
        m=np.zeros((N,N),np.uint8);SH=3;P=lambda x,y:(int(x*N*8),int(y*N*8));L=lambda *a:cv2.polylines(m,[np.array(a[0])],False,255,max(1,round(a[1]*N)),cv2.LINE_AA,SH)
        ell=lambda x,y,a,b:cv2.ellipse(m,P(x,y),(max(1,int(a*N*8)),max(1,int(b*N*8))),0,0,360,255,-1,cv2.LINE_AA,SH)
        arc=lambda x,y,a,b,s0,s1,w:L([P(x+a*math.cos(math.radians(s0+(s1-s0)*i/12)),y+b*math.sin(math.radians(s0+(s1-s0)*i/12))) for i in range(13)],w)
        for q in(-1,1):
            x=x0+q*g
            if p=='happy':arc(x,y0+ry*.45,rx*1.35,ry*.95,200,340,rx*.8)
            elif p=='sleep':arc(x,y0-ry*.1,rx*1.25,ry*.42,20,160,rx*.55)
            elif p=='alert':ell(x,y0,rx*1.22,ry*1.2)
            elif p=='work':
                b=max(0,S(t*5.5-(q+1)*.9));ell(x,y0-ry*.25*b,rx*(.62+.35*b),rx*(.62+.35*b))
            elif p=='drag':L([P(x-q*rx,y0-ry*.6),P(x+q*rx*-1+q*rx*2-q*rx,y0),P(x-q*rx,y0+ry*.6)] if 0 else [P(x+q*rx,y0-ry*.6),P(x-q*rx*.8,y0),P(x+q*rx,y0+ry*.6)],rx*.6)
            elif t%4.3<.13:L([P(x-rx,y0),P(x+rx,y0)],rx*.6)
            else:ell(x,y0,rx,ry)
        if p=='work':b=max(0,S(t*5.5-.9));ell(x0,y0-ry*.25*b,rx*(.62+.35*b),rx*(.62+.35*b))
        col=np.array(c['col'],np.float32)*(.6 if p=='sleep' else 1);k=max(3,int(N*.03))|1
        X0,X1=max(0,int((x0-g-rx*2.2)*N)-k),min(N,int((x0+g+rx*2.2)*N)+k);Y0,Y1=max(0,int((y0-ry*2)*N)-k),min(N,int((y0+ry*2)*N)+k)   # 눈 둘레만 계산한다
        m=m[Y0:Y1,X0:X1];b=im[Y0:Y1,X0:X1].astype(np.float32);a=(m.astype(np.float32)/255)[...,None]
        gl=(cv2.GaussianBlur(m,(k,k),0).astype(np.float32)*(.55/255))[...,None]*(b[...,3:]/255)
        b[...,:3]=np.minimum(255,b[...,:3]+gl*col*.8)*(1-a)+col*a;b[...,3:]=np.maximum(b[...,3:],a*255);im[Y0:Y1,X0:X1]=b.clip(0,255).astype(np.uint8);return im
    def disc(s,o,x,y,r,col,al):
        if r<.5 or al<=0:return
        x0,x1,y0,y1=max(0,int(x-r-2)),min(o.shape[1],int(x+r+3)),max(0,int(y-r-2)),min(o.shape[0],int(y+r+3))
        if x0>=x1 or y0>=y1:return
        yy,xx=np.mgrid[y0:y1,x0:x1];d=np.hypot(xx-x,yy-y);m=np.clip(r-d+.5,0,1)*al*(.55+.45*np.clip(d/r,0,1)**2);hl=np.clip(r*.3-np.hypot(xx-x+r*.35,yy-y+r*.35)+.5,0,1)*al
        k=o[y0:y1,x0:x1].astype(np.float32);C=np.array([*col,255],np.float32)
        for mm,cc in((m,C),(hl,np.array([255.]*4))):k=k*(1-mm[...,None])+cc*mm[...,None]
        o[y0:y1,x0:x1]=k.clip(0,255).astype(np.uint8)
    def fx(s,o,w,h,cx,cy,z):
        c=s.c['col'];t=s.pt;top=cy-z*s.c['mid'][1]*.95;hx=cx+(s.c['eye'][0]-s.c['mid'][0])*z*s.turn
        if s.pose=='work':
            for i in range(3):a=s.t*4.2+i*.55;s.disc(o,cx+w*.40*math.cos(a),cy+w*.10*S(a)-w*.02,w*(.026-.005*i),c,.95-.2*i)
        elif s.pose=='alert':
            for i in range(2):
                q=(t*1.25+i/2)%1;R=w*(.06+.13*q);ly=o.copy();cv2.ellipse(ly,(int(hx),int(max(w*.12,top+w*.03))),(int(R),int(R*.85)),0,218,322,(*c,255),max(1,int(w*.024*(1-q)+1)),cv2.LINE_AA);al=1-q;o[:]=(o*(1-al)+ly*al).astype(np.uint8)
        elif s.pose=='happy':
            for i in range(6):q=(t*.75+i*.37)%1;s.disc(o,cx+w*(-.38+.152*i)+w*.02*S(t*5+i),h*(.88-.62*q),w*(.013+.007*(i%3))*S(math.pi*q),c,.9)
        elif s.pose=='sleep' and t>.6:
            for i in range(3):q=(t*.28+i/3)%1;s.disc(o,hx+w*(.13+.10*q)+w*.015*S(t*2+i),cy-z*.10-h*.24*q,w*(.012+.022*q),c,.75*(1-q)+.1)
        elif s.pose=='walk':
            for i in range(3):q=(t*1.3+i/3)%1;s.disc(o,cx+s.turn*w*(.30+.16*q),cy+w*(.14+.05*S(i*3))+w*.03*q,w*.018*(1-q),c,.8*(1-q))

VAR={('jelly','sleep'):dict(eye=(.478,.522),gap=.098,r=(.032,.05),size=.95,mid=(.5,.55),floor=.675,rot=2),
 ('cloak','sleep'):dict(eye=(.512,.497),gap=.066,r=(.026,.045),size=.86,mid=(.5,.55),floor=.74,rot=0),
 ('cloak','happy'):dict(eye=(.4925,.365),gap=.058,r=(.022,.045),size=.86,mid=(.4925,.50),floor=None,rot=0)}
class Puppet(Base):
    def __init__(s,name,src=None):
        super().__init__(name,src);s.var={};s.m={}
        for (n,p),c in VAR.items():
            if n==name:
                a=np.load(os.path.join(D,f'{n}_{p}.npy'));s.var[p]=(cv2.resize(a,(src,src),interpolation=cv2.INTER_AREA) if src else a,dict(c,col=s.c['col']));s.m[p]=0.
        s.fl=0.;s.k=0.;s.vt=9.;s.hit=0.;s.ht=9.
    def step(s,pose,dt,face=1):
        super().step(pose,dt,face);s.ht+=dt;t=s.pt
        for p in s.m:                                        # 전용 그림으로 바뀐 정도. 잘 때는 먼저 힘이 빠지며 내려앉은 뒤 바뀐다
            go=pose==p and t>(.50 if p=='sleep' else .13);s.m[p]=min(1,max(0,s.m[p]+(1 if go else -1)*dt/.07))
            if go:s.vt=t-(.50 if p=='sleep' else .13)
        s.k=min(1,max(0,s.k+(dt/.50 if pose=='sleep' else -dt/.30)))   # 힘이 빠져 주저앉은 정도
        if pose=='sleep':s.x+=(np.array([0,0,0,1,1.])-s.x)*min(1,10*dt)
        if s.n=='cloak' and pose=='happy':                   # 돌지 않는다. 웅크렸다가 자락을 활짝 펴고 솟구쳐 좌우로 활공한다
            s.spin=1.;T=2.1;u=(t%T)/T;s.fl+=dt*TAU*(2.6 if u<.45 else 1.5)
            if u<.12:q=S(math.pi*u/.12);x=[0,-.02*q,0,1+.08*q,1-.14*q]
            elif u<.45:w=(u-.12)/.33;x=[.05*S(w*math.pi),.13*S(w*math.pi/2),-9*S(w*math.pi),1-.06*S(w*math.pi),1+.10*S(w*math.pi)]
            else:w=(u-.45)/.55;x=[-.06*S(w*TAU),.13*math.cos(w*math.pi/2)+.02*S(w*TAU*2),12*S(w*TAU),1,1]
            s.x+=(np.array(x)-s.x)*min(1,20*dt)
        else:s.fl+=dt*TAU*1.2
    def vfield(s,p,u,v):
        if p=='happy':                                       # 펼친 자락을 날개처럼 퍼덕인다. 끝이 한 박자 늦게 따라온다
            d=u-.4925;k=np.clip((abs(d)-.13)/.34,0,1)**1.3*ss(v,.22,.40);f=np.sin(s.fl-1.8*k);dy=-.085*k*f;dx=-np.sign(d)*.05*k*(1-np.cos(s.fl-1.8*k))
            lo=ss(v,.55,.85);dx=dx+.028*lo*np.sin(s.fl*.8+v*9+d*5);dy=dy+.02*lo*np.sin(s.fl+abs(d)*8)
            hd=1-ss(v,.05,.20);return dx+.035*hd*np.sin(s.fl*.9+v*14),dy
        b=S(s.bob);d=u-.5;c=s.var[p][1];hi=np.clip((c['floor']-v)/.32,0,1)
        dy=-.030*b*hi**1.2;dx=.020*b*d*hi                       # 숨에 맞춰 몸만 오르내리고 바닥에 닿은 다리는 거의 가만히 있다
        lim=np.clip((abs(d)-.30)/.18,0,1);return dx+np.sign(d)*.007*lim*np.sin(s.bob*1.0-1.5),dy-.006*lim*np.sin(s.bob-1.2)*hi
    def layer(s,w,h,cx,cy,z,sx,sy,ang,tx,field,look):
        a=math.radians(ang);ca,sa=math.cos(a),math.sin(a);mx,my=s.c['mid'];G=6
        if getattr(s,'gs',None)!=(w,h):
            s.gs=(w,h);s.gm=np.meshgrid((np.arange(w,dtype=np.float32)+G)/G,(np.arange(h,dtype=np.float32)+G)/G);s.gg=np.meshgrid(np.arange(-G,w+2*G,G,np.float32),np.arange(-G,h+2*G,G,np.float32))
        X,Y=s.gg[0]-cx,s.gg[1]-cy;u=(X*ca+Y*sa)/(z*sx*tx)+mx;v=(-X*sa+Y*ca)/(z*sy)+my;dx,dy=field(u,v);dx,dy=field(u-dx,v-dy);N=s.N
        U=cv2.remap(((u-dx)*N).astype(np.float32),*s.gm,cv2.INTER_LINEAR);Q=cv2.remap(((v-dy)*N).astype(np.float32),*s.gm,cv2.INTER_LINEAR)
        return cv2.remap(s.face(look),U,Q,cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT,borderValue=(0,0,0,0)).astype(np.float32)
    def draw(s,W,H,look=(0,0),ssn=2):
        w,h=W*ssn,H*ssn;ox,up,rot,sx,sy=s.x;rot*=s.turn;q=s.hit*math.exp(-7*s.ht)*math.cos(24*s.ht);sx*=1+.16*q;sy*=1-.20*q;up=up+s.v[2]+s.v[3]*S(s.bob);tx=s.turn*s.spin;tx=math.copysign(max(.55,abs(tx)),tx if tx else 1)   # 방향을 바꿀 때 종잇장처럼 얇아지지 않게 한다
        p=max(s.m,key=s.m.get);m=s.m[p];m=m*m*(3-2*m);c0,src0,N0=s.c,s.src,s.N;gy=h-w*.03
        z0=c0['size']*.80*w;cx=w*(.5+ox);cy=h-w*(.035+up)-z0*(.90-c0['mid'][1])*sy;o=0.;sc=(cx,cy,z0)
        if m<1:
            low=s.k**1.8;yy=sy*(1-.56*low);o=s.layer(w,h,cx+(w*.5-.35*(c0['eye'][0]-c0['mid'][0])*z0*tx-cx)*low-(w*.05*low*tx if s.n=='cloak' else 0),cy+(gy-(.88-c0['mid'][1])*z0*yy-cy)*low,z0,sx*(1+(.06 if s.n=='cloak' else .20)*low),yy,(rot+s.flip)*(1-low),tx,s.field,look)*(1-m)
        if m>0:
            s.src,s.c=s.var[p];s.N=s.src.shape[0];z=s.c['size']*w
            if s.c['floor']:
                e=math.exp(-6*s.vt);y1=1+.34*e*math.cos(11*s.vt);x1=1-.16*e*math.cos(11*s.vt);cv=(w*.5,gy-(s.c['floor']-s.c['mid'][1])*z*y1);q=s.layer(w,h,*cv,z,x1,y1,0,math.copysign(1,tx),lambda u,v:s.vfield(p,u,v),look)
            else:cv=(cx,cy+w*.02);q=s.layer(w,h,*cv,z*(1-.22*math.exp(-9*s.vt)*math.cos(15*s.vt)),sx,sy,rot,math.copysign(1,tx),lambda u,v:s.vfield(p,u,v),look)
            o=o+q*m;sc=(*cv,z) if m>.5 else sc
        o[...,:3]*=s.v[5]*(1-m)+m*(.80 if p=='sleep' else s.v[5]);o=np.minimum(o,o[...,3:])
        hgt=max(0,up+.02);q=1/(1+5*hgt);wide=.30*(1-m)+(.46 if p=='sleep' else .30)*m;y0=int(h-w*.09);xs=np.arange(w,dtype=np.float32)[None];ys=np.arange(y0,h,dtype=np.float32)[:,None]
        o[y0:,:,3]+=np.exp(-(((xs-cx)/(w*wide*q))**2+((ys-(h-w*.028))/(w*.020))**2)**1.5)*70*q*(1-o[y0:,:,3]/255)
        out=o.clip(0,255).astype(np.uint8)
        if m<=.5:s.c=c0
        s.fx(out,w,h,*sc);s.c,s.src,s.N=c0,src0,N0;return cv2.resize(out,(W,H),interpolation=cv2.INTER_AREA)

class PuppetSkin:
    LIVE=True;HOVER=True;ROLLS=False
    def __init__(s,key,name,label,happy,top_y):
        s.key_,s.NAME,s.LABEL,s.HAPPY,s.top_y=key,name,label,happy,top_y;s.p=None;s.last=0.;s.face=1
    def impact(s,strength,side=False):
        if s.p:s.p.hit,s.p.ht=strength,0.
    def fps(s,pose):return 15 if pose=='sleep' and s.p and s.p.pt>1.5 else 24 if pose in('idle','hover') else 30
    def top(s,w,h):return int(h-(FLOOR-s.top_y)*w/256.)
    def frame(s,pose,now,look,roll,speed,w,h,vy=0.):
        if s.p is None:s.p=Puppet(s.key_)                       # 고른 캐릭터의 그림만 읽는다
        dt=min(.1,max(0.,now-s.last));s.last=now
        if pose=='walk' and abs(speed)>.05:s.face=1 if speed<0 else -1
        q='idle' if pose=='hover' or pose not in POSE else pose
        s.p.step(q,dt,s.face)
        return s.p.draw(w,h,(look[0]*s.p.turn,look[1]))[...,[2,1,0,3]].tobytes()

FLOOR=214
if not all(os.path.exists(os.path.join(D,n+'.npy')) for n in('jelly','jelly_sleep','cloak','cloak_sleep','cloak_happy')):raise ImportError('캐릭터 그림이 없다')
SKINS={'jelly':PuppetSkin('jelly','해파리','해파리',2.1,20),'cloak':PuppetSkin('cloak','망토','떠다니는 망토',2.1,10)}
