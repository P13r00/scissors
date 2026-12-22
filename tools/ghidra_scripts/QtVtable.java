// Args: outfile ClassName [n]  -> address of ClassName::vftable, its first n entries, and the decompiled entries.
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import java.io.*;
public class QtVtable extends GhidraScript {
  public void run() throws Exception {
    String[] a = getScriptArgs();
    PrintWriter w = new PrintWriter(new FileWriter(a[0]));
    int n = a.length > 2 ? Integer.parseInt(a[2]) : 24;
    DecompInterface d = new DecompInterface(); d.openProgram(currentProgram);
    for (Symbol s : currentProgram.getSymbolTable().getSymbols("vftable")) {
      if (!s.getParentNamespace().getName().equals(a[1])) continue;
      Address v = s.getAddress(); w.println("== " + a[1] + "::vftable @ " + v);
      for (int i = 0; i < n; i++) {
        Address p = toAddr(getInt(v.add(4 * i)) & 0xffffffffL);
        Function f = currentProgram.getFunctionManager().getFunctionAt(p);
        w.println("[" + i + "] " + p + " " + (f == null ? "-" : f.getName() + " size " + f.getBody().getNumAddresses()));
      }
      for (int i = 0; i < n; i++) {
        Address p = toAddr(getInt(v.add(4 * i)) & 0xffffffffL);
        Function f = currentProgram.getFunctionManager().getFunctionAt(p);
        if (f == null || f.getBody().getNumAddresses() < 40) continue;
        DecompileResults r = d.decompileFunction(f, 120, monitor);
        w.println("// ===== [" + i + "] " + f.getName()); w.println(r.decompileCompleted() ? r.getDecompiledFunction().getC() : "// failed");
      }
    }
    w.close();
  }
}
