"""assets/glass_time.webp(유리 숫자)를 만드는 스크립트. 실행: python tools/glass_lib.py assets
(프로그램 실행에는 필요 없고, 모양을 바꿀 때만 사용. Poppins Bold 폰트 필요)"""
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from scipy import ndimage as ndi

FONT="/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf"
SS=4  # 슈퍼샘플

def glass_glyph(ch, px, font=FONT):
    """유리 질감 글자 1개 -> RGBA (투명 배경)"""
    S=px*SS
    f=ImageFont.truetype(font, int(S*0.92))
    pad=int(S*0.18)
    l,t,r,b=f.getbbox(ch)
    W=r-l+2*pad; H=int(S*1.35)
    m=Image.new('L',(W,H),0); ImageDraw.Draw(m).text((pad-l, int(S*0.12)),ch,font=f,fill=255)
    a=np.asarray(m,np.float32)/255
    ins=a>0.5
    d_in=ndi.distance_transform_edt(ins)            # 안쪽 가장자리까지 거리
    d_out=ndi.distance_transform_edt(~ins)
    rim_w=S*0.055
    rim=np.clip(1-d_in/rim_w,0,1)*ins               # 가장자리 띠
    # 빛 방향(왼쪽 위): 마스크를 흐려서 기울기로 방향별 하이라이트
    blur=ndi.gaussian_filter(a, S*0.03)
    gy,gx=np.gradient(blur)
    light=np.clip((-gx*0.7 - gy*0.7)/ (np.abs(gx)+np.abs(gy)+1e-6),-1,1)  # 바깥으로 향하는 법선과 빛의 내적 근사
    hi=np.clip(light,0,1)*rim; lo=np.clip(-light,0,1)*rim
    # 몸통: 위가 밝고 아래가 살짝 어두운 반투명
    yy=np.linspace(0,1,H)[:,None]
    body_a=(0.30+0.18*(1-yy))*ins
    # 안쪽 두께감: 가장자리 안쪽으로 부드러운 밝은 띠(굴절 느낌)
    inner=np.clip(1-d_in/(S*0.16),0,1)**2*ins
    R=np.zeros((H,W,4),np.float32)
    base=np.array([0.80,0.93,1.0])
    alpha=body_a+inner*0.32+hi*1.0+lo*0.40
    alpha=np.clip(alpha,0,1)
    col=base[None,None,:]*(0.85+0.15*(1-yy))[...,None]
    col=col*(1-hi[...,None]*0.0)+ (hi[...,None]*0.15)
    # 아래쪽 가장자리는 푸른기 어둡게
    col=col*(1-lo[...,None]*0.35)
    # 안쪽 반사: 윗부분 가는 흰 하이라이트
    stripe=np.exp(-((yy-0.30)/0.025)**2)*ins*np.clip(1-d_in/(S*0.35),0,1)
    alpha=np.clip(alpha+stripe*0.25,0,1)
    R[...,:3]=np.clip(col,0,1); R[...,3]=alpha
    # 바깥으로 아주 약한 글로우
    glow=np.clip(1-d_out/(S*0.05),0,1)*(~ins)*0.12
    R[...,3]=np.clip(R[...,3]+glow,0,1)
    R[~ins & (glow<=0)]=0
    img=Image.fromarray((R*255).astype(np.uint8),'RGBA')
    # 반짝이 점
    rng=np.random.default_rng(ord(ch))
    dr=ImageDraw.Draw(img)
    ys,xs=np.nonzero(ins)
    if len(ys):
        for _ in range(3):
            k=rng.integers(len(ys)); x,y=xs[k],ys[k]; rr=S*0.012
            dr.ellipse((x-rr,y-rr,x+rr,y+rr),fill=(255,255,255,230))
    img=img.resize((W//SS,H//SS),Image.LANCZOS)
    return img

def bokeh(w, h, seed=11):
    """단테의 불꽃에 맞춘 붉은/주황/금색 보케 배경"""
    rng = np.random.default_rng(seed)
    bg = Image.new("RGBA", (w, h), (24, 7, 9, 255))
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    cols = [(255, 90, 30), (255, 180, 40), (226, 177, 60), (200, 30, 30), (255, 59, 48), (150, 20, 25), (255, 130, 40), (110, 12, 20)]
    for _ in range(30):
        r = int(rng.integers(max(6, h // 9), int(h // 2.1)))
        x, y = int(rng.integers(0, w)), int(rng.integers(0, h))
        c = cols[int(rng.integers(len(cols)))]
        d.ellipse((x - r, y - r, x + r, y + r), fill=c + (int(rng.integers(60, 135)),))
    ov = ov.filter(ImageFilter.GaussianBlur(h * 0.05))
    bg.alpha_composite(ov)
    return bg


if __name__ == "__main__":
    import os, sys
    out = sys.argv[1] if len(sys.argv) > 1 else "assets"
    px = 88
    chars = "0123456789:."
    gl = []
    for c in chars:  # 좌우 여백을 잘라 글자 간격을 촘촘하게
        g = glass_glyph(c, px)
        bb = g.getchannel("A").point(lambda v: 255 if v > 6 else 0).getbbox()
        gl.append(g.crop((max(0, bb[0] - 2), 0, min(g.width, bb[2] + 2), g.height)))
    cw = max(g.width for g, c in zip(gl, chars) if c.isdigit())
    H = gl[0].height
    sheet = Image.new("RGBA", (cw * len(chars), H), (0, 0, 0, 0))
    for i, g in enumerate(gl):
        sheet.alpha_composite(g, (i * cw + (cw - g.width) // 2, 0))
    sheet.save(os.path.join(out, "glass_time.webp"), lossless=True, quality=100, method=6, exact=True)
    print("cell", cw, H)
