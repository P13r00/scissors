// Export one TSV line per function: entry size ncallers name | callees | strings | peripheral regs
// Args: outfile
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.address.*;
import ghidra.program.model.data.*;
import java.io.*;
import java.util.*;
public class FwExport extends GhidraScript {
  public void run() throws Exception {
    PrintWriter w = new PrintWriter(new FileWriter(getScriptArgs()[0]));
    Listing L = currentProgram.getListing();
    ReferenceManager rm = currentProgram.getReferenceManager();
    FunctionManager fm = currentProgram.getFunctionManager();
    for (Function f : fm.getFunctions(true)) {
      LinkedHashSet<String> calls = new LinkedHashSet<>(), strs = new LinkedHashSet<>(), per = new LinkedHashSet<>(), dat = new LinkedHashSet<>();
      for (Instruction ins : L.getInstructions(f.getBody(), true)) {
        for (Reference r : ins.getReferencesFrom()) {
          Address t = r.getToAddress();
          if (r.getReferenceType().isCall()) { Function c = fm.getFunctionAt(t); calls.add(c == null ? t.toString() : c.getName()); continue; }
          Data d = L.getDataAt(t);
          if (d != null && d.hasStringValue()) { String s = d.getDefaultValueRepresentation(); if (s.length() > 60) s = s.substring(0, 60); strs.add(s.replace("\t"," ").replace("\n"," ")); continue; }
          long o = t.getOffset();
          if (o >= 0x40000000L && o < 0x43000000L || o >= 0xe0000000L) {
            Symbol s = currentProgram.getSymbolTable().getPrimarySymbol(t);
            per.add(s == null ? t.toString() : s.getName());
          } else if (o >= 0x20000000L) dat.add(t.toString());
          // also follow literal-pool pointer: data at t holding an address
          if (d != null && d.isPointer()) {
            Object v = d.getValue();
            if (v instanceof Address) {
              Address pa = (Address) v; long po = pa.getOffset();
              Data pd = L.getDataAt(pa);
              if (pd != null && pd.hasStringValue()) { String s = pd.getDefaultValueRepresentation(); if (s.length() > 60) s = s.substring(0,60); strs.add(s.replace("\t"," ").replace("\n"," ")); }
              else if (po >= 0x40000000L && po < 0x43000000L) { Symbol s = currentProgram.getSymbolTable().getPrimarySymbol(pa); per.add(s == null ? pa.toString() : s.getName()); }
              else if (po >= 0x20000000L) dat.add(pa.toString());
            }
          }
        }
      }
      w.println(f.getEntryPoint() + "\t" + f.getBody().getNumAddresses() + "\t" + rm.getReferenceCountTo(f.getEntryPoint()) + "\t" + f.getName()
        + "\t" + String.join(",", calls) + "\t" + String.join("|", strs) + "\t" + String.join(",", per) + "\t" + String.join(",", dat));
    }
    w.close();
  }
}
