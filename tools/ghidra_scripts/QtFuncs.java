// Args: outfile ; TSV entry, size, name, ncallers
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import java.io.*;
public class QtFuncs extends GhidraScript {
  public void run() throws Exception {
    PrintWriter w = new PrintWriter(new FileWriter(getScriptArgs()[0]));
    for (Function f : currentProgram.getFunctionManager().getFunctions(true))
      w.println(f.getEntryPoint() + "\t" + f.getBody().getNumAddresses() + "\t" + f.getName() + "\t" +
        currentProgram.getReferenceManager().getReferenceCountTo(f.getEntryPoint()));
    w.close();
  }
}
