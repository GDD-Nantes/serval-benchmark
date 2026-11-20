// Prints every getter of a new FedXConfig (RDF4J 5.3.2): the defaults of FedX (engines/defaults/README.md).
import org.eclipse.rdf4j.federated.FedXConfig;
import java.lang.reflect.Method;
import java.util.*;
public class FedXDefaults {
  public static void main(String[] a) throws Exception {
    FedXConfig c = new FedXConfig();
    List<String> out = new ArrayList<>();
    for (Method m : FedXConfig.class.getMethods()) {
      String n = m.getName();
      if (m.getParameterCount() == 0 && m.getDeclaringClass() == FedXConfig.class && (n.startsWith("get") || n.startsWith("is"))) {
        Object v;
        try { v = m.invoke(c); } catch (Exception e) { v = "(" + e.getCause() + ")"; }
        out.add(n + " = " + v);
      }
    }
    Collections.sort(out);
    out.forEach(System.out::println);
  }
}
