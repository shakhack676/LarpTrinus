"""Monochrome vector details for the desktop interface."""

def rounded(canvas, box, radius, **style):
    x,y,r,b=box
    q=min(radius,(r-x)/2,(b-y)/2)
    if q<=0: return canvas.create_rectangle(*box,**style)
    return canvas.create_polygon(x+q,y,r-q,y,r,y,r,y+q,r,b-q,r,b,r-q,b,
        x+q,b,x,b,x,b-q,x,y+q,x,y,smooth=True,splinesteps=24,**style)

def mark(canvas, width=44):
    canvas.delete('all')
    rounded(canvas,(1,1,width-1,width-1),11,fill='#f2f2f2',outline='')
    # A compact visor mark.
    rounded(canvas,(7,15,37,30),6,fill='#151515',outline='')
    rounded(canvas,(10,18,20,25),3,fill='#e1e1e1',outline='')
    rounded(canvas,(24,18,34,25),3,fill='#e1e1e1',outline='')
    canvas.create_line(17,33,27,33,fill='#555555',width=2,capstyle='round')

def hero_art(canvas, w, h):
    canvas.delete('all')
    rounded(canvas,(1,1,w-1,h-1),18,fill='#191919',outline='#363636',width=1)
    if w<500: return
    # The illustration is drawn in a fixed coordinate space at the right.
    scale=min((w*.40)/340,(h-18)/182)
    ox=w-20-340*scale
    oy=(h-182*scale)/2
    def pts(coords):
        return [v for i in range(0,len(coords),2) for v in
                (ox+coords[i]*scale,oy+coords[i+1]*scale)]
    def line(coords,**kw):
        return canvas.create_line(*pts(coords),**kw)
    def poly(coords,**kw):
        return canvas.create_polygon(*pts(coords),smooth=True,splinesteps=24,**kw)
    def ellipse(x,y,r,b,**kw):
        return canvas.create_oval(*pts((x,y,r,b)),**kw)
    # Quiet technical grid and a pair of orbital guides.
    for x in range(20,340,24):
        line((x,8,x,174),fill='#232323')
    for y in range(16,180,24):
        line((10,y,332,y),fill='#232323')
    ellipse(24,20,324,166,outline='#383838',width=1)
    ellipse(45,31,304,154,outline='#303030',width=1,dash=(3,5))
    line((174,9,174,172),fill='#343434',dash=(2,5))
    # Rear strap, side housing and layered front face.
    poly((54,88,66,53,96,36,155,27,227,32,276,48,292,70,284,91,
          271,71,245,56,185,46,121,49,80,68,65,91),fill='#424242',outline='#636363',width=1)
    poly((49,92,64,72,91,61,151,53,228,53,276,66,299,85,297,115,
          281,135,237,145,152,150,85,137,57,119),fill='#282828',outline='#696969',width=2)
    poly((61,91,78,76,124,68,200,66,264,74,286,89,286,116,270,130,
          217,139,142,139,85,129,65,115),fill='#101010',outline='#8a8a8a',width=2)
    poly((68,92,88,80,134,74,207,73,265,81,280,92,280,100,248,94,
          190,88,131,89,85,99,70,107),fill='#424242',outline='')
    poly((78,106,92,94,128,90,153,94,164,106,160,119,143,129,106,127,84,119),
          fill='#232323',outline='#575757',width=1)
    poly((180,105,194,93,225,90,257,96,274,106,269,120,247,128,211,129,188,120),
          fill='#232323',outline='#575757',width=1)
    line((89,105,105,97,128,95),fill='#969696',width=2,smooth=True)
    line((195,104,213,97,236,97),fill='#969696',width=2,smooth=True)
    line((141,136,190,138,226,135),fill='#4a4a4a',width=1,smooth=True)
    for x,y in ((28,82),(316,61),(293,153)):
        ellipse(x-2,y-2,x+2,y+2,fill='#a2a2a2',outline='')
