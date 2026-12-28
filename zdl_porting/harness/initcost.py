import sys, struct, math, random
from unicorn import *
from unicorn.arm_const import *
def run(elf, fn_addr, nblk=1500, meas=500, sdram=0x80000000, dsz=0x100000):
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS); uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M7)
    uc.mem_map(0, 0x100000); uc.mem_map(0x20000000, 0x100000); uc.mem_map(sdram, 0x1000000)
    uc.mem_write(0x1000, open(elf.replace('.elf','.bin'),'rb').read())
    uc.mem_write(0xF00, b'\xfe\xe7')  # stop: b .
    C=0x20080000; P=C+0x100; FX=C+0x200; MS=C+0x300; MD=C+0x310; MDP=C+0x320; DESC=C+0x330
    ctx=[0]*16; ctx[1]=P; ctx[3]=DESC; ctx[5]=FX; ctx[11]=MDP; ctx[12]=MS
    uc.mem_write(C, struct.pack('<16I',*ctx)); uc.mem_write(MDP, struct.pack('<I',MD))
    uc.mem_write(DESC, struct.pack('<3I', sdram, sdram+dsz, dsz))
    uc.mem_write(P, struct.pack('<16f', 1.0, *([0.5]*15)))
    # FPU on (CPACR)
    try: uc.mem_map(0xE000E000, 0x1000)
    except: pass
    cnt=[0,0,0]; on=[False]
    def hc(u,a,s,d):
        if on[0]: cnt[0]+=1
    def hm(u,acc,a,s,v,d):
        if on[0]: cnt[1 if acc==UC_MEM_READ else 2]+=1
    uc.hook_add(UC_HOOK_CODE, hc, begin=0x1000, end=0xFFFFF)
    uc.hook_add(UC_HOOK_MEM_READ|UC_HOOK_MEM_WRITE, hm, begin=sdram, end=sdram+0xFFFFFF)
    rnd=random.Random(1); t=0; peak=0.0; outsum=0.0; maxi=0
    for b in range(nblk):
        x=[0.3*math.sin(2*math.pi*220*(t+i)/48000)+0.02*(rnd.random()-.5) for i in range(8)]; t+=8
        uc.mem_write(FX, struct.pack('<16f',*x,*x))
        on[0] = True; c0=cnt[0]; r0=cnt[1]; w0=cnt[2]
        uc.reg_write(UC_ARM_REG_R0, C); uc.reg_write(UC_ARM_REG_LR, 0xF01); uc.reg_write(UC_ARM_REG_SP, 0x2007F000)
        uc.emu_start(fn_addr|1, 0xF00, count=5_000_000)
        cyc=(cnt[0]-c0)*1.76+(cnt[1]-r0)*40+(cnt[2]-w0)*30
        if cyc>maxi: maxi=cyc; mb=b
        if False:
            y=struct.unpack('<16f', uc.mem_read(FX,64)); outsum+=sum(v*v for v in y); peak=max(peak,max(abs(v) for v in y))
    return mb, maxi, cnt[1]/meas, cnt[2]/meas, peak, math.sqrt(outsum/(meas*16))
for line in open(sys.argv[1]):
    name, fn, addr = line.split()[:3]
    try:
        ins, mx, r, w, pk, rms = run(name+'.elf', int(addr,16))
        cyc = ins*1.76 + r*40 + w*30
        print(f"{name:10s} worst block #{ins} est.cycles {mx:8.0f}"); continue; print(f" sdramR {r:5.0f} W {w:5.0f}  est.cycles {cyc:7.0f}  out peak {pk:.3f} rms {rms:.3f}")
    except Exception as ex: print(name, "ERR", ex)
