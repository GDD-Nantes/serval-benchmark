import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

import org.eclipse.rdf4j.federated.FedXConfig;
import org.eclipse.rdf4j.federated.FedXFactory;
import org.eclipse.rdf4j.query.QueryLanguage;
import org.eclipse.rdf4j.query.TupleQuery;
import org.eclipse.rdf4j.query.resultio.sparqljson.SPARQLResultsJSONWriter;
import org.eclipse.rdf4j.repository.Repository;
import org.eclipse.rdf4j.repository.RepositoryConnection;
import org.eclipse.rdf4j.repository.sail.SailRepository;
import org.eclipse.rdf4j.sail.memory.MemoryStore;

/**
 * Runs a SPARQL query file with upstream RDF4J, as it is, in one of two modes:
 *   rdf4j - an empty in-memory repository; SERVICE clauses are sent to the remote endpoints;
 *   fedx  - a FedX federation over the endpoints listed in a file (one URL per line).
 * FedX's internal query timeout (30 s by default) is set to the protocol timeout, given in
 * seconds by the system property "timeout" (default 120); this is a harness parameter, all other
 * settings are the defaults.
 * Results are written as SPARQL JSON; the elapsed time is printed on stderr.
 *
 * Usage: java [-Dtimeout=s] -cp 'lib/*:build' Rdf4jRun rdf4j|fedx query.rq results.json [members.txt]
 */
public class Rdf4jRun {

	public static void main(String[] args) throws Exception {
		String mode = args[0];
		String query = Files.readString(Path.of(args[1]));
		Repository repo = mode.equals("fedx")
				? FedXFactory.newFederation()
						.withSparqlEndpoints(Files.readAllLines(Path.of(args[3])))
						.withConfig(new FedXConfig().withEnforceMaxQueryTime(Integer.getInteger("timeout", 120)))
						.create()
				: new SailRepository(new MemoryStore());
		repo.init();
		long start = System.nanoTime();
		try (RepositoryConnection conn = repo.getConnection();
				OutputStream out = Files.newOutputStream(Path.of(args[2]))) {
			TupleQuery tq = conn.prepareTupleQuery(QueryLanguage.SPARQL, query);
			tq.evaluate(new SPARQLResultsJSONWriter(out));
		} finally {
			System.err.printf("time_ms=%d%n", (System.nanoTime() - start) / 1_000_000);
			repo.shutDown();
		}
	}
}
