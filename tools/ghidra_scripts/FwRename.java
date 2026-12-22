// Args: tsvfile reportfile ; each line "0xADDR<TAB>name<TAB>comment". Renames the function at ADDR (creates it if
// missing), sets a plate comment. Run WITHOUT -readOnly so the project is saved. Skips names that already exist.
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import java.io.*;
import java.nio.file.*;
public class FwRename extends GhidraScript {
  public void run() throws Exception {
    String[] a = getScriptArgs();
    PrintWriter w = new PrintWriter(new FileWriter(a[1]));
    FunctionManager fm = currentProgram.getFunctionManager();
    int ok = 0, created = 0, fail = 0;
    for (String line : Files.readAllLines(Paths.get(a[0]))) {
      String[] p = line.split("\t");
      if (p.length < 2 || !p[0].startsWith("0x")) continue;
      Address ad = toAddr(p[0]);
      Function f = fm.getFunctionAt(ad);
      if (f == null) {
        try { f = createFunction(ad, null); if (f != null) created++; } catch (Exception e) { f = null; }
      }
      if (f == null) { w.println("FAIL no function " + p[0]); fail++; continue; }
      try {
        f.setName(p[1], SourceType.USER_DEFINED);
        if (p.length > 2) f.setComment("[notes/firmware.md] " + p[2]);
        ok++;
      } catch (Exception e) { w.println("FAIL " + p[0] + " " + e.getMessage()); fail++; }
    }
    w.println("renamed " + ok + " created " + created + " failed " + fail);
    w.close();
  }
}
