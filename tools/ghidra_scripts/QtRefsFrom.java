// Args: outfile addr1 ... ; for each containing function: ordered calls + data refs (with string text).
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.mem.*;
import java.io.*;
public class QtRefsFrom extends GhidraScript {
  String str(Address a) {
    try { Memory m = currentProgram.getMemory(); StringBuilder sb = new StringBuilder();
      byte b0 = m.getByte(a), b1 = m.getByte(a.add(1));
      boolean u16 = b1 == 0 && b0 >= 32;
      for (int i = 0; i < 80; i++) {
        int c = u16 ? (m.getShort(a.add(2*i)) & 0xffff) : (m.getByte(a.add(i)) & 0xff);
        if (c == 0) break; if (c < 32 || c > 126) return null; sb.append((char)c); }
      return sb.length() >= 3 ? (u16 ? "u\"" : "\"") + sb + "\"" : null;
    } catch (Exception e) { return null; }
  }
  public void run() throws Exception {
    String[] a = getScriptArgs();
    PrintWriter w = new PrintWriter(new FileWriter(a[0]));
    FunctionManager fm = currentProgram.getFunctionManager();
    for (int i = 1; i < a.length; i++) {
      Function f = fm.getFunctionContaining(toAddr(a[i]));
      if (f == null) { w.println("== none " + a[i]); continue; }
      w.println("== " + f.getName() + " @" + f.getEntryPoint());
      for (Instruction ins : currentProgram.getListing().getInstructions(f.getBody(), true)) {
        for (Reference r : ins.getReferencesFrom()) {
          Address t = r.getToAddress();
          if (r.getReferenceType().isCall()) {
            Function c = fm.getFunctionAt(t);
            w.println("  " + ins.getAddress() + " CALL " + (c == null ? t : c.getName()));
          } else if (r.getReferenceType().isData() && t.isMemoryAddress()) {
            String s = str(t);
            if (s != null) w.println("  " + ins.getAddress() + " STR " + s);
          }
        }
      }
    }
    w.close();
  }
}
