import sys, time
from Xlib import X, XK, display
from Xlib.ext import xtest
d = display.Display(':5'); root = d.screen().root
def find(w):
    for c in w.query_tree().children:
        try:
            n = c.get_wm_name()
            if n and ('Wireshark' in n or 'pcap' in n): return c
        except Exception: pass
        r = find(c)
        if r: return r
win = find(root)
win.configure(x=0, y=0, width=1600, height=1000); d.sync(); time.sleep(1)
def move(x,y): xtest.fake_input(d, X.MotionNotify, x=x, y=y); d.sync(); time.sleep(0.2)
def click(x,y): move(x,y); xtest.fake_input(d, X.ButtonPress, 1); xtest.fake_input(d, X.ButtonRelease, 1); d.sync(); time.sleep(0.5)
def combo(*names):
    codes=[d.keysym_to_keycode(XK.string_to_keysym(n)) for n in names]
    for c in codes: xtest.fake_input(d, X.KeyPress, c)
    for c in reversed(codes): xtest.fake_input(d, X.KeyRelease, c)
    d.sync(); time.sleep(0.6)
for a in sys.argv[1:]:
    k, _, v = a.partition('=')
    if k == 'move': move(*map(int, v.split(',')))
    elif k == 'click': click(*map(int, v.split(',')))
    elif k == 'key': combo(*v.split('+'))
    elif k == 'sleep': time.sleep(float(v))
    elif k == 'drag':
        x1,y1,x2,y2 = map(int, v.split(','))
        move(x1,y1); xtest.fake_input(d, X.ButtonPress, 1); d.sync(); time.sleep(0.2)
        for i in range(1,11): move(x1+(x2-x1)*i//10, y1+(y2-y1)*i//10)
        xtest.fake_input(d, X.ButtonRelease, 1); d.sync(); time.sleep(0.5)
