// Args: outfile addr1 addr2 ... ; prints each reference to addrN with containing function.
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import java.io.*;
public class FwXrefs extends GhidraScript {
  public void run() throws Exception {
    String[] a = getScriptArgs();
    PrintWriter w = new PrintWriter(new FileWriter(a[0]));
    ReferenceManager rm = currentProgram.getReferenceManager();
    FunctionManager fm = currentProgram.getFunctionManager();
    for (int i = 1; i < a.length; i++) {
      Address t = toAddr(a[i]);
      Function tf = fm.getFunctionAt(t);
      w.println("== " + a[i] + (tf != null ? " (" + tf.getName() + ")" : ""));
      for (Reference r : rm.getReferencesTo(t)) {
        Function f = fm.getFunctionContaining(r.getFromAddress());
        w.println("  " + r.getFromAddress() + " " + r.getReferenceType() + " in " +
          (f == null ? "?" : f.getName() + "@" + f.getEntryPoint()));
      }
    }
    w.close();
  }
}
