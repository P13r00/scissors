// Pre-analysis setup for an MG-30 firmware image imported raw at 0 (ARM:LE:32:Cortex).
// Args: <layout.tsv> <syms.tsv>   (from tools/fw_layout.py)
// Creates RAM/peripheral blocks, peripheral labels, and functions from the vector table.
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.mem.*;
import ghidra.program.model.symbol.*;
import java.io.*;
import java.nio.file.*;
import java.util.*;

public class FwSetup extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] a = getScriptArgs();
        Memory mem = currentProgram.getMemory();
        AddressSpace sp = currentProgram.getAddressFactory().getDefaultAddressSpace();
        MemoryBlock code = mem.getBlock(sp.getAddress(0));
        if (code != null) { code.setExecute(true); code.setWrite(false); }
        for (String ln : Files.readAllLines(Paths.get(a[0]))) {
            String[] f = ln.trim().split(" ");
            if (f.length < 5) continue;
            Address base = sp.getAddress(Long.parseUnsignedLong(f[1], 16));
            long size = Long.parseUnsignedLong(f[2], 16);
            MemoryBlock b;
            if (f[0].equals("init")) {
                try (InputStream in = new FileInputStream(f[3])) {
                    b = mem.createInitializedBlock(f[4], base, in, size, monitor, false);
                }
            } else {
                b = mem.createUninitializedBlock(f[4], base, size, false);
            }
            b.setRead(true); b.setWrite(true); b.setExecute(false);
            if (f.length > 5 && f[5].equals("volatile")) b.setVolatile(true);
        }
        SymbolTable st = currentProgram.getSymbolTable();
        int n = 0;
        for (String ln : Files.readAllLines(Paths.get(a[1]))) {
            String[] f = ln.split("\t");
            Address ad = sp.getAddress(Long.parseUnsignedLong(f[0], 16));
            if (mem.contains(ad)) { st.createLabel(ad, f[1], SourceType.IMPORTED); n++; }
        }
        println("labels " + n);
        // vector table at 0: SP, then handlers until a non-code value
        long size = code.getSize();
        int nf = 0;
        for (int i = 1; i < 256; i++) {
            Address va = sp.getAddress(i * 4L);
            long v = mem.getInt(va) & 0xffffffffL;
            createDWord(va);
            if (v == 0) continue;
            if ((v & 1) == 0 || v >= size) break;
            Address fa = sp.getAddress(v & ~1L);
            if (getFunctionAt(fa) == null) {
                disassemble(fa);
                createFunction(fa, i == 1 ? "Reset_Handler" : (i < 16 ? "Exc" + i + "_Handler" : "IRQ" + (i - 16) + "_Handler"));
                nf++;
            }
        }
        println("vector functions " + nf);
        try { setAnalysisOption(currentProgram, "ARM Aggressive Instruction Finder", "true"); } catch (Exception e) { println("no AIF option"); }
    }
}
