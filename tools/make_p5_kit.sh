#!/bin/bash
# Build the P5 test kit (DRY-RUN files only) into work/p5/kit/. Plan + expected results: notes/p5_plan.md.
set -e
cd "$(cd "$(dirname "$0")/.." && pwd)"
K=work/p5/kit; S="python3 tools/mg30_sysex.py"; mkdir -p $K
P1A=backups/presets/20261213_gen2_v105_1A_CT-RectoBeast.mg30patch
# T00 backup / read-only
$S build-dump        $K/t00_dump_all.syx
$S build-ccmap-read  $K/t00_ccmap_read.syx
$S build-editread 0  $K/t00_editread.syx
$S build-pc 0        $K/t00_select_1A.syx
# T01 transport sanity: DLY on/off via CC 7 (1A DLY byte = 0x42 = DIGITAL DELAY off)
$S build-cc 7 0x02 $K/t01_dly_on.syx;  $S build-cc 7 0x42 $K/t01_dly_off.syx
# T02..T05 official alt ranges via CC (fw sets byte-93 flag itself). Model numbers = slot-table index.
$S build-cc 2 21 $K/t02_efx_mod21.syx          # EFX <- MOD model 1 (CE-1?)       1A EFX orig 0x05
$S build-cc 2 0x05 $K/t02_efx_restore.syx
$S build-cc 8 8  $K/t03_rvb_dly8.syx           # RVB <- delay #2 (DIGITAL?)       1A RVB orig 0x42 (off)
$S build-cc 8 0x42 $K/t03_rvb_restore.syx
$S build-cc 1 9  $K/t04_cmp_drv9.syx           # CMP <- drive #6               1A CMP orig 0x41 (off)
$S build-cc 1 0x41 $K/t04_cmp_restore.syx
$S build-cc 6 20 $K/t05_mod_efx20.syx          # MOD <- EFX-B #5 (T SCREAM?)     1A MOD orig 0x41 (off)
$S build-cc 6 0x41 $K/t05_mod_restore.syx
# T06 same via 0x0c edit-buffer write (byte 2 = 21, byte 93 bit4) - checks the preset path, not saved
$S build-edit $P1A 0 $K/t06_edit_efx_mod.syx 2=21 93=0x10
$S build-edit $P1A 0 $K/t06_edit_restore.syx
# T07 scene select via CC 80 (identity map)
for n in 0 1 2; do $S build-cc 80 $n $K/t07_scene$((n+1)).syx; done
# T08 CC map remap (GLOBAL, persisted!): DLY toggle target (idx 7) -> CC 20; restore = identity
$S build-ccmap-write $K/t08_ccmap_dly_cc20.syx 7=20
$S build-ccmap-write $K/t08_ccmap_identity.syx
$S build-cc 20 0x02 $K/t08_cc20_dly_on.syx
# T09 out-of-UI assign values via 0x0c (edit buffer): ctrl=13/14 (0x10/0x11 scene variants), EXP1 target 7 (>6 -> none)
$S build-edit $P1A 0 $K/t09_ctrl13.syx 122=13
$S build-edit $P1A 0 $K/t09_ctrl14.syx 122=14
$S build-edit $P1A 0 $K/t09_exp1_oor.syx 125=0x07
# T10 spillover (P5c): PC to preset pairs. 14A->14B same DLY6+RVB2; 6A->6B DLY 7->1, RVB 2 same
for p in 14A 14B 6A 6B; do n=${p%?}; l=${p: -1}; s=$(( (n-1)*4 + $(printf %d "'$l") - 65 )); $S build-pc $s $K/t10_pc_$p.syx; done
# T12 routing via order + byte 93 (edit buffer). 1A order = GATE WAH CMP EFX AMP IR EQ S/R MOD DLY RVB PATCH
#  a) stock parallel control: bit0 -> DLY || MOD at stock order, MOD/DLY on
$S build-edit $P1A 0 $K/t12a_stock_par.syx 6=0x01 7=0x02 93=1
#  b) reorder only (MOD before EFX, DLY after EFX), serial
O="94=5 95=0 96=1 97=6 98=2 99=7 100=3 101=9 102=4 103=10 104=8 105=11"
$S build-edit $P1A 0 $K/t12b_reorder_serial.syx 6=0x01 7=0x02 $O
#  c) same order + bit0 -> DLY || EFX (pre-amp parallel)
$S build-edit $P1A 0 $K/t12c_dly_par_efx.syx 6=0x01 7=0x02 93=1 $O
#  d) RVB || AMP clean blend: order ... MOD DLY AMP RVB IR ..., bit1 (RVB = member #3), RVB on (HALL)
O2="94=5 95=0 96=1 97=2 98=6 99=7 100=3 101=8 102=9 103=4 104=10 105=11"
$S build-edit $P1A 0 $K/t12d_rvb_par_amp.syx 6=0x01 7=0x02 8=0x02 93=2 $O2
# T12 via op 0x0d (what QuickTone uses for reorder/series-parallel; raw order + byte 93, ack mode 02) - blocks must be on
$S build-order 5,0,1,6,2,7,3,9,4,10,8,11 1 $K/t12e_0d_dly_par_efx.syx
$S build-order 5,0,1,2,6,7,3,8,9,4,10,11 2 $K/t12f_0d_rvb_par_amp.syx
$S build-order 5,0,1,2,3,9,4,10,6,7,8,11 0 $K/t12_0d_restore_1A.syx
# T10b scene spillover on 14A (DLY 0x06 in all 3 scenes): control = scene 2 DLY model -> 0x01 (ANALOG) via edit buffer
python3 -c "
d=open('backups/presets/20261213_gen2_v105_MG30AllPatch.mg30patch','rb').read()
r=[d[i*9902:(i+1)*9902] for i in range(128) if int.from_bytes(d[i*9902:i*9902+4],'little')==52][0]
open('work/p5/14A.mg30patch','wb').write(r)"
$S build-edit work/p5/14A.mg30patch 52 $K/t10b_14A_s2_dly_analog.syx s2:7=0x01
$S build-edit work/p5/14A.mg30patch 52 $K/t10b_14A_restore.syx
# T14 AMP off, IR on (cab-only). 1A AMP = 0x10 (DUAL RECT), IR = 0x14 (USER IR) on
$S build-cc 3 0x50 $K/t14_amp_off.syx; $S build-cc 3 0x10 $K/t14_amp_restore.syx
# T11 RISKY (optional, last): out-of-table model index (EFX table = 36 entries) -> 40
$S build-cc 2 40 $K/t11_RISKY_efx40.syx
ls $K | wc -l
