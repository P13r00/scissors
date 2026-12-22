// Seed functions from Thumb pointers (odd, inside code block) found in any initialised memory,
// when the target starts with PUSH (b5xx / e92d). Then re-run auto-analysis. Repeats until no new.
// Args: codeEndHex
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.mem.*;
import ghidra.program.model.listing.*;
public class FwFindPtrs extends GhidraScript {
  public void run() throws Exception {
    long end = Long.parseLong(getScriptArgs()[0], 16);
    Memory mem = currentProgram.getMemory();
    for (int pass = 0; pass < 4; pass++) {
      int n = 0;
      for (MemoryBlock b : mem.getBlocks()) {
        if (!b.isInitialized()) continue;
        Address a = b.getStart();
        long len = b.getSize();
        for (long o = 0; o + 4 <= len; o += 4) {
          Address p = a.add(o);
          long v = mem.getInt(p) & 0xffffffffL;
          if ((v & 1) == 0 || v >= end || v < 0x400) continue;
          Address t = toAddr(v & ~1L);
          if (getFunctionContaining(t) != null) continue;
          int h = mem.getShort(t.add(1)) & 0xff; // high byte of first halfword
          int w0 = mem.getShort(t) & 0xffff;
          boolean push = (w0 & 0xff00) == 0xb500 || (w0 & 0xfe00) == 0xb400 || w0 == 0xe92d;
          if (!push) continue;
          if (getInstructionAt(t) == null) disassemble(t);
          if (createFunction(t, null) != null) n++;
        }
      }
      println("pass " + pass + " new functions " + n);
      analyzeChanges(currentProgram);
      if (n == 0) break;
    }
    // coverage
    long ins = 0;
    for (Instruction i : currentProgram.getListing().getInstructions(toAddr(0), true)) { if (i.getAddress().getOffset() >= end) break; ins += i.getLength(); }
    println("instruction bytes " + ins + " of " + end + " ; functions " + currentProgram.getFunctionManager().getFunctionCount());
  }
}
